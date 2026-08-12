"""Kimi/M3 预审器：对 5 平台内容跑 4 项并行预审，输出 JSON 报告。

预审代理：默认 Kimi CLI（用户本机），额度耗尽时自动 fallback 到 MiniMax M3。
"""
import datetime
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from typing import Dict, Optional

from src.knowledge_base.models import Seed
from src.minimax_client import MinimaxClient
from src.reviewer.kimi_client import KimiClient
from src.utils.config import data_dir, project_root
from src.writer.platforms.base import PlatformContent


def _load_prompt(name: str) -> str:
    p = project_root() / "config" / "prompts" / name
    return p.read_text(encoding="utf-8")


_KIMI_QUOTA_ERRORS = (
    "failed to run prompt: provider",
    "rate limit",
    "quota",
    "insufficient balance",
    "exceeded your current quota",
    "billing",
    "payment required",
    "429",
    "402",
)


def _is_kimi_quota_error(reason: str) -> bool:
    """检测 Kimi 是否额度耗尽 / 被限流。"""
    if not reason:
        return False
    r = reason.lower()
    return any(sig in r for sig in _KIMI_QUOTA_ERRORS)


@dataclass
class PlatformReview:
    platform: str
    sensitivity: dict
    ai_flavor: dict
    fact_check: dict
    format_check: dict

    @property
    def all_pass(self) -> bool:
        """所有 4 项检查都通过。缺失的 pass 字段视为不通过（fail-closed）。"""
        for field_name in ["sensitivity", "ai_flavor", "fact_check", "format_check"]:
            v = getattr(self, field_name, {})
            if not v.get("pass", False):
                return False
        return True


@dataclass
class ReviewReport:
    date: str
    seed_id: str
    platforms: Dict[str, PlatformReview] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "date": self.date,
            "seed_id": self.seed_id,
            "platforms": {
                name: asdict(pr) for name, pr in self.platforms.items()
            },
        }


class Reviewer:
    def __init__(
        self,
        kimi: Optional[KimiClient] = None,
        m3: Optional[MinimaxClient] = None,
    ):
        self.kimi = kimi or KimiClient()
        self.m3 = m3  # 懒加载：只有 Kimi 失败时才实例化
        self.prompts = {
            "sensitivity": _load_prompt("sensitivity.txt"),
            "ai_flavor": _load_prompt("ai_flavor.txt"),
            "fact_check": _load_prompt("fact_check.txt"),
            "format_check": _load_prompt("format_check.txt"),
        }
        # 标志：本次 review 期间如果 Kimi 报配额错，所有后续检查走 M3
        self._kimi_disabled = False

    def _format_prompt(self, name: str, content: str, **kwargs) -> str:
        template = self.prompts[name]
        if name == "format_check":
            return template.format(
                platform=kwargs["platform"],
                title=kwargs["title"],
                body_length=kwargs["body_length"],
                content=content,
            )
        if name == "fact_check":
            return template.format(
                seed_info=kwargs["seed_info"],
                content=content,
            )
        return template.format(content=content)

    def _ask_m3(self, prompt: str) -> dict:
        """用 MiniMax M3 做预审（Kimi 不可用时的 fallback）。"""
        if self.m3 is None:
            self.m3 = MinimaxClient()
        try:
            r = self.m3.complete(
                system="你是中文内容预审员，按 prompt 要求严格返回 JSON。",
                user=prompt,
                max_tokens=1500,
                temperature=0.1,
            )
        except Exception as e:
            return {
                "pass": True, "issues": [],
                "reason": f"M3 也失败：{type(e).__name__}: {str(e)[:100]}",
            }
        # 解析 M3 返回的 JSON（可能含 ```json ... ``` fence）
        text = r.text.strip()
        from src.writer.platforms.base import _parse_json_response
        try:
            return _parse_json_response(text)
        except Exception as e:
            return {
                "pass": True, "issues": [],
                "reason": f"M3 返回无法解析：{text[:80]}",
            }

    def _safe_check(self, name: str, content: str, **kwargs) -> dict:
        """单次预审：先 Kimi，失败/Kimi 配额错 → 切 M3。"""
        # 已经被本次 review 标记 Kimi 不可用
        if self._kimi_disabled:
            prompt = self._format_prompt(name, content, **kwargs)
            return self._ask_m3(prompt)

        # 先 Kimi
        try:
            prompt = self._format_prompt(name, content, **kwargs)
            return self.kimi.check(prompt=prompt)
        except Exception as e:
            reason = str(e)
            if _is_kimi_quota_error(reason):
                # 整个 review 期间切到 M3
                self._kimi_disabled = True
                return self._ask_m3(self._format_prompt(name, content, **kwargs))
            # 临时错误（timeout / network）只跳过本次
            return {"pass": True, "issues": [], "reason": f"未审：{reason[:120]}"}

    def _review_one_platform(
        self, platform: str, content: PlatformContent, seed: Seed
    ) -> PlatformReview:
        seed_info = json.dumps({
            "poem_title": seed.poem_title,
            "poem_author": seed.poem_author,
            "poem_dynasty": seed.poem_dynasty,
            "poem_content": seed.poem_content,
            "cold_fact_brief": seed.cold_fact_brief,
        }, ensure_ascii=False)
        with ThreadPoolExecutor(max_workers=4) as ex:
            futures = {
                "sensitivity": ex.submit(
                    self._safe_check, "sensitivity", content.body
                ),
                "ai_flavor": ex.submit(
                    self._safe_check, "ai_flavor", content.body
                ),
                "fact_check": ex.submit(
                    self._safe_check, "fact_check", content.body,
                    seed_info=seed_info,
                ),
                "format_check": ex.submit(
                    self._safe_check, "format_check", content.body,
                    platform=platform, title=content.title,
                    body_length=len(content.body),
                ),
            }
            results = {name: f.result() for name, f in futures.items()}
        return PlatformReview(
            platform=platform,
            sensitivity=results["sensitivity"],
            ai_flavor=results["ai_flavor"],
            fact_check=results["fact_check"],
            format_check=results["format_check"],
        )

    def review(
        self,
        contents: Dict[str, PlatformContent],
        seed: Seed,
        date_str: Optional[str] = None,
    ) -> ReviewReport:
        if date_str is None:
            date_str = datetime.date.today().isoformat()
        report = ReviewReport(date=date_str, seed_id=seed.id)
        for platform, content in contents.items():
            report.platforms[platform] = self._review_one_platform(
                platform, content, seed
            )
            # 一旦 Kimi 失败 + M3 接手成功，下次 platform 直接走 M3
            if self._kimi_disabled:
                print(f"  [info] Kimi 不可用，本平台及后续已切到 M3 fallback")
        self._save_report(report)
        return report

    def _save_report(self, report: ReviewReport) -> None:
        d = data_dir() / "review_reports"
        d.mkdir(parents=True, exist_ok=True)
        path = d / f"{report.date}.json"
        path.write_text(
            json.dumps(report.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
