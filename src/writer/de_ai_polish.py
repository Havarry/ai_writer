"""去 AI 味两步法：黑名单检测 + M3 上下文改写。"""
from dataclasses import dataclass
from typing import List, Optional
from src.minimax_client import MinimaxClient


AI_FLAVOR_PHRASES = [
    "值得注意的是", "综上所述", "首先...其次...最后", "作为AI",
    "在当今社会", "随着...的发展", "总而言之", "从...角度来看",
    "不难发现", "显而易见", "众所周知", "不言而喻",
    "让我们", "我们应", "应当认识到",
    "深刻领会", "重要意义", "积极作用", "深远影响",
    "不容忽视", "值得我们", "发扬光大",
]


@dataclass
class PhraseDetection:
    phrase: str
    position: int  # 字符偏移


@dataclass
class DeAIPolishResult:
    text: str
    removed_phrases: List[str]
    used_fallback: bool  # True 表示 M3 改写失败，用删除兜底


def detect_ai_phrases(text: str) -> List[PhraseDetection]:
    """扫描文本，返回所有 AI 味短语的位置。"""
    detections = []
    for phrase in AI_FLAVOR_PHRASES:
        if "..." in phrase:
            # 模糊匹配：略
            continue
        start = 0
        while True:
            pos = text.find(phrase, start)
            if pos == -1:
                break
            detections.append(PhraseDetection(phrase=phrase, position=pos))
            start = pos + 1
    detections.sort(key=lambda d: d.position)
    return detections


POLISH_SYSTEM = """你是 10 年自媒体老编辑。
任务：把下面这段文字改写得像真人手写，去掉所有 AI 套话。

规则：
1. 删掉所有 AI 典型短语（"值得注意的是""综上所述""首先...其次...最后"等）
2. 短句为主，段落不超过 3 行
3. 必要时加口语/反问/小段子
4. 不用总结段、不用排比
5. 保留所有事实点（诗名/作者/典故不动）

只返回改写后的纯文本，不要任何解释。"""


def _simple_strip(text: str) -> str:
    """M3 不可用时的兜底：直接删 AI 短语。"""
    for phrase in AI_FLAVOR_PHRASES:
        if "..." in phrase:
            continue
        text = text.replace(phrase, "")
    return text.strip()


def polish_text(
    text: str,
    platform: str,
    tone: str,
    client: Optional[MinimaxClient] = None,
) -> DeAIPolishResult:
    """对单段文本去 AI 味。"""
    detections = detect_ai_phrases(text)
    removed = [d.phrase for d in detections]
    if not detections:
        return DeAIPolishResult(text=text, removed_phrases=[], used_fallback=False)

    c = client or MinimaxClient()
    try:
        user = (
            f"平台：{platform}\n"
            f"调性：{tone}\n\n"
            f"待改写文本：\n{text}\n\n"
            f"请改写。"
        )
        result = c.complete(
            system=POLISH_SYSTEM, user=user,
            max_tokens=2048, temperature=0.6,
        )
        new_text = result.text.strip()
        return DeAIPolishResult(
            text=new_text, removed_phrases=removed, used_fallback=False,
        )
    except Exception:
        return DeAIPolishResult(
            text=_simple_strip(text), removed_phrases=removed, used_fallback=True,
        )


def polish_all(contents: dict) -> dict:
    """对 5 平台生成的 contents dict {platform: PlatformContent} 全部去 AI 味。

    返回同样结构，body 字段被改写。
    """
    polished = {}
    for platform, content in contents.items():
        result = polish_text(
            text=content.body, platform=platform, tone=content.meta.get("tone", "学术"),
        )
        content.body = result.text
        content.meta["de_ai_polish"] = {
            "removed_phrases": result.removed_phrases,
            "used_fallback": result.used_fallback,
        }
        polished[platform] = content
    return polished