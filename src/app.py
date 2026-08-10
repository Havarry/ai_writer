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


app = FastAPI(title="AI Writer", version="0.1.0")

STATIC_DIR = Path(__file__).parent / "static"
TEMPLATES_DIR = Path(__file__).parent / "templates"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

OUTPUT_ROOT = project_root() / "output"  # 不创建，只读
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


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


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "src.app:app",
        host=get("DASHBOARD_HOST", "127.0.0.1"),
        port=int(get("DASHBOARD_PORT", "5055")),  # 5000 被 macOS AirPlay 占用
        reload=False,
    )
