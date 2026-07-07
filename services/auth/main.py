"""Auth Service — FastAPI application.

Endpoints:
    POST /health          — Health check
    POST /auth/register   — Register a new user
    POST /auth/login      — Login and receive tokens
    POST /auth/refresh    — Refresh access token
    POST /auth/logout     — Invalidate session
"""

import sys
from contextlib import asynccontextmanager
from pathlib import Path

# Add parent to path so we can import the shared package
_services_dir = Path(__file__).resolve().parent.parent
if str(_services_dir) not in sys.path:
    sys.path.insert(0, str(_services_dir))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from packages.shared.config import config
from packages.shared import database

from .routes import router as auth_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup/shutdown lifecycle."""
    database.db_pool.init_schema()
    yield


app = FastAPI(
    title="Atlas Auth Service",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)


@app.get("/health")
async def health():
    return {"status": "healthy", "service": "auth", "version": "0.1.0"}
