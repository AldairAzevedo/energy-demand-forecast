"""Exportação do DOCX para PDF com o LibreOffice, instalado no Dev Container."""

import json
import shutil
import subprocess
from pathlib import Path
from typing import List, Tuple

import pymupdf

_TIMEOUT_S = 300
_FILTER_OPTIONS = {
    "ReduceImageResolution": {"type": "boolean", "value": "false"},
    "UseLosslessCompression": {"type": "boolean", "value": "true"},
    "ExportBookmarks": {"type": "boolean", "value": "true"},
}


def export_pdf(docx_path: Path) -> Path:
    """Gera o PDF ao lado do DOCX e devolve o caminho dele."""
    office = shutil.which("soffice")
    if office is None:
        raise FileNotFoundError(
            "LibreOffice não encontrado. Veja no README.md como instalá-lo no Dev Container."
        )
    command = [
        office,
        "--headless",
        "--convert-to",
        f"pdf:writer_pdf_Export:{json.dumps(_FILTER_OPTIONS)}",
        "--outdir",
        str(docx_path.parent),
        str(docx_path),
    ]
    subprocess.run(command, check=True, capture_output=True, timeout=_TIMEOUT_S)
    return docx_path.with_suffix(".pdf")


def heading_pages(pdf_path: Path) -> List[Tuple[int, str, int]]:
    """Nível, título e página de cada seção, lidos dos marcadores do PDF."""
    with pymupdf.open(pdf_path) as document:
        return [(level, title, page) for level, title, page in document.get_toc()]
