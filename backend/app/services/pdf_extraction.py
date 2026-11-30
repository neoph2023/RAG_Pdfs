import hashlib
import io
import stat
from pathlib import Path

from pypdf import PdfReader

from app.core.config import Settings
from app.core.errors import AppError
from app.schemas.analyses import DocumentResponse, ExtractedPage
from app.services.filesystem import FolderService


def extract_pdf(
    root: Path, document: DocumentResponse, remaining_pages: int, settings: Settings
) -> tuple[DocumentResponse, list[ExtractedPage]]:
    path = root / document.relative_path
    result = document.model_copy(deep=True)
    try:
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode) or not FolderService(settings).is_allowed(
            path.resolve()
        ):
            raise ValueError("The source is no longer an allowed regular file")
        with path.open("rb") as source:
            content = source.read(settings.max_pdf_bytes + 1)
        result.size_bytes = len(content)
        if len(content) > settings.max_pdf_bytes:
            result.status = "skipped"
            result.warnings = ["Supera el tamaño máximo permitido por PDF."]
            return result, []
        result.sha256 = hashlib.sha256(content).hexdigest()
        pdf = PdfReader(io.BytesIO(content))
        if pdf.is_encrypted:
            result.status = "skipped"
            result.warnings = ["PDF protegido: utiliza una copia sin contraseña."]
            return result, []
        result.page_count = len(pdf.pages)
        if result.page_count > remaining_pages:
            raise AppError(
                422,
                "page_limit",
                f"Se supera el límite de {settings.max_pages} páginas. "
                "Selecciona menos documentos.",
            )
        # LlamaIndex's reader preserves page labels and constructs one Document per page.
        # Import lazily, after project-local tokenizer/model caches have been configured.
        from llama_index.readers.file import PDFReader

        documents = PDFReader(return_full_document=False).load_data(file=path)
        after = path.stat()
        if (before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
        ):
            raise ValueError("PDF changed while being read")
        pages = [
            ExtractedPage(
                document_id=document.id,
                page_number=number,
                page_label=str(page.metadata.get("page_label", number)),
                text=page.text.strip(),
            )
            for number, page in enumerate(documents, 1)
            if page.text.strip()
        ]
        result.text_page_count = len(pages)
        result.preview = pages[0].text[:400] if pages else None
        result.status = "processed" if pages else "skipped"
        empty = result.page_count - len(pages)
        if not pages:
            result.warnings = ["Sin texto extraíble. Si es un escaneo, necesita OCR."]
        elif empty:
            result.warnings = [f"{empty} páginas sin texto extraíble; podrían necesitar OCR."]
        return result, pages
    except AppError:
        raise
    except Exception:
        result.status = "failed"
        result.warnings = [
            "No se pudo leer el PDF. Puede estar dañado, haber cambiado o no tener permiso."
        ]
        result.preview = None
        result.text_page_count = 0
        return result, []
