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
        port=int(get("DASHBOARD_PORT", "5000")),
        reload=False,
    )