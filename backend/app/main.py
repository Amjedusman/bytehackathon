import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.auth import router as auth_router
from app.api.routes.interview import router as interview_router
from app.api.routes.onboarding import router as onboarding_router
from app.api.routes.proposal import router as proposal_router
from app.core.config import settings
from app.db.session import close_db, ensure_indexes, get_database
from app.services.vision_service import get_vision_status, warm_vision_model

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db = get_database()
    await ensure_indexes(db)
    logger.info("vision status at startup: %s", get_vision_status())
    threading.Thread(target=warm_vision_model, name="vision-warmup", daemon=True).start()
    yield
    await close_db()


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/api")
app.include_router(onboarding_router, prefix="/api")
app.include_router(interview_router, prefix="/api")
app.include_router(proposal_router, prefix="/api")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/vision")
async def vision_health() -> dict:
    return {"status": "ok", "vision": get_vision_status()}
