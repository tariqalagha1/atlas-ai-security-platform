"""User Service — FastAPI application.

Endpoints:
    GET  /health         — Health check
    GET  /users          — List all users
    POST /users          — Create a user (admin only)
    GET  /users/{id}     — Get user by ID
    PUT  /users/{id}     — Update user (admin or self)
"""

import sys
from contextlib import asynccontextmanager
from pathlib import Path

_services_dir = Path(__file__).resolve().parent.parent
if str(_services_dir) not in sys.path:
    sys.path.insert(0, str(_services_dir))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from packages.shared import database

from .routes import router as users_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    database.db_pool.init_schema()
    yield


app = FastAPI(
    title="Atlas User Service",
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

app.include_router(users_router)


@app.get("/health")
async def health():
    return {"status": "healthy", "service": "users", "version": "0.1.0"}
