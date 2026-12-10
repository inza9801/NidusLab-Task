"""FastAPI application for the local PDF question-answering service."""

from contextlib import asynccontextmanager
from threading import Lock
from typing import Any, Callable

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse
from pydantic import ValidationError

from ai_engine.answer_generation import AnswerGenerationError
from backend.conversations import (
    ConversationNotFoundError,
    ConversationStore,
    ConversationStoreUnavailableError,
    load_conversation_store,
)
from backend.document_service import (
    AmbiguousSourceError,
    DocumentViewerService,
    DocumentViewerUnavailableError,
    SourceNotFoundError,
    SourcePreviewUnavailableError,
    load_document_viewer_service,
)
from backend.schemas import (
    AskRequest,
    AskResponse,
    ConversationDetail,
    ConversationExchangeResponse,
    ConversationListResponse,
    ConversationSummary,
    HealthResponse,
    SourceDetailsResponse,
)
from backend.service import (
    IndexUnavailableError,
    OllamaUnavailableError,
    QuestionAnswerService,
    RetrievalUnavailableError,
    load_question_answer_service,
)


def create_app(
    service_loader: Callable[[], QuestionAnswerService] = load_question_answer_service,
    conversation_store_loader: Callable[[], ConversationStore] = load_conversation_store,
    document_viewer_service_loader: Callable[
        [], DocumentViewerService
    ] = load_document_viewer_service,
) -> FastAPI:
    service_lock = Lock()
    conversation_store_lock = Lock()
    document_viewer_service_lock = Lock()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.service_loader = service_loader
        app.state.service = None
        app.state.service_error = None
        app.state.conversation_store_loader = conversation_store_loader
        app.state.conversation_store = None
        app.state.document_viewer_service_loader = document_viewer_service_loader
        app.state.document_viewer_service = None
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

    def get_conversation_store(request: Request) -> ConversationStore:
        if request.app.state.conversation_store is not None:
            return request.app.state.conversation_store
        with conversation_store_lock:
            if request.app.state.conversation_store is None:
                try:
                    request.app.state.conversation_store = (
                        request.app.state.conversation_store_loader()
                    )
                except ConversationStoreUnavailableError as error:
                    raise HTTPException(
                        status_code=503,
                        detail=f"Conversation history unavailable: {error}",
                    ) from error
            return request.app.state.conversation_store

    def get_document_viewer_service(request: Request) -> DocumentViewerService:
        if request.app.state.document_viewer_service is not None:
            return request.app.state.document_viewer_service
        with document_viewer_service_lock:
            if request.app.state.document_viewer_service is None:
                try:
                    request.app.state.document_viewer_service = (
                        request.app.state.document_viewer_service_loader()
                    )
                except DocumentViewerUnavailableError as error:
                    raise HTTPException(
                        status_code=503,
                        detail=f"Document viewer unavailable: {error}",
                    ) from error
            return request.app.state.document_viewer_service

    def run_question(service: Any, question: str) -> AskResponse:
        try:
            result = service.ask(question)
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
        return run_question(service, request.question)

    @app.post(
        "/conversations",
        response_model=ConversationSummary,
        status_code=status.HTTP_201_CREATED,
    )
    def create_conversation(
        conversation_store: ConversationStore = Depends(get_conversation_store),
    ) -> ConversationSummary:
        try:
            return ConversationSummary.model_validate(
                conversation_store.create_conversation()
            )
        except ConversationStoreUnavailableError as error:
            raise HTTPException(
                status_code=503,
                detail=f"Conversation history unavailable: {error}",
            ) from error

    @app.get("/conversations", response_model=ConversationListResponse)
    def list_conversations(
        conversation_store: ConversationStore = Depends(get_conversation_store),
    ) -> ConversationListResponse:
        try:
            return ConversationListResponse(
                conversations=conversation_store.list_conversations()
            )
        except ConversationStoreUnavailableError as error:
            raise HTTPException(
                status_code=503,
                detail=f"Conversation history unavailable: {error}",
            ) from error

    @app.get(
        "/conversations/{conversation_id}",
        response_model=ConversationDetail,
    )
    def get_conversation(
        conversation_id: str,
        conversation_store: ConversationStore = Depends(get_conversation_store),
    ) -> ConversationDetail:
        try:
            return ConversationDetail.model_validate(
                conversation_store.get_conversation(conversation_id)
            )
        except ConversationNotFoundError as error:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found.",
            ) from error
        except ConversationStoreUnavailableError as error:
            raise HTTPException(
                status_code=503,
                detail=f"Conversation history unavailable: {error}",
            ) from error

    @app.delete(
        "/conversations/{conversation_id}",
        status_code=status.HTTP_204_NO_CONTENT,
    )
    def delete_conversation(
        conversation_id: str,
        conversation_store: ConversationStore = Depends(get_conversation_store),
    ) -> Response:
        try:
            deleted = conversation_store.delete_conversation(conversation_id)
        except ConversationStoreUnavailableError as error:
            raise HTTPException(
                status_code=503,
                detail=f"Conversation history unavailable: {error}",
            ) from error
        if not deleted:
            raise HTTPException(status_code=404, detail="Conversation not found.")
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.post(
        "/conversations/{conversation_id}/ask",
        response_model=ConversationExchangeResponse,
    )
    def ask_in_conversation(
        conversation_id: str,
        request: AskRequest,
        http_request: Request,
        conversation_store: ConversationStore = Depends(get_conversation_store),
    ) -> ConversationExchangeResponse:
        try:
            conversation_store.get_conversation(conversation_id)
        except ConversationNotFoundError as error:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found.",
            ) from error
        except ConversationStoreUnavailableError as error:
            raise HTTPException(
                status_code=503,
                detail=f"Conversation history unavailable: {error}",
            ) from error

        answer = run_question(get_service(http_request), request.question)
        try:
            exchange = conversation_store.save_exchange(
                conversation_id,
                request.question,
                answer,
            )
            return ConversationExchangeResponse.model_validate(exchange)
        except ConversationNotFoundError as error:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found.",
            ) from error
        except ConversationStoreUnavailableError as error:
            raise HTTPException(
                status_code=503,
                detail=f"Conversation history unavailable: {error}",
            ) from error

    @app.get("/document", response_class=FileResponse)
    def get_document(
        viewer: DocumentViewerService = Depends(get_document_viewer_service),
    ) -> FileResponse:
        if not viewer.pdf_path.is_file():
            raise HTTPException(
                status_code=503,
                detail="The configured source PDF is no longer available.",
            )
        return FileResponse(
            viewer.pdf_path,
            media_type="application/pdf",
            headers={"Content-Disposition": "inline"},
        )

    @app.get("/source-details", response_model=SourceDetailsResponse)
    def get_source_details(
        page: int = Query(ge=1),
        source_type: str = Query(
            alias="type",
            pattern="^(text|table|figure|formula)$",
        ),
        label: str = Query(min_length=1),
        viewer: DocumentViewerService = Depends(get_document_viewer_service),
    ) -> SourceDetailsResponse:
        try:
            return SourceDetailsResponse.model_validate(
                viewer.source_details(page, source_type, label)
            )
        except SourceNotFoundError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except AmbiguousSourceError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        except DocumentViewerUnavailableError as error:
            raise HTTPException(
                status_code=503,
                detail=f"Document viewer unavailable: {error}",
            ) from error

    @app.get("/source-preview", response_class=FileResponse)
    def get_source_preview(
        page: int = Query(ge=1),
        source_type: str = Query(
            alias="type",
            pattern="^(table|figure)$",
        ),
        label: str = Query(min_length=1),
        viewer: DocumentViewerService = Depends(get_document_viewer_service),
    ) -> FileResponse:
        try:
            preview_path = viewer.source_preview(page, source_type, label)
        except SourceNotFoundError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except AmbiguousSourceError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        except SourcePreviewUnavailableError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except DocumentViewerUnavailableError as error:
            raise HTTPException(
                status_code=503,
                detail=f"Document viewer unavailable: {error}",
            ) from error
        return FileResponse(
            preview_path,
            media_type="image/png",
            headers={"Content-Disposition": "inline"},
        )

    return app


app = create_app()
