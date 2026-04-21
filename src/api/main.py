import logging
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.routers.frontend_compat import router as frontend_compat_router
from src.api.routers.system import router as system_router
from src.api.routers.trends import router as trends_router
from src.api.routers.vk import router as vk_router
from src.api.routers.vk_knowledge import router as vk_knowledge_router
from src.api.routers.vkid import router as vkid_router
logger = logging.getLogger(__name__)


def _parse_cors_origins() -> list[str]:
    raw = os.getenv("API_CORS_ORIGINS", "").strip()
    if raw:
        origins = [item.strip() for item in raw.split(",") if item.strip()]
        if origins:
            return origins
    return [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ]


def create_app() -> FastAPI:
    app = FastAPI(title="DIO AI Marketing API")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_parse_cors_origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(system_router)

    app.include_router(vk_router)
    app.include_router(vk_knowledge_router)
    app.include_router(vkid_router)
    app.include_router(frontend_compat_router)

    app.include_router(trends_router)

    return app


app = create_app()


def run() -> None:
    import uvicorn

    uvicorn.run(
        app,
        host=os.getenv("API_HOST", "127.0.0.1"),
        port=int(os.getenv("API_PORT", "8000")),
        reload=os.getenv("API_RELOAD", "false").lower() == "true",
    )


if __name__ == "__main__":
    run()
