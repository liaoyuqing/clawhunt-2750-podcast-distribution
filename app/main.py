"""FastAPI application entry point."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from .db import init_db
from .routers import podcast


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Podcast Distribution API", version="1.0.0", lifespan=lifespan)
app.include_router(podcast.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
