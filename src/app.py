"""FastAPI 仪表盘：今日 / 历史 / 详情 + 手动触发。"""
import datetime
import json
import re
from pathlib import Path
from typing import Optional
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from src.utils.config import get, project_root, data_dir
from src.utils.preview_helpers import (
    _list_recent_dates, _build_platform_card, DATE_RE as PREVIEW_DATE_RE,
)


app = FastAPI(title="AI Writer", version="0.1.0")

STATIC_DIR = Path(__file__).parent / "static"
TEMPLATES_DIR = Path(__file__).parent / "templates"

OUTPUT_ROOT = project_root() / "output"  # 不创建，只读
DATE_RE = PREVIEW_DATE_RE  # strict regex from preview_helpers

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class _OutputStaticApp:
    """ASGI wrapper that resolves OUTPUT_ROOT at request time.

    StaticFiles captures `directory` at construction, but tests monkeypatch
    OUTPUT_ROOT after import. This wrapper re-reads src.app.OUTPUT_ROOT on
    each call so monkeypatched test values are honored.

    Returns 404 if the resolved OUTPUT_ROOT does not exist (e.g. fresh install
    with no generated output yet).
    """

    async def __call__(self, scope, receive, send):
        from src.app import OUTPUT_ROOT as current_root
        if not current_root.exists():
            response = HTMLResponse("output directory not found", status_code=404)
            await response(scope, receive, send)
            return
        inner = StaticFiles(directory=current_root, check_dir=False)
        await inner(scope, receive, send)


app.mount("/output", _OutputStaticApp(), name="output")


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
    out_dir = OUTPUT_ROOT / today  # 不创建！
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
        try:
            review = json.loads(report_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            review = {}
    return {
        "date": today,
        "platforms": platforms,
        "review": review,
    }


@app.get("/api/history")
def api_history():
    if not OUTPUT_ROOT.exists():
        return []
    dates = sorted(
        [d.name for d in OUTPUT_ROOT.iterdir() if d.is_dir() and DATE_RE.match(d.name)],
        reverse=True,
    )
    return [{"date": d} for d in dates[:30]]


@app.post("/api/run-now")
def api_run_now(background_tasks: BackgroundTasks):
    """手动触发今日生成。pipeline 是同步的且要跑几分钟，丢到后台任务里跑。"""
    from src.pipeline import run_pipeline

    today = datetime.date.today().isoformat()
    background_tasks.add_task(run_pipeline, today)
    return {"status": "triggered", "date": today}


@app.get("/api/file")
def api_file(path: str = Query(...)):
    """返回指定路径的 markdown 内容（供前端"复制"按钮）。

    防御：路径必须 resolve 到 OUTPUT_ROOT 下且后缀为 .md。
    """
    p = Path(path)
    if p.suffix != ".md":
        raise HTTPException(status_code=403, detail="only .md files allowed")
    # 防 symlink 跳转
    if p.is_symlink():
        raise HTTPException(status_code=403, detail="symlinks not allowed")
    try:
        resolved = p.resolve(strict=True)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="file not found")
    if not resolved.is_relative_to(OUTPUT_ROOT.resolve()):
        raise HTTPException(status_code=403, detail="path outside output dir")
    return PlainTextResponse(resolved.read_text(encoding="utf-8"))


@app.get("/preview", response_class=HTMLResponse)
def preview_index():
    """Date picker: recent 14 days with content."""
    today = datetime.date.today().isoformat()
    dates = _list_recent_dates(days=14)
    html = (TEMPLATES_DIR / "preview_index.html").read_text(encoding="utf-8")
    html = html.replace("__TODAY__", today)
    html = html.replace("__DATES__", json.dumps(dates))
    return html


@app.get("/preview/{date_str}", response_class=HTMLResponse)
def preview_date(date_str: str):
    """5-platform comparison for date_str."""
    if not DATE_RE.match(date_str):
        raise HTTPException(400, "日期格式必须 YYYY-MM-DD")
    out_dir = OUTPUT_ROOT / date_str
    if not out_dir.exists():
        recent = _list_recent_dates(days=7)
        html = (TEMPLATES_DIR / "preview_missing.html").read_text(encoding="utf-8")
        html = html.replace("__DATE_STR__", date_str)
        html = html.replace("__RECENT__", json.dumps(recent))
        return html

    platforms = {}
    for p in ["wechat", "xiaohongshu", "toutiao", "zhihu", "douyin"]:
        md_path = out_dir / f"{p}.md"
        if md_path.exists():
            platforms[p] = _build_platform_card(out_dir, p, date_str)
        else:
            platforms[p] = {"status": "not_generated", "title": "—", "body": "", "images": []}

    html = (TEMPLATES_DIR / "preview.html").read_text(encoding="utf-8")
    html = html.replace("__DATE_STR__", date_str)
    html = html.replace("__PLATFORMS__", json.dumps(platforms, ensure_ascii=False))
    return html


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "src.app:app",
        host=get("DASHBOARD_HOST", "127.0.0.1"),
        port=int(get("DASHBOARD_PORT", "5055")),  # 5000 被 macOS AirPlay 占用
        reload=False,
    )
