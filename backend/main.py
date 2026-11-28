"""VIZU FastAPI application."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.ai.provider import provider_status
from backend.api import projects, generate, modify, model as model_api

app = FastAPI(title="VIZU — AI-Powered Traditional House Visualizer")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(projects.router, prefix="/api")
app.include_router(generate.router, prefix="/api")
app.include_router(modify.router, prefix="/api")
app.include_router(model_api.router, prefix="/api")

REPO_ROOT = Path(__file__).resolve().parents[1]
HOUSES_DIR = REPO_ROOT / "houses"

# Serve the app and its assets from the API process, so a single port (e.g. 3005)
# runs the whole project. Only public directories are mounted; backend/.env is
# never exposed. API routers are registered first and keep precedence.
app.mount("/frontend", StaticFiles(directory=str(REPO_ROOT / "frontend"), html=True), name="frontend")
app.mount("/engine", StaticFiles(directory=str(REPO_ROOT / "engine")), name="engine")
app.mount("/assets", StaticFiles(directory=str(REPO_ROOT / "assets")), name="assets")
app.mount("/houses", StaticFiles(directory=str(HOUSES_DIR)), name="houses")


@app.get("/", include_in_schema=False)
def landing():
    return FileResponse(REPO_ROOT / "index.html")


@app.get("/viewer.html", include_in_schema=False)
def original_viewer():
    return FileResponse(REPO_ROOT / "viewer.html")


@app.get("/health")
def health():
    # Provider names only — API keys are never exposed through the API.
    return {"status": "ok", "ai": provider_status()}
