"""Generate synthetic PDFs locally. No real documents or external services are used."""

from pathlib import Path

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject


def write_pdf(path: Path, texts: list[str], *, encrypted: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = PdfWriter()
    for text in texts:
        page = writer.add_blank_page(width=595, height=842)
        page[NameObject("/Resources")] = DictionaryObject(
            {
                NameObject("/Font"): DictionaryObject(
                    {
                        NameObject("/F1"): DictionaryObject(
                            {
                                NameObject("/Type"): NameObject("/Font"),
                                NameObject("/Subtype"): NameObject("/Type1"),
                                NameObject("/BaseFont"): NameObject("/Helvetica"),
                                NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
                            }
                        ),
                    }
                ),
            }
        )
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        content = DecodedStreamObject()
        content.set_data(f"BT /F1 12 Tf 50 780 Td ({escaped}) Tj ET".encode("cp1252"))
        page.replace_contents(content)
    if encrypted:
        writer.encrypt("demo-password")
    writer.write(path)


def create_demo(root: Path) -> None:
    write_pdf(
        root / "A" / "proyecto-atlas.PDF",
        [
            "Proyecto Atlas. La entrega está prevista para el 15 de diciembre de 2026.",
            "El equipo del proyecto Atlas tiene cuatro personas. Este es un documento de prueba.",
        ],
    )
    write_pdf(
        root / "A" / "anexos" / "presupuesto.pdf",
        [
            "El presupuesto de ejemplo del proyecto Atlas es de 12000 euros.",
        ],
    )
    write_pdf(root / "A" / "sin-texto.pdf", [""])
    (root / "A" / "ignorar.txt").write_text("Este archivo no debe analizarse.")
    write_pdf(
        root / "B" / "proyecto-boreal.pdf",
        [
            "Proyecto Boreal. Su color identificativo es verde y su código es BOREAL-42.",
        ],
    )


if __name__ == "__main__":
    target = Path(__file__).resolve().parents[1] / "examples" / "local-pdfs"
    create_demo(target)
    print(f"PDFs sintéticos creados en {target}")
