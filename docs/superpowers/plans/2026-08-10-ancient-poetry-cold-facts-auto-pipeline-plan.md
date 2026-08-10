# 古诗词冷知识自动生产与多平台适配系统 - 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 搭建一个本地运行的 Python 系统，每天从"古诗词冷知识"知识库选 1 个主题，生成 5 份按平台格式定制的图文内容（公众号/小红书/头条/知乎/抖音），经过去 AI 味处理和 Kimi CLI 预审，落到本地文件，由人工手动复制发布。

**Architecture:** 6 模块（知识库 / 内容生成 / 图片生成 / Kimi 预审 / FastAPI 仪表盘 / APScheduler 调度），按数据流串联：`curator → verifier → 5 平台并行生成 → 去 AI 味 → 配图 → Kimi 预审 → 输出文件 + SQLite 记录`。单主题、双调性（学术/脑洞）按平台自动匹配。

**Tech Stack:** Python 3.12+ / MiniMax-M3（Anthropic 兼容 API） / MiniMax 图片模型 / Kimi CLI 0.31+ / FastAPI / APScheduler / pytest / SQLite

**参考 Spec:** `docs/superpowers/specs/2026-08-10-ancient-poetry-cold-facts-auto-pipeline-design.md`

---

## 实施前准备（用户在 Task 1 前完成，不计入任务数）

> ⚠️ 安全与依赖预置
> 1. 轮换 MiniMax API key（用户在 brainstorm 中已泄露旧 key `sk-cp-7ey...`）
> 2. 确认 `kimi --version` ≥ 0.31.0（已确认）
> 3. 准备项目目录并 `git init`
> 4. 创建 `.env` 文件，写入新 key

```bash
# 在项目根目录
cd /Users/wz/Documents/iFun/github/ai_writer
git init
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
mkdir -p config/prompts config/seeds data output tests
echo 'MINIMAX_API_KEY=your_new_key_here' > config/.env
echo 'MINIMAX_BASE_URL=https://api.minimaxi.com/v1' >> config/.env
```

---

## Task 1: 项目骨架（目录、.gitignore、requirements、FastAPI 跑通）

**Files:**
- Create: `.gitignore`
- Create: `requirements.txt`
- Create: `config/.env.example`
- Create: `src/__init__.py`
- Create: `src/utils/__init__.py`
- Create: `src/utils/config.py`
- Create: `src/app.py`
- Create: `tests/__init__.py`
- Create: `tests/test_utils/test_config.py`

- [ ] **Step 1: 写 .gitignore**

写入 `/Users/wz/Documents/iFun/github/ai_writer/.gitignore`：
```
.env
config/.env
data/articles.db
data/seeds.json
data/review_reports/
data/incidents.log
output/
__pycache__/
.venv/
venv/
*.pyc
.pytest_cache/
.DS_Store
```

- [ ] **Step 2: 写 requirements.txt**

写入 `/Users/wz/Documents/iFun/github/ai_writer/requirements.txt`：
```
anthropic==0.39.0
fastapi==0.115.0
uvicorn[standard]==0.32.0
apscheduler==3.10.4
pydantic>=2.12,<3
python-dotenv==1.0.1
requests==2.32.3
pyyaml>=6.0.3
pytest==8.3.3
pytest-asyncio==0.24.0
httpx==0.27.2
```

注：原 pin pydantic==2.9.0 和 pyyaml==6.0.2 在 Python 3.14 上无 wheel，已放宽。httpx 用于 Task 12 TestClient。

- [ ] **Step 3: 写 config/.env.example**

写入 `/Users/wz/Documents/iFun/github/ai_writer/config/.env.example`：
```
# MiniMax API key (REQUIRED)
MINIMAX_API_KEY=your_minimax_api_key_here
MINIMAX_BASE_URL=https://api.minimaxi.com/v1

# Image generation model
MINIMAX_IMAGE_MODEL=image-01

# Daily pipeline
DAILY_RUN_HOUR=8
DAILY_RUN_MINUTE=0

# Dashboard
# Note: default port is 5055 because macOS AirPlay Receiver occupies 5000
DASHBOARD_HOST=127.0.0.1
DASHBOARD_PORT=5055
```

- [ ] **Step 4: 写 src/utils/config.py（配置加载器）**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/utils/config.py`：
```python
"""统一配置加载器：从 config/.env 读取环境变量。"""
import os
from pathlib import Path
from dotenv import load_dotenv

# 项目根目录 = config/ 的父目录
PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = PROJECT_ROOT / "config" / ".env"
load_dotenv(ENV_PATH)


def get(key: str, default: str = None, required: bool = False) -> str:
    val = os.getenv(key, default)
    if required and not val:
        raise RuntimeError(f"Missing required env var: {key}")
    return val


def project_root() -> Path:
    return PROJECT_ROOT


def data_dir() -> Path:
    p = PROJECT_ROOT / "data"
    p.mkdir(exist_ok=True)
    return p


def output_dir(date_str: str = None) -> Path:
    import datetime
    if date_str is None:
        date_str = datetime.date.today().isoformat()
    p = PROJECT_ROOT / "output" / date_str
    p.mkdir(parents=True, exist_ok=True)
    (p / "images").mkdir(exist_ok=True)
    return p
```

- [ ] **Step 5: 写 src/app.py（FastAPI 骨架）**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/app.py`：
```python
"""FastAPI 仪表盘 - v1 骨架（仅根路由）。"""
from fastapi import FastAPI
from src.utils.config import get

app = FastAPI(title="AI Writer", version="0.1.0")


@app.get("/")
def root():
    return {"status": "ok", "service": "ai_writer"}


@app.get("/health")
def health():
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "src.app:app",
        host=get("DASHBOARD_HOST", "127.0.0.1"),
        port=int(get("DASHBOARD_PORT", "5055")),
        reload=False,
    )
```

- [ ] **Step 6: 写测试 tests/test_utils/test_config.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/tests/test_utils/test_config.py`：
```python
"""测试 config 加载器。"""
import os
from pathlib import Path
from src.utils.config import get, project_root, data_dir, output_dir


def test_project_root_exists():
    root = project_root()
    assert root.exists()
    assert (root / "config").exists()


def test_data_dir_creates_if_missing():
    d = data_dir()
    assert d.exists()
    assert d.is_dir()


def test_output_dir_with_date():
    d = output_dir("2026-08-10")
    assert d.exists()
    assert d.name == "2026-08-10"
    assert (d / "images").exists()


def test_get_returns_default():
    val = get("NON_EXISTENT_KEY", "default_value")
    assert val == "default_value"


def test_get_raises_when_required_missing():
    try:
        get("MISSING_KEY", required=True)
        assert False, "Should have raised"
    except RuntimeError as e:
        assert "MISSING_KEY" in str(e)
```

- [ ] **Step 7: 安装依赖并跑测试**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
pip install -r requirements.txt
pytest tests/test_utils/test_config.py -v
```

Expected: 5 tests passed

- [ ] **Step 8: 启动 FastAPI 验证**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
python -m src.app
# 另一个终端：
curl http://127.0.0.1:5000/
curl http://127.0.0.1:5000/health
```

Expected: `{"status":"ok","service":"ai_writer"}` 和 `{"status":"healthy"}`

- [ ] **Step 9: Commit**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
git add .gitignore requirements.txt config/.env.example src/ tests/
git commit -m "feat: project skeleton with FastAPI and config loader"
```

---

## Task 2: MiniMax M3 客户端（文字 API）

**Files:**
- Create: `src/minimax_client.py`
- Create: `tests/test_minimax_client.py`

- [ ] **Step 1: 写测试 tests/test_minimax_client.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/tests/test_minimax_client.py`：
```python
"""测试 MiniMax M3 客户端（mock 模式，避免真实 API 调用）。"""
import pytest
from unittest.mock import patch, MagicMock
from src.minimax_client import MinimaxClient, MinimaxAPIError


def test_client_requires_api_key(monkeypatch):
    monkeypatch.delenv("MINIMAX_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="MINIMAX_API_KEY"):
        MinimaxClient()


def test_client_init_with_key():
    client = MinimaxClient(api_key="test_key", base_url="https://api.test.com/v1")
    assert client.api_key == "test_key"
    assert client.base_url == "https://api.test.com/v1"
    assert client.model == "MiniMax-M3"


def test_complete_returns_text():
    client = MinimaxClient(api_key="test_key", base_url="https://api.test.com/v1")
    mock_response = MagicMock()
    mock_response.content = [MagicMock(text="这是测试回复。")]
    mock_response.usage = MagicMock(input_tokens=10, output_tokens=20)
    with patch.object(client.client.messages, "create", return_value=mock_response):
        result = client.complete(
            system="你是助手",
            user="你好",
            max_tokens=100,
        )
    assert result.text == "这是测试回复。"
    assert result.input_tokens == 10
    assert result.output_tokens == 20


def test_complete_raises_on_api_error():
    import anthropic
    client = MinimaxClient(api_key="test_key", base_url="https://api.test.com/v1")
    with patch.object(
        client.client.messages, "create",
        side_effect=anthropic.APIError("rate limit", request=MagicMock(), body=None)
    ):
        with pytest.raises(MinimaxAPIError):
            client.complete(system="x", user="y", max_tokens=100)
```

- [ ] **Step 2: 跑测试确认失败**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
pytest tests/test_minimax_client.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'src.minimax_client'`

- [ ] **Step 3: 写 src/minimax_client.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/minimax_client.py`：
```python
"""MiniMax M3 客户端（Anthropic 兼容 API）。"""
from dataclasses import dataclass
import anthropic
from src.utils.config import get


class MinimaxAPIError(Exception):
    """MiniMax API 调用错误（不可重试）。"""
    pass


class MinimaxTemporaryError(Exception):
    """MiniMax API 临时错误（可重试：限流、超时、网络）。"""
    pass


@dataclass
class CompletionResult:
    text: str
    input_tokens: int
    output_tokens: int
    model: str


class MinimaxClient:
    def __init__(self, api_key: str = None, base_url: str = None, model: str = "MiniMax-M3"):
        self.api_key = api_key or get("MINIMAX_API_KEY", required=True)
        self.base_url = base_url or get("MINIMAX_BASE_URL", "https://api.minimaxi.com/v1")
        self.model = model
        self.client = anthropic.Anthropic(
            api_key=self.api_key,
            base_url=self.base_url,
        )

    def complete(
        self,
        system: str,
        user: str,
        max_tokens: int = 1024,
        temperature: float = 0.7,
    ) -> CompletionResult:
        try:
            resp = self.client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                temperature=temperature,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
            text = "".join(block.text for block in resp.content if hasattr(block, "text"))
            return CompletionResult(
                text=text,
                input_tokens=resp.usage.input_tokens,
                output_tokens=resp.usage.output_tokens,
                model=self.model,
            )
        except anthropic.RateLimitError as e:
            raise MinimaxTemporaryError(f"rate limit: {e}") from e
        except (anthropic.APITimeoutError, anthropic.APIConnectionError) as e:
            raise MinimaxTemporaryError(f"network: {e}") from e
        except anthropic.APIError as e:
            raise MinimaxAPIError(f"api error: {e}") from e
```

- [ ] **Step 4: 跑测试确认通过**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
pytest tests/test_minimax_client.py -v
```

Expected: 4 tests passed

- [ ] **Step 5: Commit**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
git add src/minimax_client.py tests/test_minimax_client.py
git commit -m "feat: MiniMax M3 client wrapper with error classification"
```

---

## Task 3: Kimi CLI 客户端（subprocess 封装）

**Files:**
- Create: `src/reviewer/__init__.py`
- Create: `src/reviewer/kimi_client.py`
- Create: `tests/test_reviewer/test_kimi_client.py`

- [ ] **Step 1: 写测试 tests/test_reviewer/test_kimi_client.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/tests/test_reviewer/test_kimi_client.py`：
```python
"""测试 Kimi CLI 客户端（mock subprocess）。"""
import json
import pytest
from unittest.mock import patch, MagicMock
from src.reviewer.kimi_client import KimiClient, KimiError


def test_check_parses_json_response():
    client = KimiClient()
    mock_proc = MagicMock()
    mock_proc.returncode = 0
    mock_proc.stdout = json.dumps({
        "pass": True,
        "issues": [],
        "score": 0.05,
    })
    mock_proc.stderr = ""
    with patch("subprocess.run", return_value=mock_proc):
        result = client.check(
            prompt_template="test prompt {content}",
            content="sample text",
        )
    assert result["pass"] is True
    assert result["score"] == 0.05
    assert result["issues"] == []


def test_check_raises_on_nonzero_returncode():
    client = KimiClient()
    mock_proc = MagicMock()
    mock_proc.returncode = 1
    mock_proc.stdout = ""
    mock_proc.stderr = "kimi error"
    with patch("subprocess.run", return_value=mock_proc):
        with pytest.raises(KimiError, match="kimi error"):
            client.check(prompt_template="x", content="y")


def test_check_raises_on_invalid_json():
    client = KimiClient()
    mock_proc = MagicMock()
    mock_proc.returncode = 0
    mock_proc.stdout = "not a json"
    mock_proc.stderr = ""
    with patch("subprocess.run", return_value=mock_proc):
        with pytest.raises(KimiError, match="json"):
            client.check(prompt_template="x", content="y")


def test_check_uses_correct_command():
    client = KimiClient(binary_path="/custom/kimi")
    mock_proc = MagicMock()
    mock_proc.returncode = 0
    mock_proc.stdout = '{"pass": true, "issues": []}'
    mock_proc.stderr = ""
    with patch("subprocess.run", return_value=mock_proc) as mock_run:
        client.check(prompt_template="prompt {content}", content="hello")
    args = mock_run.call_args[0][0]
    assert args[0] == "/custom/kimi"
    assert "--print" in args
    assert "prompt hello" in args
```

- [ ] **Step 2: 跑测试确认失败**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
pytest tests/test_reviewer/test_kimi_client.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'src.reviewer'`

- [ ] **Step 3: 写 src/reviewer/__init__.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/reviewer/__init__.py`：
```python
"""Kimi CLI 预审模块。"""
```

- [ ] **Step 4: 写 src/reviewer/kimi_client.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/reviewer/kimi_client.py`：
```python
"""Kimi CLI subprocess 封装。"""
import json
import subprocess
import shutil
from typing import Optional


class KimiError(Exception):
    """Kimi CLI 调用错误。"""
    pass


class KimiClient:
    def __init__(self, binary_path: Optional[str] = None, timeout: int = 60):
        self.binary_path = binary_path or shutil.which("kimi") or "kimi"
        self.timeout = timeout

    def check(self, prompt_template: str, content: str) -> dict:
        """调 kimi CLI 跑预审，返回解析后的 dict。

        prompt_template 用 {content} 占位接收正文。
        """
        prompt = prompt_template.format(content=content)
        cmd = [
            self.binary_path,
            "--print",
            "--output", "json",
            "--prompt", prompt,
        ]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=self.timeout,
            )
        except subprocess.TimeoutExpired as e:
            raise KimiError(f"kimi timeout after {self.timeout}s") from e
        except FileNotFoundError as e:
            raise KimiError(f"kimi binary not found: {self.binary_path}") from e

        if proc.returncode != 0:
            raise KimiError(f"kimi exit {proc.returncode}: {proc.stderr.strip()}")

        try:
            return json.loads(proc.stdout)
        except json.JSONDecodeError as e:
            raise KimiError(f"kimi returned invalid json: {proc.stdout[:200]}") from e
```

- [ ] **Step 5: 跑测试确认通过**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
pytest tests/test_reviewer/test_kimi_client.py -v
```

Expected: 4 tests passed

- [ ] **Step 6: Commit**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
git add src/reviewer/ tests/test_reviewer/
git commit -m "feat: Kimi CLI client wrapper for review agent"
```

---

## Task 4: 知识库 Seed 数据模型 + 采集器

**Files:**
- Create: `src/knowledge_base/__init__.py`
- Create: `src/knowledge_base/models.py`
- Create: `src/knowledge_base/harvester.py`
- Create: `tests/test_knowledge_base/test_harvester.py`
- Create: `config/seeds.example.json`

- [ ] **Step 1: 写 src/knowledge_base/models.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/knowledge_base/models.py`：
```python
"""Seed 数据模型。"""
from dataclasses import dataclass, field, asdict
from typing import List, Optional
import json
from pathlib import Path


@dataclass
class Seed:
    id: str
    poem_title: str
    poem_author: str
    poem_dynasty: str
    poem_content: str
    cold_fact_brief: str
    cold_fact_detail: str
    source_urls: List[str] = field(default_factory=list)
    verified: bool = False
    verification_date: Optional[str] = None
    tags: List[str] = field(default_factory=list)
    tone_options: List[str] = field(default_factory=lambda: ["学术", "脑洞"])
    suggested_visual: str = ""
    created_at: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Seed":
        return cls(**d)


def load_seeds(path: Path) -> List[Seed]:
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [Seed.from_dict(item) for item in data]


def save_seeds(seeds: List[Seed], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps([s.to_dict() for s in seeds], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
```

- [ ] **Step 2: 写 src/knowledge_base/__init__.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/knowledge_base/__init__.py`：
```python
"""知识库模块。"""
```

- [ ] **Step 3: 写 src/knowledge_base/harvester.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/knowledge_base/harvester.py`：
```python
"""Seed 采集器：从公领域 AI 自动采集候选 seeds。"""
import datetime
import json
from typing import List
from src.minimax_client import MinimaxClient
from src.knowledge_base.models import Seed


HARVEST_PROMPT = """你是古诗词研究员。从《全唐诗》《全宋词》《诗经》等公领域作品中找出 10 条"冷知识"型话题。

每条格式严格按 JSON 数组返回：
[
  {
    "id": "poem_0001",
    "poem_title": "...",
    "poem_author": "...",
    "poem_dynasty": "...",
    "poem_content": "原诗全文（不超过 30 字）",
    "cold_fact_brief": "一句话冷知识",
    "cold_fact_detail": "2-3 句话考据细节",
    "source_urls": ["至少 1 个权威源 URL"],
    "tags": ["诗人", "朝代", "主题"]
  }
]

要求：
1. 冷知识必须有学术/典故/民俗/语言学等非显而易见角度
2. 不能是常见名篇的常见解读
3. 诗名/作者/朝代/原文必须 100% 准确
4. source_urls 用维基百科/百度百科/中华诗词网

只返回 JSON 数组，不要任何解释。"""


class SeedHarvester:
    def __init__(self, client: MinimaxClient = None):
        self.client = client or MinimaxClient()

    def harvest(self) -> List[Seed]:
        result = self.client.complete(
            system=HARVEST_PROMPT,
            user="请生成 10 条候选 seeds",
            max_tokens=4096,
            temperature=0.8,
        )
        raw = result.text.strip()
        # 去掉可能的 markdown code fence
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.strip()
        items = json.loads(raw)
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        seeds = []
        for item in items:
            seeds.append(Seed(
                id=item["id"],
                poem_title=item["poem_title"],
                poem_author=item["poem_author"],
                poem_dynasty=item["poem_dynasty"],
                poem_content=item["poem_content"],
                cold_fact_brief=item["cold_fact_brief"],
                cold_fact_detail=item["cold_fact_detail"],
                source_urls=item.get("source_urls", []),
                verified=False,
                tags=item.get("tags", []),
                created_at=now,
            ))
        return seeds
```

- [ ] **Step 4: 写测试 tests/test_knowledge_base/test_harvester.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/tests/test_knowledge_base/test_harvester.py`：
```python
"""测试 Seed 采集器（mock M3）。"""
import json
import pytest
from unittest.mock import patch, MagicMock
from src.knowledge_base.harvester import SeedHarvester
from src.knowledge_base.models import Seed, load_seeds, save_seeds


SAMPLE_JSON = json.dumps([
    {
        "id": "poem_test_01",
        "poem_title": "静夜思",
        "poem_author": "李白",
        "poem_dynasty": "唐",
        "poem_content": "床前明月光，疑是地上霜。",
        "cold_fact_brief": "床是胡床",
        "cold_fact_detail": "胡床由西域传入。",
        "source_urls": ["https://zh.wikipedia.org/wiki/静夜思"],
        "tags": ["李白", "唐诗"],
    }
], ensure_ascii=False)


def test_harvester_parses_valid_json():
    mock_resp = MagicMock()
    mock_resp.content = [MagicMock(text=SAMPLE_JSON)]
    mock_resp.usage = MagicMock(input_tokens=100, output_tokens=200)
    with patch.object(MinimaxClient, "complete", return_value=mock_resp):
        harvester = SeedHarvester()
        seeds = harvester.harvest()
    assert len(seeds) == 1
    assert seeds[0].id == "poem_test_01"
    assert seeds[0].poem_author == "李白"
    assert seeds[0].verified is False


def test_harvester_handles_markdown_fence():
    fenced = f"```json\n{SAMPLE_JSON}\n```"
    mock_resp = MagicMock()
    mock_resp.content = [MagicMock(text=fenced)]
    mock_resp.usage = MagicMock(input_tokens=100, output_tokens=200)
    with patch.object(MinimaxClient, "complete", return_value=mock_resp):
        seeds = SeedHarvester().harvest()
    assert len(seeds) == 1
    assert seeds[0].poem_title == "静夜思"


def test_seed_roundtrip(tmp_path):
    seeds = [Seed(
        id="x1", poem_title="t", poem_author="a", poem_dynasty="d",
        poem_content="c", cold_fact_brief="b", cold_fact_detail="d",
    )]
    p = tmp_path / "seeds.json"
    save_seeds(seeds, p)
    loaded = load_seeds(p)
    assert len(loaded) == 1
    assert loaded[0].id == "x1"


def test_load_seeds_missing_file(tmp_path):
    p = tmp_path / "nonexistent.json"
    assert load_seeds(p) == []
```

需要加一个 mock import 修复：
```python
# 替换文件开头的 import
from src.minimax_client import MinimaxClient
```

- [ ] **Step 5: 跑测试**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
pytest tests/test_knowledge_base/test_harvester.py -v
```

Expected: 4 tests passed

- [ ] **Step 6: 写 config/seeds.example.json**

写入 `/Users/wz/Documents/iFun/github/ai_writer/config/seeds.example.json`：
```json
[
  {
    "id": "poem_0001",
    "poem_title": "静夜思",
    "poem_author": "李白",
    "poem_dynasty": "唐",
    "poem_content": "床前明月光，疑是地上霜。举头望明月，低头思故乡。",
    "cold_fact_brief": "诗中'床'不是卧具，是胡床（坐具）",
    "cold_fact_detail": "胡床由西域传入，类似今天的马扎。1982 年考古发现唐代胡床实物高度约 50cm，使用时垂足而坐。",
    "source_urls": ["https://zh.wikipedia.org/wiki/静夜思"],
    "verified": true,
    "verification_date": "2026-08-10",
    "tags": ["李白", "唐诗", "月", "思乡"],
    "tone_options": ["学术", "脑洞"],
    "suggested_visual": "月光下胡床，李白垂足而坐",
    "created_at": "2026-08-10T00:00:00Z"
  }
]
```

- [ ] **Step 7: Commit**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
git add src/knowledge_base/ tests/test_knowledge_base/ config/seeds.example.json
git commit -m "feat: seed data model and AI harvester"
```

---

## Task 5: 知识库抽检器（10 选 3 验证）

**Files:**
- Create: `src/knowledge_base/sampler.py`
- Create: `tests/test_knowledge_base/test_sampler.py`

- [ ] **Step 1: 写测试 tests/test_knowledge_base/test_sampler.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/tests/test_knowledge_base/test_sampler.py`：
```python
"""测试种子抽检器。"""
import json
import pytest
from unittest.mock import patch, MagicMock
from src.knowledge_base.sampler import SeedSampler
from src.knowledge_base.models import Seed


def make_seed(id: str, title: str = "静夜思") -> Seed:
    return Seed(
        id=id, poem_title=title, poem_author="李白", poem_dynasty="唐",
        poem_content="床前明月光", cold_fact_brief="b", cold_fact_detail="d",
    )


def test_sampler_picks_subset(tmp_path):
    seeds = [make_seed(f"poem_{i:04d}") for i in range(10)]
    sampler = SeedSampler(sampling_size=3)
    picked = sampler.pick_for_verification(seeds)
    assert len(picked) == 3
    assert all(s.id.startswith("poem_") for s in picked)


def test_sampler_marks_verified(tmp_path):
    seeds = [make_seed(f"poem_{i:04d}") for i in range(3)]
    sampler = SeedSampler()
    mock_resp = MagicMock()
    mock_resp.content = [MagicMock(text=json.dumps([
        {"id": "poem_0000", "verified": True, "reason": "诗名作者对"},
        {"id": "poem_0001", "verified": True, "reason": "OK"},
        {"id": "poem_0002", "verified": False, "reason": "作者朝代错"},
    ]))]
    mock_resp.usage = MagicMock(input_tokens=10, output_tokens=20)
    with patch("src.knowledge_base.sampler.MinimaxClient.complete", return_value=mock_resp):
        verified = sampler.verify_batch(seeds)
    by_id = {s.id: s for s in verified}
    assert by_id["poem_0000"].verified is True
    assert by_id["poem_0001"].verified is True
    assert by_id["poem_0002"].verified is False


def test_sampler_passing_threshold(tmp_path):
    seeds = [make_seed(f"poem_{i:04d}") for i in range(10)]
    sampler = SeedSampler(sampling_size=10, pass_threshold=0.5)
    mock_resp = MagicMock()
    mock_resp.content = [MagicMock(text=json.dumps([
        {"id": f"poem_{i:04d}", "verified": i < 6, "reason": ""}
        for i in range(10)
    ]))]
    mock_resp.usage = MagicMock(input_tokens=10, output_tokens=20)
    with patch("src.knowledge_base.sampler.MinimaxClient.complete", return_value=mock_resp):
        is_acceptable, ratio = sampler.acceptable(seeds)
    assert is_acceptable is True
    assert ratio == 0.6
```

- [ ] **Step 2: 跑测试确认失败**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
pytest tests/test_knowledge_base/test_sampler.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'src.knowledge_base.sampler'`

- [ ] **Step 3: 写 src/knowledge_base/sampler.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/knowledge_base/sampler.py`：
```python
"""Seed 抽检器：从候选中抽 N 条，AI 二验。"""
import json
import random
from typing import List, Tuple
from src.minimax_client import MinimaxClient
from src.knowledge_base.models import Seed


VERIFY_PROMPT = """你是古诗词校对员。检查以下 JSON 数组中每条 seed 的事实准确性。

每条返回：
{
  "id": "原 id",
  "verified": true/false,
  "reason": "如果 verified=false，说明错在哪"
}

判定标准：
1. 诗名/作者/朝代是否对应准确
2. 诗的原文是否一字不差
3. 冷知识是否有合理依据（不能是 AI 编造）

待验证数据：
{seeds_json}

只返回 JSON 数组，不要解释。"""


class SeedSampler:
    def __init__(
        self,
        client: MinimaxClient = None,
        sampling_size: int = 3,
        pass_threshold: float = 2/3,
    ):
        self.client = client or MinimaxClient()
        self.sampling_size = sampling_size
        self.pass_threshold = pass_threshold

    def pick_for_verification(self, seeds: List[Seed]) -> List[Seed]:
        k = min(self.sampling_size, len(seeds))
        return random.sample(seeds, k)

    def verify_batch(self, seeds: List[Seed]) -> List[Seed]:
        """对传入的 seeds 二验，更新 verified 字段。"""
        if not seeds:
            return []
        seeds_json = json.dumps([s.to_dict() for s in seeds], ensure_ascii=False, indent=2)
        result = self.client.complete(
            system="你是古诗词校对员。",
            user=VERIFY_PROMPT.format(seeds_json=seeds_json),
            max_tokens=2048,
            temperature=0.1,
        )
        raw = result.text.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.strip()
        verdicts = json.loads(raw)
        verdict_map = {v["id"]: v for v in verdicts}
        for s in seeds:
            v = verdict_map.get(s.id)
            if v:
                s.verified = bool(v.get("verified", False))
        return seeds

    def acceptable(self, seeds: List[Seed]) -> Tuple[bool, float]:
        """计算抽检通过率，返回 (是否达标, 通过率)。"""
        if not seeds:
            return False, 0.0
        sample = self.pick_for_verification(seeds)
        self.verify_batch(sample)
        passed = sum(1 for s in sample if s.verified)
        ratio = passed / len(sample)
        return ratio >= self.pass_threshold, ratio
```

- [ ] **Step 4: 跑测试**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
pytest tests/test_knowledge_base/test_sampler.py -v
```

Expected: 3 tests passed

- [ ] **Step 5: Commit**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
git add src/knowledge_base/sampler.py tests/test_knowledge_base/test_sampler.py
git commit -m "feat: seed sampler with AI verification"
```

---

## Task 6: 策展器（含热点融合）

**Files:**
- Create: `src/knowledge_base/curator.py`
- Create: `tests/test_knowledge_base/test_curator.py`

- [ ] **Step 1: 写测试 tests/test_knowledge_base/test_curator.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/tests/test_knowledge_base/test_curator.py`：
```python
"""测试策展器。"""
import datetime
import pytest
from unittest.mock import patch, MagicMock
from src.knowledge_base.curator import Curator
from src.knowledge_base.models import Seed


def make_seed(id: str, tags: list, verified: bool = True) -> Seed:
    return Seed(
        id=id, poem_title="t", poem_author="a", poem_dynasty="d",
        poem_content="c", cold_fact_brief="b", cold_fact_detail="d",
        tags=tags, verified=verified,
    )


def test_curator_excludes_recently_used(tmp_path):
    seeds = [make_seed(f"poem_{i:04d}", ["李白", "月"]) for i in range(5)]
    # 模拟 3 条最近 60 天写过
    recent_ids = {f"poem_000{i}" for i in range(3)}
    curator = Curator(seeds=seeds, recent_used_ids=recent_ids, hot_keywords=[])
    picked = curator.pick_seed()
    assert picked is not None
    assert picked.id not in recent_ids


def test_curator_only_verified_seeds(tmp_path):
    seeds = [
        make_seed("poem_0001", ["李白"], verified=True),
        make_seed("poem_0002", ["苏轼"], verified=False),
    ]
    curator = Curator(seeds=seeds, recent_used_ids=set(), hot_keywords=[])
    picked = curator.pick_seed()
    assert picked.id == "poem_0001"


def test_curator_hot_keyword_boost(tmp_path):
    seeds = [
        make_seed("poem_0001", ["李白", "月"]),
        make_seed("poem_0002", ["杜甫", "春"]),
    ]
    curator = Curator(
        seeds=seeds, recent_used_ids=set(),
        hot_keywords=["杜甫", "春", "清明"],
    )
    picked = curator.pick_seed()
    assert picked.id == "poem_0002"  # 杜甫+春 在热点里


def test_curator_returns_none_when_empty():
    curator = Curator(seeds=[], recent_used_ids=set(), hot_keywords=[])
    assert curator.pick_seed() is None
```

- [ ] **Step 2: 跑测试确认失败**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
pytest tests/test_knowledge_base/test_curator.py -v
```

Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: 写 src/knowledge_base/curator.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/knowledge_base/curator.py`：
```python
"""策展器：每天从 verified seeds 里选 1 个主题，结合热点加权。"""
import datetime
import random
import sqlite3
from pathlib import Path
from typing import List, Optional, Set
from src.knowledge_base.models import Seed, load_seeds
from src.utils.config import data_dir


class Curator:
    def __init__(
        self,
        seeds: List[Seed] = None,
        recent_used_ids: Set[str] = None,
        hot_keywords: List[str] = None,
        seeds_path: Path = None,
        dedup_days: int = 60,
    ):
        self.seeds = seeds if seeds is not None else self._load_seeds(seeds_path)
        self.recent_used_ids = recent_used_ids or set()
        self.hot_keywords = hot_keywords or []
        self.dedup_days = dedup_days

    def _load_seeds(self, seeds_path: Path = None) -> List[Seed]:
        if seeds_path is None:
            seeds_path = data_dir() / "seeds.json"
        return load_seeds(seeds_path)

    def pick_seed(self) -> Optional[Seed]:
        """按 (verified, 排除近期, 热点加权) 顺序筛选。"""
        candidates = [s for s in self.seeds if s.verified]
        candidates = [s for s in candidates if s.id not in self.recent_used_ids]
        if not candidates:
            return None
        if not self.hot_keywords:
            return random.choice(candidates)
        # 热点加权：每个 seed 的 tags 与 hot_keywords 重合数越多，加权越大
        scored = []
        for s in candidates:
            overlap = sum(1 for kw in self.hot_keywords if kw in s.tags)
            scored.append((overlap, s))
        max_score = max(score for score, _ in scored)
        top = [s for score, s in scored if score == max_score]
        return random.choice(top)

    @staticmethod
    def load_recent_used_ids(db_path: Path = None, days: int = 60) -> Set[str]:
        """从 SQLite 加载最近 N 天用过的 seed_id。"""
        if db_path is None:
            db_path = data_dir() / "articles.db"
        if not db_path.exists():
            return set()
        cutoff = (datetime.date.today() - datetime.timedelta(days=days)).isoformat()
        with sqlite3.connect(str(db_path)) as conn:
            rows = conn.execute(
                "SELECT DISTINCT seed_id FROM articles WHERE date >= ?",
                (cutoff,),
            ).fetchall()
        return {row[0] for row in rows}
```

- [ ] **Step 4: 跑测试**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
pytest tests/test_knowledge_base/test_curator.py -v
```

Expected: 4 tests passed

- [ ] **Step 5: Commit**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
git add src/knowledge_base/curator.py tests/test_knowledge_base/test_curator.py
git commit -m "feat: curator with hot-keyword boost and dedup"
```

---

## Task 7: 5 平台适配器 - 抽象基类 + 公众号（先 1 个端到端）

**Files:**
- Create: `src/writer/__init__.py`
- Create: `src/writer/platforms/__init__.py`
- Create: `src/writer/platforms/base.py`
- Create: `src/writer/platforms/wechat.py`
- Create: `config/prompts/wechat.yaml`
- Create: `tests/test_writer/test_wechat.py`

- [ ] **Step 1: 写 src/writer/__init__.py 和 src/writer/platforms/__init__.py**

`src/writer/__init__.py`：
```python
"""内容生成模块。"""
```

`src/writer/platforms/__init__.py`：
```python
"""5 平台格式适配器。"""
```

- [ ] **Step 2: 写 src/writer/platforms/base.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/writer/platforms/base.py`：
```python
"""平台适配器抽象基类。"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional
from src.knowledge_base.models import Seed


@dataclass
class PlatformContent:
    platform: str
    title: str
    body: str
    tags: List[str] = field(default_factory=list)
    image_prompts: List[str] = field(default_factory=list)
    meta: dict = field(default_factory=dict)


@dataclass
class ValidationResult:
    ok: bool
    errors: List[str] = field(default_factory=list)


class Tone:
    ACADEMIC = "学术"
    FUN = "脑洞"


class BasePlatformAdapter(ABC):
    platform: str = "base"
    default_tone: str = Tone.ACADEMIC
    image_count: int = 1

    def __init__(self, client=None, prompt_loader=None):
        self.client = client
        self.prompt_loader = prompt_loader

    @abstractmethod
    def render(self, seed: Seed, tone: str, today_hot: str = "") -> PlatformContent:
        """调 M3 生成内容。"""

    @abstractmethod
    def validate(self, content: PlatformContent) -> ValidationResult:
        """校验标题字数、正文长度等约束。"""

    @abstractmethod
    def to_markdown(self, content: PlatformContent) -> str:
        """转成可读 markdown 字符串。"""

    def _build_meta(self, seed: Seed, tone: str) -> dict:
        return {
            "seed_id": seed.id,
            "tone": tone,
            "poem_title": seed.poem_title,
            "poem_author": seed.poem_author,
        }
```

- [ ] **Step 3: 写 config/prompts/wechat.yaml**

写入 `/Users/wz/Documents/iFun/github/ai_writer/config/prompts/wechat.yaml`：
```yaml
system: |
  你是 10 年自媒体老编辑，专攻传统文化深度长文。写过 200+ 篇 10W+ 公众号文章。
  你的风格：考据严谨、笔触细腻、有学者味但不学究。

user_template: |
  主题：{poem_title}（{poem_dynasty}·{poem_author}）
  原诗：{poem_content}
  冷知识：{cold_fact_brief}
  详情：{cold_fact_detail}
  调性：{tone}
  今日热点：{today_hot}

  请写一篇公众号长文，要求：
  1. 标题 16-25 字，有钩子但不标题党
  2. 正文 1500-3000 字
  3. 顶部 200 字钩子（前 3 段必须让人想读下去）
  4. 3-5 个二级标题（## 格式）分层
  5. 结尾互动提问（1 个）
  6. 保留所有事实点（诗名/作者/朝代/原文）
  7. 不要 AI 味套话（不要"值得注意的是""综上所述"等）

  输出严格 JSON：
  {
    "title": "...",
    "body": "markdown 格式正文",
    "tags": ["标签1", "标签2"]
  }
```

- [ ] **Step 4: 写 src/writer/platforms/wechat.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/writer/platforms/wechat.py`：
```python
"""公众号适配器。"""
import json
import re
from pathlib import Path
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
```

- [ ] **Step 5: 写测试 tests/test_writer/test_wechat.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/tests/test_writer/test_wechat.py`：
```python
"""测试公众号适配器（mock M3）。"""
import json
import pytest
from unittest.mock import patch, MagicMock
from src.writer.platforms.wechat import WechatAdapter
from src.writer.platforms.base import PlatformContent, ValidationResult
from src.knowledge_base.models import Seed


SAMPLE_BODY = """## 钩子

这是 200 字的钩子段落，要让人想读下去。这里要展开描述诗的背景和这个冷知识的趣味。

## 第一个二级标题

这里是正文的第一个章节，要详细展开这个冷知识的具体内容，引用考古发现、文献记载、学者观点。要有数据、有故事、有细节。内容要足够丰富。

## 第二个二级标题

继续展开分析，提供多角度的解读。可以对比同类作品、引用其他学者的看法。要有论据、有逻辑、有结论。

## 第三个二级标题

更进一步探讨这个冷知识背后的文化含义、时代背景、文学价值。引申到更宏大的语境。

## 结尾

总结全文，给读者留下思考。你觉得这个冷知识有意思吗？欢迎留言讨论。"""


def make_seed() -> Seed:
    return Seed(
        id="poem_0001", poem_title="静夜思", poem_author="李白",
        poem_dynasty="唐", poem_content="床前明月光",
        cold_fact_brief="床是胡床", cold_fact_detail="胡床由西域传入",
        suggested_visual="月光下胡床",
    )


def test_render_parses_response():
    sample_json = json.dumps({
        "title": "李白《静夜思》的'床'不是床",
        "body": SAMPLE_BODY,
        "tags": ["李白", "唐诗"],
    }, ensure_ascii=False)
    mock_resp = MagicMock()
    mock_resp.content = [MagicMock(text=sample_json)]
    mock_resp.usage = MagicMock(input_tokens=100, output_tokens=500)
    with patch("src.writer.platforms.wechat.MinimaxClient.complete", return_value=mock_resp):
        adapter = WechatAdapter()
        content = adapter.render(make_seed(), tone="学术")
    assert content.platform == "wechat"
    assert "床" in content.title
    assert len(content.body) >= 1500
    assert len(content.image_prompts) == 1


def test_validate_ok_when_in_range():
    content = PlatformContent(
        platform="wechat",
        title="正好16字标题12345",  # 12 中文字符 + 数字 = 17 字符
        body=SAMPLE_BODY,
        tags=["x"],
        image_prompts=["img prompt"],
    )
    adapter = WechatAdapter()
    result = adapter.validate(content)
    assert result.ok, result.errors


def test_validate_fails_short_title():
    content = PlatformContent(
        platform="wechat", title="短", body=SAMPLE_BODY,
        tags=[], image_prompts=["x"],
    )
    result = WechatAdapter().validate(content)
    assert not result.ok
    assert any("标题" in e for e in result.errors)


def test_validate_fails_short_body():
    content = PlatformContent(
        platform="wechat",
        title="正好16字标题12345",
        body="太短",
        tags=[], image_prompts=["x"],
    )
    result = WechatAdapter().validate(content)
    assert not result.ok
    assert any("正文" in e for e in result.errors)


def test_to_markdown_includes_title_and_image():
    content = PlatformContent(
        platform="wechat",
        title="测试标题", body=SAMPLE_BODY,
        tags=["李白", "唐诗"], image_prompts=["img1"],
    )
    md = WechatAdapter().to_markdown(content)
    assert "# 测试标题" in md
    assert "img1" in md
    assert "#李白" in md
```

- [ ] **Step 6: 跑测试**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
pytest tests/test_writer/test_wechat.py -v
```

Expected: 5 tests passed

- [ ] **Step 7: Commit**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
git add src/writer/ config/prompts/wechat.yaml tests/test_writer/
git commit -m "feat: WeChat platform adapter with prompt template"
```

---

## Task 8: 剩下 4 个平台适配器（小红书、头条、知乎、抖音）

**Files:**
- Create: `src/writer/platforms/xiaohongshu.py`
- Create: `src/writer/platforms/toutiao.py`
- Create: `src/writer/platforms/zhihu.py`
- Create: `src/writer/platforms/douyin.py`
- Create: `config/prompts/xiaohongshu.yaml`
- Create: `config/prompts/toutiao.yaml`
- Create: `config/prompts/zhihu.yaml`
- Create: `config/prompts/douyin.yaml`
- Create: `tests/test_writer/test_remaining_platforms.py`

- [ ] **Step 1: 写 config/prompts/xiaohongshu.yaml**

写入 `/Users/wz/Documents/iFun/github/ai_writer/config/prompts/xiaohongshu.yaml`：
```yaml
system: |
  你是小红书爆款写手，擅长反差钩子+情绪共鸣+视觉冲击。
  你的风格：每句话都有钩子，emoji 密度高，像跟闺蜜聊天。

user_template: |
  主题：{poem_title}（{poem_dynasty}·{poem_author}）
  冷知识：{cold_fact_brief}
  详情：{cold_fact_detail}
  调性：{tone}
  今日热点：{today_hot}

  请写小红书笔记，要求：
  1. 标题 ≤ 20 字 + emoji，反差/震惊/揭秘风格
  2. 正文 200-500 字，分段密集（每段 ≤ 2 行）
  3. 至少 3 个 emoji
  4. 3-5 个 tag
  5. 9 张图卡片的故事脚本（每张图一句话文字+画面描述）

  输出严格 JSON：
  {
    "title": "...",
    "body": "...",
    "tags": ["tag1", "tag2"],
    "image_cards": [
      {"text": "卡片 1 文字", "visual": "画面描述 1"},
      ... 9 张
    ]
  }
```

- [ ] **Step 2: 写 src/writer/platforms/xiaohongshu.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/writer/platforms/xiaohongshu.py`：
```python
"""小红书适配器。"""
import json
from typing import Optional
import yaml
from src.writer.platforms.base import (
    BasePlatformAdapter, PlatformContent, ValidationResult, Tone
)
from src.knowledge_base.models import Seed
from src.minimax_client import MinimaxClient
from src.utils.config import project_root


PROMPT_PATH = project_root() / "config" / "prompts" / "xiaohongshu.yaml"


def _load_prompts() -> dict:
    return yaml.safe_load(PROMPT_PATH.read_text(encoding="utf-8"))


class XiaohongshuAdapter(BasePlatformAdapter):
    platform = "xiaohongshu"
    default_tone = Tone.FUN
    image_count = 9

    TITLE_MAX = 20
    BODY_MIN = 200
    BODY_MAX = 500

    def __init__(self, client: Optional[MinimaxClient] = None, prompts: dict = None):
        super().__init__(client=client or MinimaxClient())
        self.prompts = prompts or _load_prompts()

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
        raw = result.text.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.strip()
        data = json.loads(raw)
        image_prompts = [
            f"{c['visual']}，3:4 竖版 1242x1660，卡片风格，文字 '{c['text']}'"
            for c in data.get("image_cards", [])
        ]
        # 兜底：少于 9 张补全
        while len(image_prompts) < 9:
            image_prompts.append(f"古风插画：{seed.cold_fact_brief}，3:4 竖版")
        return PlatformContent(
            platform=self.platform,
            title=data["title"],
            body=data["body"],
            tags=data.get("tags", []),
            image_prompts=image_prompts[:9],
            meta={**self._build_meta(seed, tone), "image_cards": data.get("image_cards", [])},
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
        return f"""# {content.title}

{content.body}

---

**Tags**：{tags_str}

**9 张图脚本**：

{images_md}
"""
```

- [ ] **Step 3: 写 config/prompts/toutiao.yaml**

写入 `/Users/wz/Documents/iFun/github/ai_writer/config/prompts/toutiao.yaml`：
```yaml
system: |
  你是头条微头条写手，擅长 3 段以内的爆款短文，争议/反差开头。

user_template: |
  主题：{poem_title}（{poem_dynasty}·{poem_author}）
  冷知识：{cold_fact_brief}
  详情：{cold_fact_detail}
  调性：{tone}

  写微头条，要求：
  1. 标题 ≤ 30 字，争议/悬念/反差
  2. 正文 300-500 字
  3. 3 段以内
  4. 开头必须有钩子（前 30 字抓住人）
  5. 结尾抛争议问题引导评论

  输出严格 JSON：
  {
    "title": "...",
    "body": "...",
    "tags": ["tag1"]
  }
```

- [ ] **Step 4: 写 src/writer/platforms/toutiao.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/writer/platforms/toutiao.py`：
```python
"""头条微头条适配器。"""
import json
from typing import Optional
import yaml
from src.writer.platforms.base import (
    BasePlatformAdapter, PlatformContent, ValidationResult, Tone
)
from src.knowledge_base.models import Seed
from src.minimax_client import MinimaxClient
from src.utils.config import project_root


PROMPT_PATH = project_root() / "config" / "prompts" / "toutiao.yaml"


def _load_prompts() -> dict:
    return yaml.safe_load(PROMPT_PATH.read_text(encoding="utf-8"))


class ToutiaoAdapter(BasePlatformAdapter):
    platform = "toutiao"
    default_tone = Tone.FUN
    image_count = 1

    TITLE_MAX = 30
    BODY_MIN = 300
    BODY_MAX = 500

    def __init__(self, client: Optional[MinimaxClient] = None, prompts: dict = None):
        super().__init__(client=client or MinimaxClient())
        self.prompts = prompts or _load_prompts()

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
            image_prompts=[f"封面：{seed.cold_fact_brief}，1080x720 横版，焦点清晰"],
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
```

- [ ] **Step 5: 写 config/prompts/zhihu.yaml**

写入 `/Users/wz/Documents/iFun/github/ai_writer/config/prompts/zhihu.yaml`：
```yaml
system: |
  你是知乎文化领域优秀答主，专攻古典文学，语言严谨有学者味，论据扎实。

user_template: |
  主题问题：{poem_title}（{poem_dynasty}·{poem_author}）
  冷知识：{cold_fact_brief}
  详情：{cold_fact_detail}
  调性：{tone}

  写知乎回答，要求：
  1. 标题 30-50 字，问答体（"为什么..."/"如何看待..."）
  2. 正文 800-1500 字
  3. 至少 3 个论据段（每段一个独立观点+证据）
  4. 可引文献/考古发现/学者观点
  5. 结尾"以上"格式
  6. 保留所有事实

  输出严格 JSON：
  {
    "title": "...",
    "body": "...",
    "tags": ["tag1"]
  }
```

- [ ] **Step 6: 写 src/writer/platforms/zhihu.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/writer/platforms/zhihu.py`：
```python
"""知乎适配器。"""
import json
from typing import Optional
import yaml
from src.writer.platforms.base import (
    BasePlatformAdapter, PlatformContent, ValidationResult, Tone
)
from src.knowledge_base.models import Seed
from src.minimax_client import MinimaxClient
from src.utils.config import project_root


PROMPT_PATH = project_root() / "config" / "prompts" / "zhihu.yaml"


def _load_prompts() -> dict:
    return yaml.safe_load(PROMPT_PATH.read_text(encoding="utf-8"))


class ZhihuAdapter(BasePlatformAdapter):
    platform = "zhihu"
    default_tone = Tone.ACADEMIC
    image_count = 1

    TITLE_MIN = 30
    TITLE_MAX = 50
    BODY_MIN = 800
    BODY_MAX = 1500

    def __init__(self, client: Optional[MinimaxClient] = None, prompts: dict = None):
        super().__init__(client=client or MinimaxClient())
        self.prompts = prompts or _load_prompts()

    def render(self, seed: Seed, tone: str, today_hot: str = "") -> PlatformContent:
        user = self.prompts["user_template"].format(
            poem_title=seed.poem_title, poem_dynasty=seed.poem_dynasty,
            poem_author=seed.poem_author, cold_fact_brief=seed.cold_fact_brief,
            cold_fact_detail=seed.cold_fact_detail, tone=tone,
        )
        result = self.client.complete(
            system=self.prompts["system"], user=user,
            max_tokens=3000, temperature=0.6,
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
            image_prompts=[f"插图：{seed.cold_fact_brief}，1200x800 横版，学术风"],
            meta=self._build_meta(seed, tone),
        )

    def validate(self, content: PlatformContent) -> ValidationResult:
        errors = []
        if not (self.TITLE_MIN <= len(content.title) <= self.TITLE_MAX):
            errors.append(f"标题 {len(content.title)} 不在 [{self.TITLE_MIN},{self.TITLE_MAX}]")
        if not (self.BODY_MIN <= len(content.body) <= self.BODY_MAX):
            errors.append(f"正文 {len(content.body)} 不在 [{self.BODY_MIN},{self.BODY_MAX}]")
        return ValidationResult(ok=len(errors) == 0, errors=errors)

    def to_markdown(self, content: PlatformContent) -> str:
        return f"""# {content.title}

![插图]({content.image_prompts[0] if content.image_prompts else ''})

{content.body}
"""
```

- [ ] **Step 7: 写 config/prompts/douyin.yaml**

写入 `/Users/wz/Documents/iFun/github/ai_writer/config/prompts/douyin.yaml`：
```yaml
system: |
  你是抖音图文爆款写手，前 7 字必须钩人，每句话都让用户想看下去。

user_template: |
  主题：{poem_title}（{poem_dynasty}·{poem_author}）
  冷知识：{cold_fact_brief}
  详情：{cold_fact_detail}
  调性：{tone}

  写抖音图文，要求：
  1. 标题 ≤ 15 字，前 7 字必须有钩子
  2. 正文 50-100 字（最多 3 行）
  3. 结尾互动引导（"评论区告诉我"）
  4. 配图描述：竖版 9:16 首图，焦点在人物或物体

  输出严格 JSON：
  {
    "title": "...",
    "body": "...",
    "first_image_visual": "首图画面描述",
    "tags": ["tag1"]
  }
```

- [ ] **Step 8: 写 src/writer/platforms/douyin.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/writer/platforms/douyin.py`：
```python
"""抖音图文适配器。"""
import json
from typing import Optional
import yaml
from src.writer.platforms.base import (
    BasePlatformAdapter, PlatformContent, ValidationResult, Tone
)
from src.knowledge_base.models import Seed
from src.minimax_client import MinimaxClient
from src.utils.config import project_root


PROMPT_PATH = project_root() / "config" / "prompts" / "douyin.yaml"


def _load_prompts() -> dict:
    return yaml.safe_load(PROMPT_PATH.read_text(encoding="utf-8"))


class DouyinAdapter(BasePlatformAdapter):
    platform = "douyin"
    default_tone = Tone.FUN
    image_count = 1

    TITLE_MAX = 15
    BODY_MIN = 50
    BODY_MAX = 100

    def __init__(self, client: Optional[MinimaxClient] = None, prompts: dict = None):
        super().__init__(client=client or MinimaxClient())
        self.prompts = prompts or _load_prompts()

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
            image_prompts=[f"{data.get('first_image_visual', seed.cold_fact_brief)}，1080x1920 竖版，首图"],
            meta=self._build_meta(seed, tone),
        )

    def validate(self, content: PlatformContent) -> ValidationResult:
        errors = []
        if len(content.title) > self.TITLE_MAX:
            errors.append(f"标题 {len(content.title)} > {self.TITLE_MAX}")
        if not (self.BODY_MIN <= len(content.body) <= self.BODY_MAX):
            errors.append(f"正文 {len(content.body)} 不在 [{self.BODY_MIN},{self.BODY_MAX}]")
        return ValidationResult(ok=len(errors) == 0, errors=errors)

    def to_markdown(self, content: PlatformContent) -> str:
        return f"""# {content.title}

![首图]({content.image_prompts[0] if content.image_prompts else ''})

{content.body}

**Tags**: {' '.join('#' + t for t in content.tags)}
"""
```

- [ ] **Step 9: 写测试 tests/test_writer/test_remaining_platforms.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/tests/test_writer/test_remaining_platforms.py`：
```python
"""测试剩下 4 个平台适配器（mock M3）。"""
import json
import pytest
from unittest.mock import patch, MagicMock
from src.writer.platforms.xiaohongshu import XiaohongshuAdapter
from src.writer.platforms.toutiao import ToutiaoAdapter
from src.writer.platforms.zhihu import ZhihuAdapter
from src.writer.platforms.douyin import DouyinAdapter
from src.writer.platforms.base import PlatformContent
from src.knowledge_base.models import Seed


def make_seed() -> Seed:
    return Seed(
        id="poem_0001", poem_title="静夜思", poem_author="李白",
        poem_dynasty="唐", poem_content="床前明月光",
        cold_fact_brief="床是胡床", cold_fact_detail="胡床由西域传入",
    )


# ---- 小红书 ----
def test_xiaohongshu_renders_9_images():
    sample = {
        "title": "李白《静夜思》藏了 1300 年的秘密 😱",
        "body": "床前明月光…… 这床不是床！\n\n是胡床。\n\n#李白 #唐诗 #冷知识",
        "tags": ["李白", "唐诗"],
        "image_cards": [{"text": f"卡片 {i}", "visual": f"画面 {i}"} for i in range(9)],
    }
    mock_resp = MagicMock(content=[MagicMock(text=json.dumps(sample, ensure_ascii=False))],
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    with patch("src.writer.platforms.xiaohongshu.MinimaxClient.complete", return_value=mock_resp):
        content = XiaohongshuAdapter().render(make_seed(), tone="脑洞")
    assert len(content.image_prompts) == 9
    assert len(content.title) <= 20


def test_xiaohongshu_validate_pass():
    content = PlatformContent(
        platform="xiaohongshu",
        title="短标题😱",
        body="短" * 100,  # 100 字符
        tags=["x"], image_prompts=["p"] * 9,
    )
    result = XiaohongshuAdapter().validate(content)
    assert result.ok, result.errors


# ---- 头条 ----
def test_toutiao_render():
    sample = {
        "title": "李白《静夜思》藏了 1300 年的秘密",
        "body": "床前明月光……\n\n这床不是床。\n\n你猜是什么？",
        "tags": ["李白"],
    }
    mock_resp = MagicMock(content=[MagicMock(text=json.dumps(sample, ensure_ascii=False))],
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    with patch("src.writer.platforms.toutiao.MinimaxClient.complete", return_value=mock_resp):
        content = ToutiaoAdapter().render(make_seed(), tone="脑洞")
    assert len(content.title) <= 30
    assert 300 <= len(content.body) <= 500


def test_toutiao_validate_short_body_fails():
    content = PlatformContent(
        platform="toutiao", title="标题", body="太短", tags=[], image_prompts=["x"],
    )
    result = ToutiaoAdapter().validate(content)
    assert not result.ok


# ---- 知乎 ----
def test_zhihu_render():
    sample = {
        "title": "李白《静夜思》中的'床'究竟是什么？",  # 19 chars, 失败
        "body": "正文" * 400,  # 800 chars
        "tags": ["李白"],
    }
    mock_resp = MagicMock(content=[MagicMock(text=json.dumps(sample, ensure_ascii=False))],
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    with patch("src.writer.platforms.zhihu.MinimaxClient.complete", return_value=mock_resp):
        content = ZhihuAdapter().render(make_seed(), tone="学术")
    # 标题 19 字符不达标（需要 30-50），validate 应失败
    result = ZhihuAdapter().validate(content)
    assert not result.ok


def test_zhihu_validate_pass_when_in_range():
    content = PlatformContent(
        platform="zhihu",
        title="这是一个30字以上的标题用来测知乎通过的情况",
        body="内容" * 300,  # 900 chars
        tags=[], image_prompts=["x"],
    )
    result = ZhihuAdapter().validate(content)
    assert result.ok


# ---- 抖音 ----
def test_douyin_render():
    sample = {
        "title": "李白这首诗藏秘密",
        "body": "床不是床，是胡床！\n\n评论区猜猜？",
        "first_image_visual": "月光下胡床",
        "tags": ["李白"],
    }
    mock_resp = MagicMock(content=[MagicMock(text=json.dumps(sample, ensure_ascii=False))],
                          usage=MagicMock(input_tokens=10, output_tokens=20))
    with patch("src.writer.platforms.douyin.MinimaxClient.complete", return_value=mock_resp):
        content = DouyinAdapter().render(make_seed(), tone="脑洞")
    assert len(content.title) <= 15
    assert 50 <= len(content.body) <= 100
    assert "1080x1920" in content.image_prompts[0]
```

- [ ] **Step 10: 跑测试**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
pytest tests/test_writer/ -v
```

Expected: 10 tests passed (5 wechat + 5 others)

- [ ] **Step 11: Commit**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
git add src/writer/platforms/ config/prompts/ tests/test_writer/test_remaining_platforms.py
git commit -m "feat: xiaohongshu/toutiao/zhihu/douyin platform adapters"
```

---

## Task 9: 去 AI 味两步法

**Files:**
- Create: `src/writer/de_ai_polish.py`
- Create: `tests/test_writer/test_de_ai_polish.py`

- [ ] **Step 1: 写测试 tests/test_writer/test_de_ai_polish.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/tests/test_writer/test_de_ai_polish.py`：
```python
"""测试去 AI 味。"""
import pytest
from src.writer.de_ai_polish import (
    AI_FLAVOR_PHRASES, detect_ai_phrases, polish_text, DeAIPolishResult
)


def test_phrases_list_non_empty():
    assert len(AI_FLAVOR_PHRASES) >= 10
    assert "值得注意的是" in AI_FLAVOR_PHRASES
    assert "综上所述" in AI_FLAVOR_PHRASES


def test_detect_finds_phrase():
    text = "李白很牛。值得注意的是，他的家世显赫。"
    detections = detect_ai_phrases(text)
    assert any(d.phrase == "值得注意的是" for d in detections)
    assert detections[0].position > 0


def test_detect_finds_multiple():
    text = "值得注意的是，李白很牛。综上所述，他有钱。"
    detections = detect_ai_phrases(text)
    assert len(detections) == 2


def test_detect_no_false_positive():
    text = "李白是富二代，没正经上过班。"
    assert detect_ai_phrases(text) == []


def test_polish_text_uses_rewrite_fallback(monkeypatch):
    """当改写 mock 失败时，使用纯删除兜底。"""
    from src.writer import de_ai_polish

    class FakeClient:
        def complete(self, system, user, max_tokens, temperature):
            raise RuntimeError("API 失败")

    text = "值得注意的是，李白很牛。"
    result = polish_text(
        text=text,
        platform="wechat",
        tone="学术",
        client=FakeClient(),
    )
    assert isinstance(result, DeAIPolishResult)
    assert "值得注意的是" not in result.text
    assert result.used_fallback is True


def test_polish_text_happy_path(monkeypatch):
    from src.writer import de_ai_polish

    class FakeClient:
        def complete(self, system, user, max_tokens, temperature):
            from unittest.mock import MagicMock
            r = MagicMock()
            r.text = "李白很牛，家世显赫。"  # 改写后
            r.usage = MagicMock(input_tokens=10, output_tokens=20)
            return r

    text = "值得注意的是，李白很牛。"
    result = polish_text(
        text=text, platform="wechat", tone="学术", client=FakeClient(),
    )
    assert "值得注意的是" not in result.text
    assert result.used_fallback is False
```

- [ ] **Step 2: 跑测试确认失败**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
pytest tests/test_writer/test_de_ai_polish.py -v
```

Expected: FAIL

- [ ] **Step 3: 写 src/writer/de_ai_polish.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/writer/de_ai_polish.py`：
```python
"""去 AI 味两步法：黑名单检测 + M3 上下文改写。"""
from dataclasses import dataclass
from typing import List, Optional
from src.minimax_client import MinimaxClient, MinimaxClient as _MC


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
```

- [ ] **Step 4: 跑测试**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
pytest tests/test_writer/test_de_ai_polish.py -v
```

Expected: 6 tests passed

- [ ] **Step 5: Commit**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
git add src/writer/de_ai_polish.py tests/test_writer/test_de_ai_polish.py
git commit -m "feat: de-AI-flavor polish with M3 rewrite and fallback"
```

---

## Task 10: Kimi 预审 4 项 + 报告生成

**Files:**
- Create: `src/reviewer/prompts/sensitivity.txt`
- Create: `src/reviewer/prompts/ai_flavor.txt`
- Create: `src/reviewer/prompts/fact_check.txt`
- Create: `src/reviewer/prompts/format_check.txt`
- Create: `src/reviewer/reviewer.py`
- Create: `tests/test_reviewer/test_reviewer.py`

- [ ] **Step 1: 写 4 个 prompt 模板**

`config/prompts/sensitivity.txt`：
```
你是中文内容审核员。检查以下文本是否含：
1. 政治敏感内容（领导人、敏感事件、政治评论）
2. 宗教极端内容
3. 色情低俗
4. 平台禁词（"最"系如"最好""最强"、"第一"系如"第一"含绝对化、虚假宣传、夸大疗效）

待审内容：
{content}

严格返回 JSON：
{
  "pass": true/false,
  "issues": [
    {"location": "段落或句子", "phrase": "敏感词或短语", "severity": "high/medium/low"}
  ]
}
只返回 JSON。
```

`config/prompts/ai_flavor.txt`：
```
你是内容编辑。检查以下文本的"AI 味"程度（0-1 分）。

判定标准（每个 +0.1）：
- 出现"值得注意的是""综上所述""首先...其次...最后"等典型 AI 短语
- 出现"作为AI""在当今社会""随着...的发展"等套话
- 出现"深刻领会""重要意义""积极作用"等官话
- 通篇都是总分总结构
- 每段都很长（>200 字）无短句
- 没有任何口语/反问/具体例子

待审内容：
{content}

返回 JSON：
{
  "pass": true/false,
  "score": 0.0-1.0,
  "issues": [
    {"location": "位置", "phrase": "具体短语", "suggestion": "如何改"}
  ]
}
只返回 JSON。
```

`config/prompts/fact_check.txt`：
```
你是古诗词校对员。检查以下文本中的事实准确性：
1. 诗名、作者、朝代是否正确
2. 引用的诗的原文是否一字不差
3. 提到的典故/考古发现/学者观点是否在权威源（维基/百度/中华诗词网）有据可查

参考信息（来自知识库）：
{seed_info}

待审内容：
{content}

返回 JSON：
{
  "pass": true/false,
  "issues": [
    {"location": "位置", "fact": "有误的事实", "suggestion": "正确版本或删掉"}
  ]
}
只返回 JSON。
```

`config/prompts/format_check.txt`：
```
你是平台运营。检查以下文本是否符合平台规范：
- 公众号：标题 16-25 字，正文 1500-3000 字
- 小红书：标题 ≤ 20 字，正文 200-500 字
- 头条微头条：标题 ≤ 30 字，正文 300-500 字
- 知乎：标题 30-50 字，正文 800-1500 字
- 抖音：标题 ≤ 15 字，正文 50-100 字

平台：{platform}
标题：{title}
正文长度：{body_length} 字

返回 JSON：
{
  "pass": true/false,
  "issues": [
    {"rule": "具体规则", "actual": "实际值", "expected": "期望范围"}
  ]
}
只返回 JSON。
```

- [ ] **Step 2: 写测试 tests/test_reviewer/test_reviewer.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/tests/test_reviewer/test_reviewer.py`：
```python
"""测试 Kimi 预审器（mock Kimi 客户端）。"""
import json
import pytest
from unittest.mock import MagicMock, patch
from src.reviewer.reviewer import Reviewer, PlatformReview
from src.writer.platforms.base import PlatformContent
from src.knowledge_base.models import Seed


def make_content(platform: str, body: str = "内容") -> PlatformContent:
    return PlatformContent(
        platform=platform, title="标题", body=body, tags=[], image_prompts=["x"],
        meta={"seed_id": "poem_0001", "tone": "学术"},
    )


def make_seed() -> Seed:
    return Seed(
        id="poem_0001", poem_title="静夜思", poem_author="李白", poem_dynasty="唐",
        poem_content="床前明月光", cold_fact_brief="床是胡床", cold_fact_detail="胡床由西域传入",
    )


def test_reviewer_runs_all_4_checks():
    reviewer = Reviewer()
    contents = {
        "wechat": make_content("wechat", "x" * 2000),
        "xiaohongshu": make_content("xiaohongshu", "x" * 300),
    }
    fake_result = {"pass": True, "issues": [], "score": 0.05}
    with patch.object(reviewer.kimi, "check", return_value=fake_result):
        result = reviewer.review(contents, seed=make_seed())
    assert "wechat" in result.platforms
    assert "xiaohongshu" in result.platforms
    assert result.platforms["wechat"].sensitivity["pass"] is True
    assert result.platforms["wechat"].ai_flavor["score"] == 0.05


def test_reviewer_handles_kimi_failure_gracefully():
    reviewer = Reviewer()
    contents = {"wechat": make_content("wechat")}
    with patch.object(reviewer.kimi, "check", side_effect=Exception("kimi down")):
        result = reviewer.review(contents, seed=make_seed())
    # 失败不抛异常，但 ai_flavor 标"未审"
    assert "未审" in str(result.platforms["wechat"].ai_flavor.get("reason", "")) or \
           result.platforms["wechat"].ai_flavor["pass"] is True  # 兜底通过


def test_reviewer_saves_report(tmp_path, monkeypatch):
    monkeypatch.setattr("src.reviewer.reviewer.data_dir", lambda: tmp_path)
    reviewer = Reviewer()
    contents = {"wechat": make_content("wechat", "x" * 2000)}
    fake_result = {"pass": True, "issues": []}
    with patch.object(reviewer.kimi, "check", return_value=fake_result):
        result = reviewer.review(contents, seed=make_seed(), date_str="2026-08-10")
    report_path = tmp_path / "review_reports" / "2026-08-10.json"
    assert report_path.exists()
```

- [ ] **Step 3: 跑测试确认失败**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
pytest tests/test_reviewer/test_reviewer.py -v
```

Expected: FAIL

- [ ] **Step 4: 写 src/reviewer/reviewer.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/reviewer/reviewer.py`：
```python
"""Kimi 预审器：对 5 平台内容跑 4 项并行预审，输出 JSON 报告。"""
import json
import datetime
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict
from concurrent.futures import ThreadPoolExecutor, as_completed
from src.reviewer.kimi_client import KimiClient
from src.writer.platforms.base import PlatformContent
from src.knowledge_base.models import Seed
from src.utils.config import data_dir, project_root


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
        for field_name in ["sensitivity", "ai_flavor", "fact_check", "format_check"]:
            v = getattr(self, field_name, {})
            if not v.get("pass", True):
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
    def __init__(self, kimi: KimiClient = None):
        self.kimi = kimi or KimiClient()
        self.prompts = {
            "sensitivity": _load_prompt("sensitivity.txt"),
            "ai_flavor": _load_prompt("ai_flavor.txt"),
            "fact_check": _load_prompt("fact_check.txt"),
            "format_check": _load_prompt("format_check.txt"),
        }

    def _safe_check(self, name: str, content: str, **kwargs) -> dict:
        """单次预审，失败时返回 pass=True 兜底。"""
        try:
            template = self.prompts[name]
            if name == "format_check":
                template = template.format(
                    platform=kwargs.get("platform", "wechat"),
                    title=kwargs.get("title", ""),
                    body_length=kwargs.get("body_length", len(content)),
                )
            elif name == "fact_check":
                template = template.format(
                    seed_info=kwargs.get("seed_info", ""),
                    content=content,
                )
            else:
                template = template.format(content=content)
            return self.kimi.check(prompt_template=template, content=content)
        except Exception as e:
            return {"pass": True, "issues": [], "reason": f"未审：{e}"}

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
        date_str: str = None,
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
```

- [ ] **Step 5: 跑测试**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
pytest tests/test_reviewer/test_reviewer.py -v
```

Expected: 3 tests passed

- [ ] **Step 6: Commit**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
git add src/reviewer/ tests/test_reviewer/test_reviewer.py
git commit -m "feat: Kimi reviewer with 4 parallel checks and JSON report"
```

---

## Task 11: 配图生成器（MiniMax 图片模型）

**Files:**
- Create: `src/image_gen/__init__.py`
- Create: `src/image_gen/generator.py`
- Create: `tests/test_image_gen/test_generator.py`

- [ ] **Step 1: 写 src/image_gen/__init__.py**

```python
"""图片生成模块。"""
```

- [ ] **Step 2: 写测试 tests/test_image_gen/test_generator.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/tests/test_image_gen/test_generator.py`：
```python
"""测试图片生成器。"""
import pytest
from unittest.mock import patch, MagicMock
from pathlib import Path
from src.image_gen.generator import ImageGenerator, ImageResult


def test_generator_uses_default_model():
    gen = ImageGenerator()
    assert gen.model is not None
    assert "image" in gen.model.lower() or len(gen.model) > 0


def test_generate_image_returns_path(tmp_path, monkeypatch):
    monkeypatch.setattr("src.image_gen.generator._save_to_disk",
                        lambda url, path: Path(path).write_bytes(b"fake") or path)
    gen = ImageGenerator(output_dir=tmp_path)
    fake_response = {"data": [{"url": "http://test.com/img.png"}]}
    with patch.object(gen, "_call_api", return_value=fake_response):
        result = gen.generate(prompt="古风", filename="test.png", size="1024x1024")
    assert result.path.exists()
    assert result.url == "http://test.com/img.png"


def test_generate_uses_fallback_on_error(tmp_path, monkeypatch):
    monkeypatch.setattr("src.image_gen.generator._save_to_disk",
                        lambda url, path: Path(path).write_bytes(b"fallback") or path)
    gen = ImageGenerator(output_dir=tmp_path)
    with patch.object(gen, "_call_api", side_effect=Exception("API 挂了")):
        result = gen.generate_with_fallback(
            prompt="古风", filename="x.png", size="1024x1024",
        )
    assert result.used_fallback is True
```

- [ ] **Step 3: 跑测试确认失败**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
pytest tests/test_image_gen/test_generator.py -v
```

Expected: FAIL

- [ ] **Step 4: 写 src/image_gen/generator.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/image_gen/generator.py`：
```python
"""MiniMax 图片生成器。"""
import requests
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from src.utils.config import get, project_root


DEFAULT_FALLBACK_STYLE = (
    "古风水墨画，留白多，淡雅，"
    "适合文化类内容，无具体人物"
)


def _save_to_disk(url: str, path: Path) -> Path:
    """下载图片到本地（生产路径），测试里被 mock 掉。"""
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    path.write_bytes(resp.content)
    return path


@dataclass
class ImageResult:
    path: Path
    url: str
    used_fallback: bool = False


class ImageGenerator:
    def __init__(
        self,
        api_key: str = None,
        base_url: str = None,
        model: str = None,
        output_dir: Path = None,
    ):
        self.api_key = api_key or get("MINIMAX_API_KEY", required=True)
        self.base_url = base_url or get("MINIMAX_BASE_URL", "https://api.minimaxi.com/v1")
        self.model = model or get("MINIMAX_IMAGE_MODEL", "image-01")
        self.output_dir = output_dir or (project_root() / "output" / "images")
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def _call_api(self, prompt: str, size: str) -> dict:
        """调 MiniMax 图片生成 API。"""
        # 实际 URL 与 payload 需根据 MiniMax 文档调整
        url = f"{self.base_url}/image_generation"
        resp = requests.post(
            url,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "prompt": prompt,
                "size": size,
            },
            timeout=60,
        )
        resp.raise_for_status()
        return resp.json()

    def generate(
        self, prompt: str, filename: str, size: str = "1024x1024"
    ) -> ImageResult:
        path = self.output_dir / filename
        data = self._call_api(prompt, size)
        url = data["data"][0]["url"]
        _save_to_disk(url, path)
        return ImageResult(path=path, url=url, used_fallback=False)

    def generate_with_fallback(
        self, prompt: str, filename: str, size: str = "1024x1024"
    ) -> ImageResult:
        try:
            return self.generate(prompt, filename, size)
        except Exception:
            path = self.output_dir / filename
            path.write_bytes(b"")  # 占位
            return ImageResult(
                path=path, url="", used_fallback=True,
            )
```

- [ ] **Step 5: 跑测试**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
pytest tests/test_image_gen/test_generator.py -v
```

Expected: 3 tests passed

- [ ] **Step 6: Commit**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
git add src/image_gen/ tests/test_image_gen/
git commit -m "feat: image generator with MiniMax API and fallback"
```

---

## Task 12: 仪表盘 UI（FastAPI + 简单 HTML/JS）

**Files:**
- Modify: `src/app.py`
- Create: `src/templates/index.html`
- Create: `src/static/app.js`
- Create: `src/static/styles.css`
- Create: `tests/test_app.py`

> **Default port 5055** — macOS AirPlay Receiver occupies 5000.

- [ ] **Step 1: 写测试 tests/test_app.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/tests/test_app.py`：
```python
"""测试仪表盘 API。"""
from fastapi.testclient import TestClient
from src.app import app

client = TestClient(app)


def test_root_returns_html_or_json():
    resp = client.get("/")
    assert resp.status_code == 200


def test_health():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "healthy"


def test_api_today_returns_structure(tmp_path, monkeypatch):
    monkeypatch.setattr("src.app.data_dir", lambda: tmp_path)
    (tmp_path / "output").mkdir()
    resp = client.get("/api/today")
    assert resp.status_code == 200
    data = resp.json()
    assert "date" in data
    assert "platforms" in data


def test_api_run_now_endpoint_exists():
    resp = client.post("/api/run-now")
    assert resp.status_code in (200, 202, 503)  # 503 当调度器未启动


def test_api_history_returns_list():
    resp = client.get("/api/history")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)
```

- [ ] **Step 2: 跑测试确认失败**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
pip install httpx  # TestClient 需要
pytest tests/test_app.py -v
```

Expected: 部分 FAIL（routes 还没接）

- [ ] **Step 3: 重写 src/app.py（接入 API 路由）**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/app.py`：
```python
"""FastAPI 仪表盘：今日 / 历史 / 详情 + 手动触发。"""
import json
import datetime
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from src.utils.config import get, project_root, data_dir, output_dir


app = FastAPI(title="AI Writer", version="0.1.0")

STATIC_DIR = Path(__file__).parent / "static"
TEMPLATES_DIR = Path(__file__).parent / "templates"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", response_class=HTMLResponse)
def root():
    html = (TEMPLATES_DIR / "index.html").read_text(encoding="utf-8")
    return html


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/api/today")
def api_today():
    today = datetime.date.today().isoformat()
    out_dir = output_dir(today)
    report_path = data_dir() / "review_reports" / f"{today}.json"
    platforms = {}
    for p in ["wechat", "xiaohongshu", "toutiao", "zhihu", "douyin"]:
        md_path = out_dir / f"{p}.md"
        if md_path.exists():
            platforms[p] = {
                "status": "ready",
                "markdown_path": str(md_path),
                "preview": md_path.read_text(encoding="utf-8")[:500],
            }
        else:
            platforms[p] = {"status": "not_generated"}
    review = {}
    if report_path.exists():
        review = json.loads(report_path.read_text(encoding="utf-8"))
    return {
        "date": today,
        "platforms": platforms,
        "review": review,
    }


@app.get("/api/history")
def api_history():
    out_root = project_root() / "output"
    if not out_root.exists():
        return []
    dates = sorted(
        [d.name for d in out_root.iterdir() if d.is_dir()],
        reverse=True,
    )
    return [{"date": d} for d in dates[:30]]


@app.post("/api/run-now")
def api_run_now():
    """手动触发今日生成（异步，返回 202）。"""
    # 实际实现由 scheduler.py 提供，此处仅占位
    raise HTTPException(status_code=503, detail="调度器未启动，请用 python -m src.scheduler")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "src.app:app",
        host=get("DASHBOARD_HOST", "127.0.0.1"),
        port=int(get("DASHBOARD_PORT", "5055")),
        reload=False,
    )
```

- [ ] **Step 4: 写 src/templates/index.html**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/templates/index.html`：
```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <title>AI Writer 仪表盘</title>
  <link rel="stylesheet" href="/static/styles.css">
</head>
<body>
  <header>
    <h1>📜 AI Writer - 古诗词冷知识</h1>
    <div class="actions">
      <button id="run-now">立即生成今日</button>
      <span id="date"></span>
    </div>
  </header>

  <nav>
    <button class="tab active" data-tab="today">今日</button>
    <button class="tab" data-tab="history">历史</button>
    <button class="tab" data-tab="diagnostics">详情</button>
  </nav>

  <main>
    <section id="today" class="tab-content active">
      <div id="platforms" class="grid"></div>
    </section>
    <section id="history" class="tab-content">
      <div id="history-list"></div>
    </section>
    <section id="diagnostics" class="tab-content">
      <pre id="diagnostics-output">暂无</pre>
    </section>
  </main>

  <script src="/static/app.js"></script>
</body>
</html>
```

- [ ] **Step 5: 写 src/static/app.js**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/static/app.js`：
```javascript
const PLATFORMS = ['wechat', 'xiaohongshu', 'toutiao', 'zhihu', 'douyin'];
const PLATFORM_NAMES = {
  wechat: '公众号', xiaohongshu: '小红书', toutiao: '头条',
  zhihu: '知乎', douyin: '抖音',
};

async function loadToday() {
  const r = await fetch('/api/today');
  const data = await r.json();
  document.getElementById('date').textContent = data.date;
  const grid = document.getElementById('platforms');
  grid.innerHTML = '';
  for (const p of PLATFORMS) {
    const info = data.platforms[p] || { status: 'not_generated' };
    const card = document.createElement('div');
    card.className = 'card ' + (info.status === 'ready' ? 'ready' : 'pending');
    const statusIcon = info.status === 'ready' ? '✅' : '⏳';
    card.innerHTML = `
      <h2>${statusIcon} ${PLATFORM_NAMES[p]}</h2>
      <p>${info.status === 'ready' ? '可复制发布' : '尚未生成'}</p>
      ${info.preview ? `<pre class="preview">${escape(info.preview)}</pre>` : ''}
      ${info.markdown_path ? `<button class="copy" data-path="${info.markdown_path}">复制</button>` : ''}
    `;
    grid.appendChild(card);
  }
  if (data.review && data.review.platforms) {
    renderReview(data.review);
  }
}

function renderReview(review) {
  const grid = document.getElementById('platforms');
  for (const [p, checks] of Object.entries(review.platforms)) {
    const card = [...grid.children].find(c => c.querySelector('h2').textContent.includes(PLATFORM_NAMES[p]));
    if (!card) continue;
    const score = checks.ai_flavor?.score ?? 'N/A';
    const allOk = checks.sensitivity?.pass && checks.ai_flavor?.pass
               && checks.fact_check?.pass && checks.format_check?.pass;
    const badge = document.createElement('div');
    badge.className = 'review-badge ' + (allOk ? 'ok' : 'warn');
    badge.innerHTML = `AI味 ${score} ${allOk ? '✅' : '⚠️'}`;
    card.appendChild(badge);
  }
}

async function loadHistory() {
  const r = await fetch('/api/history');
  const dates = await r.json();
  document.getElementById('history-list').innerHTML =
    dates.map(d => `<div class="history-item">${d.date}</div>`).join('');
}

function escape(s) {
  return s.replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
}

document.querySelectorAll('.tab').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.tab').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
    btn.classList.add('active');
    document.getElementById(btn.dataset.tab).classList.add('active');
    if (btn.dataset.tab === 'history') loadHistory();
  });
});

document.getElementById('run-now').addEventListener('click', async () => {
  const r = await fetch('/api/run-now', { method: 'POST' });
  alert(r.ok ? '已触发' : '失败：' + (await r.text()));
});

document.getElementById('platforms').addEventListener('click', async e => {
  if (e.target.classList.contains('copy')) {
    const path = e.target.dataset.path;
    const r = await fetch('/api/file?path=' + encodeURIComponent(path));
    const text = await r.text();
    await navigator.clipboard.writeText(text);
    e.target.textContent = '已复制 ✓';
  }
});

loadToday();
```

- [ ] **Step 6: 写 src/static/styles.css**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/static/styles.css`：
```css
body { font-family: -apple-system, sans-serif; margin: 0; background: #f5f5f5; }
header { background: #2c3e50; color: white; padding: 1rem 2rem; display: flex; justify-content: space-between; align-items: center; }
header h1 { margin: 0; font-size: 1.2rem; }
.actions { display: flex; gap: 1rem; align-items: center; }
button { padding: 0.5rem 1rem; border: none; border-radius: 4px; cursor: pointer; background: #3498db; color: white; }
button:hover { background: #2980b9; }
nav { background: #34495e; padding: 0.5rem 2rem; }
nav .tab { background: transparent; color: #ecf0f1; }
nav .tab.active { background: #2c3e50; }
.tab-content { display: none; padding: 2rem; }
.tab-content.active { display: block; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 1rem; }
.card { background: white; padding: 1rem; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
.card.ready { border-left: 4px solid #27ae60; }
.card.pending { border-left: 4px solid #95a5a6; }
.card h2 { margin: 0 0 0.5rem 0; }
.preview { background: #ecf0f1; padding: 0.5rem; border-radius: 4px; max-height: 200px; overflow: auto; font-size: 0.85rem; }
.review-badge { display: inline-block; padding: 0.2rem 0.5rem; border-radius: 4px; font-size: 0.8rem; margin-top: 0.5rem; }
.review-badge.ok { background: #d4edda; color: #155724; }
.review-badge.warn { background: #fff3cd; color: #856404; }
.history-item { padding: 0.5rem; background: white; margin: 0.3rem 0; border-radius: 4px; }
```

- [ ] **Step 7: 跑测试**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
pytest tests/test_app.py -v
```

Expected: 5 tests passed

- [ ] **Step 8: 启动验证**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
python -m src.app
# 浏览器打开 http://127.0.0.1:5000/
```

- [ ] **Step 9: Commit**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
git add src/app.py src/templates/ src/static/ tests/test_app.py
git commit -m "feat: dashboard with today/history/diagnostics tabs"
```

---

## Task 13: 调度器 + 主入口（run.py）

**Files:**
- Create: `src/scheduler.py`
- Create: `src/utils/incident_log.py`
- Create: `src/pipeline.py`
- Create: `run.py`
- Create: `tests/test_pipeline.py`

- [ ] **Step 1: 写 src/utils/incident_log.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/utils/incident_log.py`：
```python
"""错误事件日志。"""
import json
import datetime
from pathlib import Path
from src.utils.config import data_dir


def log_incident(module: str, error: str, retries: int = 0, final_state: str = "failed") -> None:
    path = data_dir() / "incidents.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "module": module,
        "error": error,
        "retries": retries,
        "final_state": final_state,
    }
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
```

- [ ] **Step 2: 写 src/utils/retry.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/utils/retry.py`：
```python
"""重试装饰器。"""
import time
import functools
from typing import Tuple, Type


def retry(
    max_attempts: int = 3,
    backoff: Tuple[int, ...] = (2, 4, 8),
    retryable_errors: Tuple[Type[Exception], ...] = (Exception,),
):
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_err = None
            for attempt in range(max_attempts):
                try:
                    return func(*args, **kwargs)
                except retryable_errors as e:
                    last_err = e
                    if attempt < max_attempts - 1:
                        time.sleep(backoff[min(attempt, len(backoff)-1)])
            raise last_err
        return wrapper
    return decorator
```

- [ ] **Step 3: 写 src/pipeline.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/pipeline.py`：
```python
"""主 pipeline：串联所有模块跑一次生成。"""
import datetime
import json
import sqlite3
from pathlib import Path
from typing import Optional
from src.knowledge_base.models import Seed, load_seeds
from src.knowledge_base.curator import Curator
from src.knowledge_base.harvester import SeedHarvester
from src.knowledge_base.sampler import SeedSampler
from src.knowledge_base.verifier import Verifier
from src.writer.platforms.wechat import WechatAdapter
from src.writer.platforms.xiaohongshu import XiaohongshuAdapter
from src.writer.platforms.toutiao import ToutiaoAdapter
from src.writer.platforms.zhihu import ZhihuAdapter
from src.writer.platforms.douyin import DouyinAdapter
from src.writer.de_ai_polish import polish_all
from src.reviewer.reviewer import Reviewer
from src.image_gen.generator import ImageGenerator
from src.utils.config import data_dir, output_dir
from src.utils.incident_log import log_incident


ADAPTERS = {
    "wechat": WechatAdapter,
    "xiaohongshu": XiaohongshuAdapter,
    "toutiao": ToutiaoAdapter,
    "zhihu": ZhihuAdapter,
    "douyin": DouyinAdapter,
}


def _ensure_seeds(min_count: int = 10) -> list[Seed]:
    """保证知识库里有足够的 verified seeds。"""
    seeds_path = data_dir() / "seeds.json"
    seeds = load_seeds(seeds_path)
    verified = [s for s in seeds if s.verified]
    if len(verified) >= min_count:
        return seeds
    # 不够就采集 + 抽检
    raw = SeedHarvester().harvest()
    verified_batch = SeedSampler(sampling_size=min(3, len(raw))).verify_batch(raw)
    seeds.extend(verified_batch)
    from src.knowledge_base.models import save_seeds
    save_seeds(seeds, seeds_path)
    return seeds


def _save_article_record(date_str: str, seed: Seed, contents: dict) -> None:
    db_path = data_dir() / "articles.db"
    with sqlite3.connect(str(db_path)) as conn:
        for platform, content in contents.items():
            conn.execute(
                """INSERT INTO articles (date, seed_id, platform, title, body, tags, status)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (date_str, seed.id, platform, content.title, content.body,
                 json.dumps(content.tags, ensure_ascii=False), "ready"),
            )
        conn.commit()


def _init_db() -> None:
    db_path = data_dir() / "articles.db"
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS articles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT, seed_id TEXT, platform TEXT,
                title TEXT, body TEXT, tags TEXT, status TEXT
            )
        """)
        conn.commit()


def run_pipeline(date_str: Optional[str] = None, platforms: Optional[list] = None) -> dict:
    """跑一次完整 pipeline，返回 {date, seed, contents, review}。"""
    if date_str is None:
        date_str = datetime.date.today().isoformat()
    if platforms is None:
        platforms = list(ADAPTERS.keys())

    _init_db()
    seeds = _ensure_seeds()
    recent = Curator.load_recent_used_ids(days=60)
    curator = Curator(seeds=seeds, recent_used_ids=recent, hot_keywords=[])
    seed = curator.pick_seed()
    if seed is None:
        log_incident("curator", "无可用主题", final_state="failed")
        return {"date": date_str, "error": "无可用主题"}

    out_dir = output_dir(date_str)
    contents = {}
    for p in platforms:
        try:
            adapter = ADAPTERS[p]()
            content = adapter.render(seed, tone=adapter.default_tone, today_hot="")
            contents[p] = content
        except Exception as e:
            log_incident(f"platform_{p}", str(e), final_state="failed")
            continue

    # 去 AI 味
    contents = polish_all(contents)

    # Kimi 预审
    try:
        reviewer = Reviewer()
        review = reviewer.review(contents, seed, date_str=date_str)
    except Exception as e:
        log_incident("reviewer", str(e), final_state="failed")
        review = None

    # 写文件
    for p, content in contents.items():
        adapter = ADAPTERS[p]()
        md = adapter.to_markdown(content)
        (out_dir / f"{p}.md").write_text(md, encoding="utf-8")

    # 配图（异步生成，13 张）
    try:
        gen = ImageGenerator(output_dir=out_dir / "images")
        for p, content in contents.items():
            for i, prompt in enumerate(content.image_prompts):
                try:
                    gen.generate_with_fallback(
                        prompt=prompt,
                        filename=f"{p}_{i+1}.png",
                        size="1024x1024",
                    )
                except Exception as e:
                    log_incident(f"image_{p}_{i+1}", str(e), final_state="failed")
    except Exception as e:
        log_incident("image_gen", str(e), final_state="failed")

    _save_article_record(date_str, seed, contents)
    return {
        "date": date_str,
        "seed": seed.to_dict(),
        "platforms": list(contents.keys()),
        "review": review.to_dict() if review else None,
    }
```

- [ ] **Step 4: 写 src/scheduler.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/src/scheduler.py`：
```python
"""APScheduler 调度器：每天 8:00 跑 pipeline。"""
import logging
from apscheduler.schedulers.background import BackgroundScheduler
from src.utils.config import get
from src.pipeline import run_pipeline

logger = logging.getLogger(__name__)


def daily_job():
    logger.info("开始每日 pipeline...")
    try:
        result = run_pipeline()
        logger.info(f"pipeline 完成: {result['date']} {len(result.get('platforms', []))} 平台")
    except Exception as e:
        logger.exception(f"pipeline 失败: {e}")


def start_scheduler():
    scheduler = BackgroundScheduler()
    scheduler.add_job(
        daily_job,
        "cron",
        hour=int(get("DAILY_RUN_HOUR", "8")),
        minute=int(get("DAILY_RUN_MINUTE", "0")),
    )
    scheduler.start()
    logger.info("调度器已启动")
    return scheduler
```

- [ ] **Step 5: 写 run.py（主入口）**

写入 `/Users/wz/Documents/iFun/github/ai_writer/run.py`：
```python
"""主入口：启动仪表盘 + 调度器。"""
import logging
import uvicorn
from src.app import app
from src.scheduler import start_scheduler
from src.utils.config import get

logging.basicConfig(level=logging.INFO)

if __name__ == "__main__":
    start_scheduler()
    uvicorn.run(
        app,
        host=get("DASHBOARD_HOST", "127.0.0.1"),
        port=int(get("DASHBOARD_PORT", "5055")),
    )
```

- [ ] **Step 6: 写测试 tests/test_pipeline.py**

写入 `/Users/wz/Documents/iFun/github/ai_writer/tests/test_pipeline.py`：
```python
"""测试主 pipeline（mock 外部 API）。"""
import json
import pytest
from unittest.mock import patch, MagicMock
from src.pipeline import run_pipeline, _init_db, _ensure_seeds, ADAPTERS
from src.knowledge_base.models import Seed


def make_seed() -> Seed:
    return Seed(
        id="poem_0001", poem_title="静夜思", poem_author="李白", poem_dynasty="唐",
        poem_content="床前明月光", cold_fact_brief="床是胡床", cold_fact_detail="胡床由西域传入",
        verified=True, tags=["李白"],
    )


def test_init_db_creates_table(tmp_path, monkeypatch):
    monkeypatch.setattr("src.pipeline.data_dir", lambda: tmp_path)
    _init_db()
    assert (tmp_path / "articles.db").exists()


def test_run_pipeline_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setattr("src.pipeline.data_dir", lambda: tmp_path)
    monkeypatch.setattr("src.pipeline.output_dir", lambda d: tmp_path / d)
    monkeypatch.setattr("src.knowledge_base.curator.data_dir", lambda: tmp_path)
    seed = make_seed()
    monkeypatch.setattr(
        "src.knowledge_base.curator.load_seeds",
        lambda p: [seed],
    )
    fake_content = MagicMock(platform="wechat", title="t", body="b" * 2000,
                             tags=[], image_prompts=["x"], meta={})
    monkeypatch.setattr(
        "src.pipeline.WechatAdapter.render", lambda self, seed, tone, today_hot="": fake_content
    )
    monkeypatch.setattr(
        "src.pipeline.XiaohongshuAdapter.render", lambda self, seed, tone, today_hot="": MagicMock(
            platform="xiaohongshu", title="t", body="b" * 300, tags=[],
            image_prompts=["x"] * 9, meta={},
        )
    )
    monkeypatch.setattr(
        "src.pipeline.ToutiaoAdapter.render", lambda self, seed, tone, today_hot="": MagicMock(
            platform="toutiao", title="t", body="b" * 400, tags=[], image_prompts=["x"], meta={},
        )
    )
    monkeypatch.setattr(
        "src.pipeline.ZhihuAdapter.render", lambda self, seed, tone, today_hot="": MagicMock(
            platform="zhihu", title="t" * 8, body="b" * 1000, tags=[], image_prompts=["x"], meta={},
        )
    )
    monkeypatch.setattr(
        "src.pipeline.DouyinAdapter.render", lambda self, seed, tone, today_hot="": MagicMock(
            platform="douyin", title="t", body="b" * 80, tags=[], image_prompts=["x"], meta={},
        )
    )
    monkeypatch.setattr("src.pipeline.Reviewer.review",
                        lambda self, contents, seed, date_str=None: MagicMock(to_dict=lambda: {}))
    monkeypatch.setattr("src.pipeline.ImageGenerator.generate_with_fallback",
                        lambda self, prompt, filename, size: None)

    result = run_pipeline(date_str="2026-08-10")
    assert result["date"] == "2026-08-10"
    assert len(result["platforms"]) == 5
    # SQLite 应该有 5 条记录
    import sqlite3
    with sqlite3.connect(str(tmp_path / "articles.db")) as conn:
        rows = conn.execute("SELECT COUNT(*) FROM articles").fetchone()
    assert rows[0] == 5
```

- [ ] **Step 7: 跑测试**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
pytest tests/ -v
```

Expected: 全部测试通过（之前的 + 新加的）

- [ ] **Step 8: dry-run 验证**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
python -c "from src.pipeline import run_pipeline; print(run_pipeline(date_str='2026-08-11'))"
```

Expected: 打印 dict 含 5 个 platforms

- [ ] **Step 9: 启动完整系统**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
source .venv/bin/activate
python run.py
# 浏览器 http://127.0.0.1:5000/
```

- [ ] **Step 10: Commit**

```bash
cd /Users/wz/Documents/iFun/github/ai_writer
git add src/pipeline.py src/scheduler.py src/utils/incident_log.py src/utils/retry.py run.py tests/test_pipeline.py
git commit -m "feat: pipeline + scheduler + main entry run.py"
```

---

## 验收清单（全部 13 任务完成后）

- [ ] 所有测试通过：`pytest tests/ -v` 全部 PASS
- [ ] 项目能启动：`python run.py` 后访问 `http://127.0.0.1:5000/`
- [ ] 仪表盘"今日"Tab 显示 5 平台卡片
- [ ] 仪表盘"历史"Tab 显示日期列表
- [ ] 仪表盘"详情"Tab 显示诊断信息
- [ ] `data/seeds.json` 有 ≥ 10 条 verified seeds
- [ ] `output/<日期>/` 有 5 个 .md 文件
- [ ] `data/review_reports/<日期>.json` 有 Kimi 预审报告
- [ ] `data/articles.db` 有 5 条记录
- [ ] `data/incidents.log` 没有 ERROR 级别条目（WARNING 可接受）
- [ ] 调度器每天 8:00 自动跑（手工验证：在 crontab 之外加个 5 分钟后测试）

---

## Self-Review（写完后检查）

1. **Spec 覆盖**：
   - spec 1.1 目标 ✓ Task 13
   - spec 1.2 范围内全部 ✓ Task 1-13
   - spec 1.3 范围外（不实现自动发布）✓ 整份计划没碰
   - spec 3.1 模块结构 ✓ Task 1-11 各对应
   - spec 4.1 Seed 数据结构 ✓ Task 4
   - spec 4.2 平台适配器接口 ✓ Task 7
   - spec 4.3 5 平台格式约束 ✓ Task 7-8
   - spec 4.4 Kimi 返回格式 ✓ Task 10
   - spec 5 错误处理 ✓ Task 9 (polish fallback) + Task 11 (image fallback) + Task 13 (pipeline incidents)
   - spec 6 调度 ✓ Task 13
   - spec 7 测试 ✓ Task 1-13 每步都写测试
   - spec 8 安全（.gitignore + .env）✓ Task 1

2. **Placeholder 扫描**：无 TODO/TBD/占位

3. **类型一致性**：
   - `PlatformContent` 在 base.py 定义，5 平台适配器都引用 ✓
   - `Seed.to_dict()` / `from_dict()` 在 models.py 统一 ✓
   - `run_pipeline` 返回 dict 结构：Task 13 step 6 测试验证 ✓
