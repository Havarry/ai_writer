"""公众号适配器。"""
from typing import Optional
from src.writer.platforms.base import (
    BasePlatformAdapter, PlatformContent, ValidationResult, Tone,
    _load_prompts, _parse_json_response, _guofeng_fallback, _resolve_image_prompts,
)
from src.knowledge_base.models import Seed
from src.minimax_client import MinimaxClient


PROMPT_PATH = BasePlatformAdapter.prompt_path("wechat.yaml")


class WechatAdapter(BasePlatformAdapter):
    platform = "wechat"
    default_tone = Tone.ACADEMIC
    image_count = 1

    TITLE_MIN = 16
    TITLE_MAX = 25
    BODY_MIN = 1500
    BODY_MAX = 3000

    def __init__(self, client: Optional[MinimaxClient] = None, prompts: dict = None):
        super().__init__(client=client or MinimaxClient())
        self.prompts = prompts if prompts is not None else _load_prompts(PROMPT_PATH)

    def render(self, seed: Seed, tone: str, today_hot: str = "") -> PlatformContent:
        user = self.prompts["user_template"].format(
            poem_title=seed.poem_title,
            poem_dynasty=seed.poem_dynasty,
            poem_author=seed.poem_author,
            poem_content=seed.poem_content,
            cold_fact_brief=seed.cold_fact_brief,
            cold_fact_detail=seed.cold_fact_detail,
            tone=tone,
            today_hot=today_hot or "无",
        )
        result = self.client.complete(
            system=self.prompts["system"],
            user=user,
            max_tokens=4096,
            temperature=0.7,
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
        title_len = len(content.title)
        if not (self.TITLE_MIN <= title_len <= self.TITLE_MAX):
            errors.append(f"标题长度 {title_len} 不在 [{self.TITLE_MIN}, {self.TITLE_MAX}]")
        body_len = len(content.body)
        if not (self.BODY_MIN <= body_len <= self.BODY_MAX):
            errors.append(f"正文长度 {body_len} 不在 [{self.BODY_MIN}, {self.BODY_MAX}]")
        if len(content.image_prompts) != self.image_count:
            errors.append(f"配图数 {len(content.image_prompts)} ≠ {self.image_count}")
        return ValidationResult(ok=len(errors) == 0, errors=errors)

    def to_markdown(self, content: PlatformContent) -> str:
        img = content.image_prompts[0] if content.image_prompts else ""
        tags_str = " ".join(f"#{t}" for t in content.tags)
        return f"""# {content.title}

![题图]({img})

{content.body}

---

**标签**：{tags_str}

**字数**：{len(content.body)} | **图片**：{len(content.image_prompts)} 张
"""
