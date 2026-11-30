from pydantic import BaseModel, Field


class FolderEntry(BaseModel):
    name: str
    path: str


class FolderListing(BaseModel):
    path: str
    name: str
    parent_path: str | None
    folders: list[FolderEntry]
    pdf_count: int = Field(ge=0)
    truncated: bool = False


class FolderPreview(BaseModel):
    directory_path: str
    recursive: bool
    pdf_count: int
    warnings: list[str]
