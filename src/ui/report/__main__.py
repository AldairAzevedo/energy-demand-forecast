"""Gera o relatório em DOCX e PDF a partir dos resultados salvos em data/db."""

import logging
from pathlib import Path
from typing import List, Tuple

from src.pipelines.report_data import load_report_data
from src.ui.report.content import build_report
from src.ui.report.pdf_export import export_pdf, heading_pages

_ROOT = Path(__file__).resolve().parents[3]
_REPORT_PATH = _ROOT / "report" / "Relatorio_PGENE585_Aldair_Azevedo.docx"
_CREST = _ROOT / "presentation" / "assets" / "brasao_ufam.jpg"
_MAX_PASSES = 5

logger = logging.getLogger(__name__)


def main() -> None:
    """Refaz o DOCX e o PDF até que o sumário traga as páginas finais."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    data = load_report_data(str(_ROOT))
    contents: List[Tuple[int, str, int]] = []
    for _ in range(_MAX_PASSES):
        pdf_path = export_pdf(build_report(data, _CREST, _REPORT_PATH, contents))
        pages = heading_pages(pdf_path)
        if pages == contents:
            logger.info("Relatório gerado: %s e %s", _REPORT_PATH, pdf_path.name)
            return
        contents = pages
    raise RuntimeError("As páginas do sumário não se estabilizaram.")


if __name__ == "__main__":
    main()
