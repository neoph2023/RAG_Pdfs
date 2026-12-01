import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.api.analyses import router as analyses_router
from app.api.chat import router as chat_router
from app.api.folders import router as folders_router
from app.api.health import router as health_router
from app.core.config import Settings
from app.core.errors import AppError
from app.schemas.errors import ErrorDetail, ErrorResponse
from app.services.analyses import AnalysisManager
from app.services.chat import ChatService
from app.services.indexing import IndexService
from app.storage.analyses import AnalysisRepository
from app.storage.chat import ChatRepository


def create_app(
    settings: Settings | None = None,
    *,
    embedding_factory: Callable | None = None,
    tokenizer: Callable | None = None,
    llm_factory: Callable | None = None,
) -> FastAPI:
    configured = settings if settings is not None else Settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        configured.prepare_directories()
        repository = AnalysisRepository(configured.data_dir / "app.sqlite3")
        await asyncio.to_thread(repository.initialize)
        indexer = IndexService(configured, repository, embedding_factory, tokenizer)
        await asyncio.to_thread(indexer.recover)
        manager = AnalysisManager(configured, repository, indexer)
        application.state.repository = repository
        application.state.analysis_manager = manager
        application.state.indexer = indexer
        chat_repository = ChatRepository(repository)
        application.state.chat_repository = chat_repository
        application.state.chat = ChatService(configured, chat_repository, indexer, llm_factory)
        manager.start()
        try:
            yield
        finally:
            await manager.close()

    application = FastAPI(
        title="RAG sobre PDFs",
        version="0.1.0",
        description="Revisión local de PDFs, extracción por página y gestión del análisis activo.",
        lifespan=lifespan,
        responses={422: {"model": ErrorResponse}},
    )
    application.state.settings = configured

    @application.middleware("http")
    async def response_headers(request: Request, call_next):
        request.state.request_id = str(uuid4())
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    def error_response(request: Request, status: int, code: str, message: str) -> JSONResponse:
        body = ErrorResponse(
            error=ErrorDetail(code=code, message=message),
            request_id=request.state.request_id,
        )
        return JSONResponse(status_code=status, content=body.model_dump())

    @application.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        message = "Recurso no encontrado." if exc.status_code == 404 else str(exc.detail)
        return error_response(request, exc.status_code, "http_error", message)

    @application.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        return error_response(request, 422, "invalid_request", "Revisa los datos enviados.")

    @application.exception_handler(AppError)
    async def app_error(request: Request, exc: AppError) -> JSONResponse:
        return error_response(request, exc.status, exc.code, exc.message)

    application.include_router(health_router, prefix="/api/v1")
    application.include_router(folders_router, prefix="/api/v1")
    application.include_router(analyses_router, prefix="/api/v1")
    application.include_router(chat_router, prefix="/api/v1")
    return application


app = create_app()
