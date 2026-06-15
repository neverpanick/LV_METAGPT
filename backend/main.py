"""
AgentForge Backend — FastAPI entry point.
Run from the backend/ directory:
    uvicorn main:app --reload --port 8000
"""
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from api.routes import router
from api.agents import router as agents_router
from api.screens import router as screens_router
from api.settings import router as settings_router
from api.preview import router as preview_router
from api.build import router as build_router
from api.websocket import manager
from pipeline.preview_manager import preview_manager
from config import settings
from db.database import create_tables, SessionLocal
from db.seed import seed_agents

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(name)s  %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.makedirs(settings.upload_dir, exist_ok=True)
    create_tables()
    db = SessionLocal()
    try:
        seed_agents(db)
    finally:
        db.close()
    logging.getLogger(__name__).info("AgentForge backend started.")
    yield
    # Shutdown — kill all preview processes
    try:
        await preview_manager.shutdown_all()
    except Exception:
        logging.getLogger(__name__).exception("Failed to clean up preview processes")


app = FastAPI(
    title="AgentForge API",
    description="Multi-agent app builder powered by MetaGPT + Claude",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url, "http://localhost:3000", "http://127.0.0.1:3000"],
    # Allow any localhost port — the Next.js dev server hops to 3001/3002/3003…
    # when earlier ports are taken, so a fixed list silently breaks CORS.
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── REST routes ──────────────────────────────────────────────────────────────

app.include_router(router, prefix="")
app.include_router(agents_router)
app.include_router(screens_router)
app.include_router(settings_router)
app.include_router(preview_router)
app.include_router(build_router)
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")


# ── WebSocket ────────────────────────────────────────────────────────────────

@app.websocket("/ws/{project_id}")
async def websocket_endpoint(websocket: WebSocket, project_id: int) -> None:
    await manager.connect(project_id, websocket)
    try:
        while True:
            # Keep connection alive; client pings keep it open
            await websocket.receive_text()
    except (WebSocketDisconnect, RuntimeError):
        # RuntimeError("WebSocket is not connected") fires when the client
        # drops between the disconnect message and the next receive — same
        # outcome as a normal disconnect, so treat it the same.
        pass
    finally:
        manager.disconnect(project_id, websocket)


# ── Health check ─────────────────────────────────────────────────────────────

@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "agentforge-backend"}
