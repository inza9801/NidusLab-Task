"""FastAPI application for the local PDF question-answering service."""

from contextlib import asynccontextmanager
from threading import Lock
from typing import Any, Callable

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import ValidationError

from ai_engine.answer_generation import AnswerGenerationError
from backend.schemas import AskRequest, AskResponse, HealthResponse
from backend.service import (
    IndexUnavailableError,
    OllamaUnavailableError,
    QuestionAnswerService,
    RetrievalUnavailableError,
    load_question_answer_service,
)


def create_app(
    service_loader: Callable[[], QuestionAnswerService] = load_question_answer_service,
) -> FastAPI:
    service_lock = Lock()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.service_loader = service_loader
        app.state.service = None
        app.state.service_error = None
        yield
        service = app.state.service
        if service is not None:
            service.close()

    app = FastAPI(
        title="NidusLab PDF Chatbot",
        version="0.1.0",
        lifespan=lifespan,
    )

    def get_service(request: Request) -> QuestionAnswerService:
        if request.app.state.service is not None:
            return request.app.state.service
        if request.app.state.service_error is not None:
            raise HTTPException(
                status_code=503,
                detail=request.app.state.service_error,
            )
        with service_lock:
            if request.app.state.service is not None:
                return request.app.state.service
            if request.app.state.service_error is not None:
                raise HTTPException(
                    status_code=503,
                    detail=request.app.state.service_error,
                )
            try:
                service = request.app.state.service_loader()
            except IndexUnavailableError as error:
                detail = f"Search index unavailable: {error}"
                request.app.state.service_error = detail
                raise HTTPException(status_code=503, detail=detail) from error
            request.app.state.service = service
            return service

    @app.get("/health", response_model=HealthResponse)
    def health(
        service: Any = Depends(get_service),
    ) -> HealthResponse:
        del service
        return HealthResponse(status="ready")

    @app.post("/ask", response_model=AskResponse)
    def ask(
        request: AskRequest,
        service: Any = Depends(get_service),
    ) -> AskResponse:
        try:
            result = service.ask(request.question)
        except RetrievalUnavailableError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        except OllamaUnavailableError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        except AnswerGenerationError as error:
            raise HTTPException(
                status_code=502,
                detail=f"Answer generation returned invalid output: {error}",
            ) from error
        try:
            return AskResponse.model_validate(result)
        except ValidationError as error:
            raise HTTPException(
                status_code=502,
                detail="Answer pipeline returned invalid answer or source metadata.",
            ) from error

    return app


app = create_app()
