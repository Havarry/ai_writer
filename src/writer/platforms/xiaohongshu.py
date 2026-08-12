"""小红书适配器。"""
import json
from pathlib import Path
from typing import Optional
from src.writer.platforms.base import (
    BasePlatformAdapter, PlatformContent, ValidationResult, Tone,
    _load_prompts, _parse_json_response, _guofeng_fallback,
)
from src.knowledge_base.models import Seed
from src.minimax_client import MinimaxClient
from src.utils.config import project_root
from src.utils.incident_log import log_incident


PROMPT_PATH = BasePlatformAdapter.prompt_path("xiaohongshu.yaml")


class XiaohongshuAdapter(BasePlatformAdapter):
    platform = "xiaohongshu"
    default_tone = Tone.FUN
    image_count = 9

    TITLE_MAX = 20
    BODY_MIN = 200
    BODY_MAX = 500

    def __init__(
        self,
        client: Optional[MinimaxClient] = None,
        prompts: dict = None,
        with_audio: bool = False,
    ):
        super().__init__(client=client or MinimaxClient())
        self.prompts = prompts if prompts is not None else _load_prompts(PROMPT_PATH)
        self.with_audio = with_audio

    def render(self, seed: Seed, tone: str, today_hot: str = "") -> PlatformContent:
        user = self.prompts["user_template"].format(
            poem_title=seed.poem_title, poem_dynasty=seed.poem_dynasty,
            poem_author=seed.poem_author, cold_fact_brief=seed.cold_fact_brief,
            cold_fact_detail=seed.cold_fact_detail, tone=tone,
            today_hot=today_hot or "无",
        )
        result = self.client.complete(
            system=self.prompts["system"], user=user,
            max_tokens=3000, temperature=0.8,
        )
        data = _parse_json_response(result.text)
        # visual 按 yaml 要求已是完整艺术指导级提示词，直接使用，不再拼后缀
        # （卡片文案 text 保留在 meta["image_cards"]，不嵌入画面——image-01 中文文字渲染不可靠）
        cards = data.get("image_cards") or []
        image_prompts = [
            c["visual"].strip()
            for c in cards
            if isinstance(c, dict)
            and isinstance(c.get("visual"), str)
            and c["visual"].strip()
        ]
        # 兜底：少于 9 张用国风兜底补全
        fallback = _guofeng_fallback(seed.suggested_visual or seed.cold_fact_brief)
        while len(image_prompts) < 9:
            image_prompts.append(fallback)
        audio_path = None
        if self.with_audio and data.get("body"):
            try:
                import datetime
                from src.audio_gen.tts import TTSGenerator
                date_str = datetime.date.today().isoformat()
                audio_dir = project_root() / "output" / date_str / "images"
                audio_dir.mkdir(parents=True, exist_ok=True)
                tts = TTSGenerator(output_dir=audio_dir)
                audio_filename = f"{self.platform}_audio.mp3"
                speech_result = tts.synthesize(data["body"], audio_filename)
                audio_path = speech_result.saved_path
            except Exception as e:
                log_incident("speech", f"{type(e).__name__}: {e}", final_state="failed", exc=e)
        return PlatformContent(
            platform=self.platform,
            title=data["title"],
            body=data["body"],
            tags=data.get("tags", []),
            image_prompts=image_prompts[:9],
            meta={**self._build_meta(seed, tone), "image_cards": cards, "audio_path": audio_path},
        )

    def validate(self, content: PlatformContent) -> ValidationResult:
        errors = []
        if len(content.title) > self.TITLE_MAX:
            errors.append(f"标题 {len(content.title)} > {self.TITLE_MAX}")
        if not (self.BODY_MIN <= len(content.body) <= self.BODY_MAX):
            errors.append(f"正文 {len(content.body)} 不在 [{self.BODY_MIN},{self.BODY_MAX}]")
        if len(content.image_prompts) != 9:
            errors.append(f"配图 {len(content.image_prompts)} ≠ 9")
        return ValidationResult(ok=len(errors) == 0, errors=errors)

    def to_markdown(self, content: PlatformContent) -> str:
        tags_str = " ".join(f"#{t}" for t in content.tags)
        images_md = "\n".join(
            f"![图{i+1}]({p})" for i, p in enumerate(content.image_prompts)
        )
        audio_section = ""
        if content.meta.get("audio_path"):
            audio_section = f"\n\n**音频**：[{content.meta['audio_path']}]({content.meta['audio_path']})\n"
        return f"""# {content.title}

{content.body}

---

**Tags**：{tags_str}

**9 张图脚本**：

{images_md}
""" + audio_section
