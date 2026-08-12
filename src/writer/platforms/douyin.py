"""抖音图文适配器。"""
from typing import Optional
from src.writer.platforms.base import (
    BasePlatformAdapter, PlatformContent, ValidationResult, Tone,
    _load_prompts, _parse_json_response, _guofeng_fallback, _resolve_image_prompts,
)
from src.knowledge_base.models import Seed
from src.minimax_client import MinimaxClient
from src.utils.config import project_root
from src.utils.incident_log import log_incident


PROMPT_PATH = BasePlatformAdapter.prompt_path("douyin.yaml")


class DouyinAdapter(BasePlatformAdapter):
    platform = "douyin"
    default_tone = Tone.FUN
    image_count = 1

    TITLE_MAX = 15
    BODY_MIN = 50
    BODY_MAX = 100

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
        )
        result = self.client.complete(
            system=self.prompts["system"], user=user,
            max_tokens=800, temperature=0.9,
        )
        data = _parse_json_response(result.text)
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
            image_prompts=_resolve_image_prompts(
                data, self.image_count,
                [_guofeng_fallback(
                    data.get("first_image_visual")
                    or seed.suggested_visual
                    or seed.cold_fact_brief
                )],
            ),
            meta={**self._build_meta(seed, tone), "audio_path": audio_path},
        )

    def validate(self, content: PlatformContent) -> ValidationResult:
        errors = []
        if len(content.title) > self.TITLE_MAX:
            errors.append(f"标题 {len(content.title)} > {self.TITLE_MAX}")
        if not (self.BODY_MIN <= len(content.body) <= self.BODY_MAX):
            errors.append(f"正文 {len(content.body)} 不在 [{self.BODY_MIN},{self.BODY_MAX}]")
        if len(content.image_prompts) != self.image_count:
            errors.append(f"配图数 {len(content.image_prompts)} ≠ {self.image_count}")
        return ValidationResult(ok=len(errors) == 0, errors=errors)

    def to_markdown(self, content: PlatformContent) -> str:
        audio_section = ""
        if content.meta.get("audio_path"):
            audio_section = f"\n\n**音频**: [{content.meta['audio_path']}]({content.meta['audio_path']})\n"
        return f"""# {content.title}

![首图]({content.image_prompts[0] if content.image_prompts else ''})

{content.body}

**Tags**: {' '.join('#' + t for t in content.tags)}
""" + audio_section
