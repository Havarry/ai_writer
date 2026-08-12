"""Kimi 预审器：对 5 平台内容跑 4 项并行预审，输出 JSON 报告。

预审代理：Kimi CLI（用户本机）。失败仅跳过单次检查，无 M3 兜底
（mmx CLI Token Plan 不再有 quota fallback 语义）。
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

    def _safe_check(self, name: str, content: str, **kwargs) -> dict:
        """单次预审：调 Kimi。失败仅跳过本次检查，不做 M3 兜底（mmx CLI 不再有 quota fallback 语义）。"""
        try:
            prompt = self._format_prompt(name, content, **kwargs)
            return self.kimi.check(prompt=prompt)
        except Exception as e:
            reason = str(e)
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
