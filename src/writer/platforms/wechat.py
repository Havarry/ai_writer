"""公众号适配器。"""
import json
from typing import Optional
import yaml
from src.writer.platforms.base import (
    BasePlatformAdapter, PlatformContent, ValidationResult, Tone
)
from src.knowledge_base.models import Seed
from src.minimax_client import MinimaxClient
from src.utils.config import project_root


PROMPT_PATH = project_root() / "config" / "prompts" / "wechat.yaml"


def _load_prompts() -> dict:
    return yaml.safe_load(PROMPT_PATH.read_text(encoding="utf-8"))


class WechatAdapter(BasePlatformAdapter):
    platform = "wechat"
    default_tone = Tone.ACADEMIC
    image_count = 1  # 1 张题图

    TITLE_MIN = 16
    TITLE_MAX = 25
    BODY_MIN = 1500
    BODY_MAX = 3000

    def __init__(self, client: Optional[MinimaxClient] = None, prompts: dict = None):
        super().__init__(client=client or MinimaxClient())
        self.prompts = prompts or _load_prompts()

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
        raw = result.text.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.strip()
        data = json.loads(raw)
        return PlatformContent(
            platform=self.platform,
            title=data["title"],
            body=data["body"],
            tags=data.get("tags", []),
            image_prompts=[
                f"古风水墨画：{seed.suggested_visual or seed.cold_fact_brief}，"
                f"题图风格，留白多，适合公众号封面，900x500"
            ],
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
