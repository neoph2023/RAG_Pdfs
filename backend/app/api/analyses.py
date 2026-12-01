from uuid import UUID

from fastapi import APIRouter, Query, Request

from app.schemas.analyses import (
    AnalysisResponse,
    CreateAnalysisRequest,
    CurrentAnalysisResponse,
    DocumentListResponse,
)
from app.schemas.errors import ErrorResponse
from app.schemas.search import SearchRequest, SearchResponse

router = APIRouter(
    tags=["Análisis"],
    responses={
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        410: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
        504: {"model": ErrorResponse},
    },
)


@router.get(
    "/analyses/current", response_model=CurrentAnalysisResponse, operation_id="get_current_analysis"
)
def current_analysis(request: Request) -> CurrentAnalysisResponse:
    return CurrentAnalysisResponse(analysis=request.app.state.repository.current())


@router.post(
    "/analyses", response_model=AnalysisResponse, status_code=202, operation_id="create_analysis"
)
async def create_analysis(request: Request, body: CreateAnalysisRequest) -> AnalysisResponse:
    return await request.app.state.analysis_manager.submit(body)


@router.get("/analyses/{analysis_id}", response_model=AnalysisResponse, operation_id="get_analysis")
def get_analysis(request: Request, analysis_id: UUID) -> AnalysisResponse:
    return request.app.state.repository.get(analysis_id)


@router.get(
    "/analyses/{analysis_id}/documents",
    response_model=DocumentListResponse,
    operation_id="get_analysis_documents",
)
def get_documents(
    request: Request,
    analysis_id: UUID,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
) -> DocumentListResponse:
    return request.app.state.repository.documents(analysis_id, offset, limit)


@router.delete(
    "/analyses/{analysis_id}",
    response_model=CurrentAnalysisResponse,
    status_code=202,
    operation_id="delete_analysis",
)
async def delete_analysis(request: Request, analysis_id: UUID) -> CurrentAnalysisResponse:
    await request.app.state.analysis_manager.delete(analysis_id)
    return CurrentAnalysisResponse(analysis=None)


@router.post(
    "/analyses/{analysis_id}/index",
    response_model=AnalysisResponse,
    status_code=202,
    operation_id="create_index",
)
async def create_index(request: Request, analysis_id: UUID) -> AnalysisResponse:
    """Build a vector index from stored pages; sends extracted text to OpenAI for embeddings."""
    return await request.app.state.analysis_manager.create_index(analysis_id)


@router.post(
    "/analyses/{analysis_id}/search",
    response_model=SearchResponse,
    operation_id="search_analysis",
)
def search_analysis(request: Request, analysis_id: UUID, body: SearchRequest) -> SearchResponse:
    """Retrieve source fragments with file and page metadata. Does not generate an LLM answer."""
    return request.app.state.indexer.search(analysis_id, body)
