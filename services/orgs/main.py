"""Organization Service — FastAPI application.

Endpoints:
    GET  /health               — Health check
    GET  /orgs                 — List organizations
    POST /orgs                 — Create organization
    GET  /orgs/{org_id}        — Get organization by ID
    POST /orgs/{org_id}/members — Add member to organization
    GET  /orgs/{org_id}/members — List members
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

from .routes import router as orgs_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    database.db_pool.init_schema()
    yield


app = FastAPI(
    title="Atlas Organization Service",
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

app.include_router(orgs_router)


@app.get("/health")
async def health():
    return {"status": "healthy", "service": "orgs", "version": "0.1.0"}
