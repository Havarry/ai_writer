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