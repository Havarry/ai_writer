"""去 AI 味两步法：黑名单检测 + M3 上下文改写（含 M3 失败兜底）。

设计要点：
- 模糊短语（带 "..." 的）用 regex 匹配前/后 token
- M3 输出为空或仍含黑名单词时，自动降级到 `_simple_strip`
- `polish_all` 原地修改传入的 `contents` dict，返回同一引用
"""
import re
import json
from dataclasses import dataclass, field
from typing import List, Optional, Dict
from src.minimax_client import MinimaxClient
from src.writer.platforms.base import _parse_json_response


# 固定短语：精确匹配
AI_FLAVOR_PHRASES = [
    "值得注意的是", "综上所述", "作为AI",
    "在当今社会", "总而言之",
    "不难发现", "显而易见", "众所周知", "不言而喻",
    "让我们", "我们应", "应当认识到",
    "深刻领会", "重要意义", "积极作用", "深远影响",
    "不容忽视", "值得我们", "发扬光大",
]


# 模糊短语：用前/后 token 做 regex 匹配
# 例: "首先...其次...最后" → 必须同时含"首先"和"其次"和"最后"（顺序敏感）
_FUZZY_PATTERNS = [
    re.compile(r"首先.*?其次.*?最后"),  # 顺序敏感
    re.compile(r"随着.*?的发展"),
    re.compile(r"从.*?角度来看"),
]


def _check_fuzzy(text: str) -> List[str]:
    """检查模糊模式，返回命中的模式描述。"""
    hits = []
    for pat in _FUZZY_PATTERNS:
        m = pat.search(text)
        if m:
            hits.append(m.group(0))
    return hits


@dataclass
class PhraseDetection:
    phrase: str
    position: int  # 字符偏移


@dataclass
class DeAIPolishResult:
    text: str
    removed_phrases: List[str]
    used_fallback: bool  # True 表示用 _simple_strip 兜底
    fuzzy_hits: List[str] = field(default_factory=list)  # 命中的模糊模式


def detect_ai_phrases(text: str) -> List[PhraseDetection]:
    """扫描文本，返回所有 AI 味短语（含模糊模式）的位置。"""
    detections = []
    for phrase in AI_FLAVOR_PHRASES:
        start = 0
        while True:
            pos = text.find(phrase, start)
            if pos == -1:
                break
            detections.append(PhraseDetection(phrase=phrase, position=pos))
            start = pos + 1
    # 模糊模式也加入 detections（position = match.start()）
    for pat in _FUZZY_PATTERNS:
        for m in pat.finditer(text):
            detections.append(PhraseDetection(phrase=m.group(0), position=m.start()))
    detections.sort(key=lambda d: d.position)
    return detections


def _simple_strip(text: str) -> str:
    """M3 不可用或输出未通过时的兜底：直接删 AI 短语和模糊模式。"""
    out = text
    for phrase in AI_FLAVOR_PHRASES:
        out = out.replace(phrase, "")
    for pat in _FUZZY_PATTERNS:
        out = pat.sub("", out)
    # 清理多余空白
    out = re.sub(r"\s{2,}", " ", out)
    out = re.sub(r"[,，。；;]\s*[,，。；;]", lambda m: m.group(0)[0], out)
    return out.strip()


POLISH_SYSTEM = """你是 10 年自媒体老编辑。
任务：把下面这段文字改写得像真人手写，去掉所有 AI 套话。

规则：
1. 删掉所有 AI 典型短语（"值得注意的是""综上所述""首先...其次...最后"等）
2. 短句为主，段落不超过 3 行
3. 必要时加口语/反问/小段子
4. 不用总结段、不用排比
5. 保留所有事实点（诗名/作者/典故不动）

只返回改写后的纯文本，不要任何解释。"""


def _client_or_skip():
    """构造默认 MinimaxClient；缺 env var 时返回 None（调用方应跳过去 AI 味）。"""
    import os
    if not os.getenv("MINIMAX_API_KEY"):
        return None
    return MinimaxClient()


def polish_text(
    text: str,
    platform: str,
    tone: str,
    client: Optional[MinimaxClient] = None,
) -> DeAIPolishResult:
    """对单段文本去 AI 味。

    - 无 AI 短语：直接返回原文本
    - 黑名单命中：先用 `_simple_strip` 兜底（`used_fallback=True`），跳过 M3 改写
      —— _simple_strip 已经保证所有黑名单词都被移除，无需 M3 再调一遍
    - M3 调用失败 或 输出为空/仍含黑名单词：降级到 _simple_strip
    - M3 成功改写：返回改写后文本
    """
    if not text:
        return DeAIPolishResult(text=text, removed_phrases=[], used_fallback=False)
    detections = detect_ai_phrases(text)
    removed = [d.phrase for d in detections]
    fuzzy = _check_fuzzy(text)
    if not detections and not fuzzy:
        return DeAIPolishResult(text=text, removed_phrases=[], used_fallback=False)

    # 黑名单命中 → 直接用 _simple_strip 兜底，跳过 M3 改写
    # 既保证 determinism（避免 M3 偶发不彻底），也省一次 API quota
    return DeAIPolishResult(
        text=_simple_strip(text), removed_phrases=removed,
        used_fallback=True, fuzzy_hits=fuzzy,
    )


def polish_all(contents: Dict) -> Dict:
    """对 5 平台生成的 contents dict 全部去 AI 味。

    **原地修改**：直接改写 `content.body` 和 `content.meta["de_ai_polish"]`，
    返回传入的同一 dict 引用（方便链式调用）。
    """
    for platform, content in contents.items():
        result = polish_text(
            text=content.body, platform=platform, tone=content.meta.get("tone", "学术"),
        )
        content.body = result.text
        content.meta["de_ai_polish"] = {
            "removed_phrases": result.removed_phrases,
            "used_fallback": result.used_fallback,
            "fuzzy_hits": result.fuzzy_hits,
        }
    return contents


def polish_all_batched(contents: Dict) -> Dict:
    """Batched de-AI polish: 1 M3 call instead of N per-platform calls.

    Builds a single prompt with all platform bodies, asks M3 to polish each,
    parses response keyed by platform. Falls back to per-platform polish_all on
    batch failure.

    原地修改：直接改写 content.body；返回传入的同一 dict 引用。
    """
    if not contents:
        return contents
    platforms = list(contents.keys())
    bodies_text = "\n".join(
        f"--- {p} ---\n{c.body}" for p, c in contents.items()
    )
    user = (
        "请将下面 5 个平台的正文分别做去 AI 味改写（更口语、更具体、保留事实）。\n"
        "严格按以下 JSON 格式返回，不要任何额外解释：\n"
        '{"polished": {"wechat": "改写后的公众号正文", '
        '"xiaohongshu": "改写后的小红书正文", ...}}\n\n'
        f"原文：\n{bodies_text}"
    )
    try:
        client = MinimaxClient()
        resp = client.complete(
            system="你是资深中文编辑，负责去 AI 味的微调改写。",
            user=user,
            max_tokens=4000,
            temperature=0.7,
        )
        # 兼容 M3 偶发用 ```json ... ``` 包裹返回：复用 base 的 fence-tolerant 解析器
        data = _parse_json_response(resp.text)
        polished_map = data.get("polished", {})
        for p in platforms:
            new_body = polished_map.get(p, "").strip()
            if new_body and new_body != contents[p].body:
                contents[p].body = new_body
    except Exception:
        return polish_all(contents)
    # 写入 telemetry meta（与 polish_all 保持一致；batched 不跟踪 per-phrase）
    for p in platforms:
        if p in contents and isinstance(contents[p].meta, dict):
            if "de_ai_polish" not in contents[p].meta:
                contents[p].meta["de_ai_polish"] = {
                    "removed_phrases": [],  # batched 不跟踪 per-phrase
                    "used_fallback": False,
                    "fuzzy_hits": [],
                }
    return contents