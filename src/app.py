"""FastAPI 仪表盘：今日 / 历史 / 详情 + 手动触发。"""
import datetime
import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from src.utils.config import get, project_root, data_dir, output_dir

app = FastAPI(title="AI Writer", version="0.1.0")

STATIC_DIR = Path(__file__).parent / "static"
TEMPLATES_DIR = Path(__file__).parent / "templates"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

PLATFORMS = ["wechat", "xiaohongshu", "toutiao", "zhihu", "douyin"]


@app.get("/", response_class=HTMLResponse)
def root():
    return (TEMPLATES_DIR / "index.html").read_text(encoding="utf-8")


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/api/today")
def api_today():
    today = datetime.date.today().isoformat()
    out_dir = output_dir(today)
    report_path = data_dir() / "review_reports" / f"{today}.json"
    platforms = {}
    for p in PLATFORMS:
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
        try:
            review = json.loads(report_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            review = {}
    return {"date": today, "platforms": platforms, "review": review}


def _is_date(name: str) -> bool:
    try:
        datetime.date.fromisoformat(name)
        return True
    except ValueError:
        return False


@app.get("/api/history")
def api_history():
    out_root = project_root() / "output"
    if not out_root.exists():
        return []
    dates = sorted(
        (d.name for d in out_root.iterdir() if d.is_dir() and _is_date(d.name)),
        reverse=True,
    )
    return [{"date": d} for d in dates[:30]]


@app.post("/api/run-now")
def api_run_now():
    """手动触发今日生成（Task 13 接入调度器后可用）。"""
    raise HTTPException(
        status_code=503,
        detail="调度器未启动，请用 python -m src.scheduler",
    )


@app.get("/api/file", response_class=PlainTextResponse)
def api_file(path: str):
    """返回指定 markdown 文件内容（供前端复制按钮）。仅限 output/ 目录内。"""
    out_root = (project_root() / "output").resolve()
    p = Path(path).resolve()
    if not p.is_relative_to(out_root) or p.suffix != ".md":
        raise HTTPException(status_code=403, detail="forbidden path")
    if not p.is_file():
        raise HTTPException(status_code=404, detail="file not found")
    return p.read_text(encoding="utf-8")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "src.app:app",
        host=get("DASHBOARD_HOST", "127.0.0.1"),
        port=int(get("DASHBOARD_PORT", "5000")),
        reload=False,
    )
