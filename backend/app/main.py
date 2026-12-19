from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.app.config import settings
from backend.app.database.session import init_db
from backend.app.api.routes import router
from backend.app.utils.logger import logger

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle manager: runs startup tasks (DB initialization, folders) and teardown."""
    logger.info("Initializing Job Discovery Agent backend...")
    settings.ensure_directories()
    init_db()
    logger.info(f"Database initialized at {settings.DATABASE_URL}")
    yield
    logger.info("Shutting down Job Discovery Agent backend.")

app = FastAPI(
    title="Job Discovery Agent API",
    description="Automated job discovery and tracking system for non-technical positions.",
    version="1.0.0",
    lifespan=lifespan
)

# CORS configuration - restricted to loopback and local clients
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        "http://127.0.0.1:3000",
        "http://localhost:3000",
        "http://127.0.0.1:18789", # OpenClaw Gateway
        "http://localhost:18789"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API Router
app.include_router(router)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "backend.app.main:app",
        host=settings.BACKEND_HOST,
        port=settings.BACKEND_PORT,
        reload=True
    )
