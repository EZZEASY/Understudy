"""FastAPI application entry point."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.routers import execution, marketplace, passive, sessions, workflows

app = FastAPI(
    title="Understudy",
    description="Browser automation platform — record once, replay forever",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Extension needs broad access
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(sessions.router)
app.include_router(workflows.router)
app.include_router(execution.router)
app.include_router(passive.router)
app.include_router(marketplace.router)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "understudy"}
