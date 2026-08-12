"""头条微头条适配器。"""
from typing import Optional
from src.writer.platforms.base import (
    BasePlatformAdapter, PlatformContent, ValidationResult, Tone,
    _load_prompts, _parse_json_response, _guofeng_fallback, _resolve_image_prompts,
)
from src.knowledge_base.models import Seed
from src.minimax_client import MinimaxClient


PROMPT_PATH = BasePlatformAdapter.prompt_path("toutiao.yaml")


class ToutiaoAdapter(BasePlatformAdapter):
    platform = "toutiao"
    default_tone = Tone.FUN
    image_count = 1

    TITLE_MAX = 30
    BODY_MIN = 300
    BODY_MAX = 500

    def __init__(self, client: Optional[MinimaxClient] = None, prompts: dict = None):
        super().__init__(client=client or MinimaxClient())
        self.prompts = prompts if prompts is not None else _load_prompts(PROMPT_PATH)

    def render(self, seed: Seed, tone: str, today_hot: str = "") -> PlatformContent:
        user = self.prompts["user_template"].format(
            poem_title=seed.poem_title, poem_dynasty=seed.poem_dynasty,
            poem_author=seed.poem_author, cold_fact_brief=seed.cold_fact_brief,
            cold_fact_detail=seed.cold_fact_detail, tone=tone,
        )
        result = self.client.complete(
            system=self.prompts["system"], user=user,
            max_tokens=1500, temperature=0.8,
        )
        data = _parse_json_response(result.text)
        return PlatformContent(
            platform=self.platform,
            title=data["title"],
            body=data["body"],
            tags=data.get("tags", []),
            image_prompts=_resolve_image_prompts(
                data, self.image_count,
                [_guofeng_fallback(seed.suggested_visual or seed.cold_fact_brief)],
            ),
            meta=self._build_meta(seed, tone),
        )

    def validate(self, content: PlatformContent) -> ValidationResult:
        errors = []
        if len(content.title) > self.TITLE_MAX:
            errors.append(f"标题 {len(content.title)} > {self.TITLE_MAX}")
        if not (self.BODY_MIN <= len(content.body) <= self.BODY_MAX):
            errors.append(f"正文 {len(content.body)} 不在 [{self.BODY_MIN},{self.BODY_MAX}]")
        if len(content.image_prompts) != 1:
            errors.append(f"配图 {len(content.image_prompts)} ≠ 1")
        return ValidationResult(ok=len(errors) == 0, errors=errors)

    def to_markdown(self, content: PlatformContent) -> str:
        return f"""# {content.title}

![封面]({content.image_prompts[0] if content.image_prompts else ''})

{content.body}

**Tags**: {' '.join('#' + t for t in content.tags)}
"""
