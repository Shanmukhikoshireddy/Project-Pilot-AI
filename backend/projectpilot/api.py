"""HTTP boundary. The default application always uses MongoDB Vector Search."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from threading import Lock

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .config import PLANNING, Settings, ServiceUnavailable
from .embedding import LocalEncoder
from .ranking import recommend
from .schemas import RecommendationResponse, Story, Workspace

logger = logging.getLogger("projectpilot")


def create_app(repository=None, encoder=None) -> FastAPI:
    repo = repository
    lock = Lock()
    model = encoder if encoder is not None else LocalEncoder()

    @asynccontextmanager
    async def lifespan(_):
        yield
        if repository is None and repo is not None:
            repo.close()

    api = FastAPI(title="ProjectPilot AI", version="1.0.0", lifespan=lifespan)

    @api.exception_handler(RequestValidationError)
    async def validation_error(_, exc):
        # Omit echoed request bodies (a story can contain private project details).
        errors = [
            {"field": ".".join(str(k) for k in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()
        ]
        return JSONResponse(
            status_code=422, content={"detail": "Check the story fields.", "errors": errors}
        )

    @api.get("/api/workspace", response_model=Workspace)
    def workspace():
        return PLANNING

    @api.post("/api/recommendations", response_model=RecommendationResponse)
    def recommendations(story: Story):
        nonlocal repo
        try:
            with lock:
                if repo is None:
                    from .mongo import MongoRepository

                    repo = MongoRepository(Settings.read())
            return recommend(story, repo, model)
        except ServiceUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from None
        except Exception as exc:
            # Log only the class: driver messages can contain connection details.
            logger.error("Recommendation request failed (%s)", type(exc).__name__)
            if type(exc).__module__.startswith(("pymongo", "dns", "onnxruntime")) or isinstance(
                exc, ImportError
            ):
                raise HTTPException(
                    status_code=503,
                    detail=(
                        "Recommendation service unavailable. Check the backend dependencies, "
                        "MongoDB connection, vector index and model setup, then retry."
                    ),
                ) from None
            raise HTTPException(status_code=500, detail="Unable to complete this assessment.") from None

    return api


app = create_app()
