from fastapi import APIRouter, Query, Request

from app.schemas.errors import ErrorResponse
from app.schemas.folders import FolderListing, FolderPreview
from app.services.discovery import scan_pdf_paths
from app.services.filesystem import FolderService

router = APIRouter(tags=["Carpetas"])


@router.get(
    "/folders",
    response_model=FolderListing,
    operation_id="list_folders",
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
def list_folders(
    request: Request,
    path: str | None = Query(default=None, max_length=4096),
) -> FolderListing:
    """Browse local subfolders without reading or sending document contents."""
    return FolderService(request.app.state.settings).list_folders(path)


@router.get(
    "/folders/preview",
    response_model=FolderPreview,
    operation_id="preview_folder",
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
def preview_folder(
    request: Request,
    path: str = Query(min_length=1, max_length=4096),
    recursive: bool = True,
) -> FolderPreview:
    """Count matching PDFs before analysis, applying the same traversal policy as ingestion."""
    settings = request.app.state.settings
    root = FolderService(settings).validate_directory(path)
    paths, warnings = scan_pdf_paths(root, recursive, settings)
    return FolderPreview(
        directory_path=str(root), recursive=recursive, pdf_count=len(paths), warnings=warnings
    )
