from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import time

from app.core.config import settings
from app.core.logging import setup_logging, logger
from app.db.database import init_db
from app.flows.flow_loader import init_flow_loader
from app.api.v1 import api_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown lifecycle."""
    setup_logging()
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION}")

    # Initialize database
    await init_db()
    logger.info(
        f"Database init complete"
        f"(ENVIRONMENT={settings.ENVIRONMENT}, "
        f"create_all={'active' if settings.ENVIRONMENT == 'development' else 'skipped - use alembic'})"
    )
                        

    # Load conversation flow
    init_flow_loader(settings.FLOW_CONFIG_PATH, settings.TRUST_SIGNALS_PATH)
    logger.info("Conversation flow loaded")

    yield

    logger.info("Shutting down...")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="""
## Orus Studio Chatbot Backend

A deterministic conversation orchestration system for structured lead generation and visitor qualification.

### Key Features
- **Node-based conversation engine** with JSON-driven flows
- **Session & state management** with returning visitor support
- **Universal lead capture** with validation
- **FAQ system** with 9 predefined topics
- **Trust signal injection** at configurable exchange thresholds
- **Inactivity recovery** with contextual prompts
- **Service-aware re-engagement** based on page tracking
- **Full analytics** — node visits, option clicks, CTAs, drop-offs, conversions

### Flow
1. `POST /api/v1/chat/session/start` — start session, get visitor ID
2. `POST /api/v1/chat/option/select` — navigate the conversation tree
3. `POST /api/v1/chat/cta/click` — handle CTA clicks
4. `POST /api/v1/chat/lead/submit` — capture lead data
5. `POST /api/v1/chat/inactivity/ping` — get recovery prompts
6. `POST /api/v1/chat/page/view` — track page views
    """,
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


# Request timing middleware
@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    start = time.time()
    response = await call_next(request)
    elapsed = round((time.time() - start) * 1000, 2)
    response.headers["X-Process-Time-Ms"] = str(elapsed)
    return response


# Global error handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected error occurred. Please try again."}
    )


# Include API routes
app.include_router(api_router)


@app.get("/", include_in_schema=False)
async def root():
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs"
    }
