"""Montagem do relatório completo: capa, sumário, seções e referências."""

from pathlib import Path
from typing import Sequence, Tuple

from src.pipelines.report_data import ReportData
from src.ui.report import discussion, methodology, results
from src.ui.report.docx_builder import ReportBuilder
from src.ui.report.page_art import BAND_HEIGHT_CM, cover_background, header_band
from src.ui.report.theme import (
    COVER_AUTHOR,
    COVER_COURSE,
    COVER_INSTITUTION,
    COVER_SECONDARY,
    WHITE,
)

_TITLE = "Previsão Horária de Consumo Elétrico em Edifícios Inteligentes"
_AUTHOR = "Aldair da Silva Azevedo"
_HEADER_TAG = "UFAM · PPGEE · PGENE585 | Previsão de Consumo Elétrico (Zenodo 2025)"
_FOOTER_AUTHOR = f"Mestrando: {_AUTHOR}  |  Prof. Dr.: Kenny Vinente"
_REFERENCES = (
    "BREIMAN, L. Random forests. Machine Learning, v. 45, n. 1, p. 5-32, 2001.",
    "GEURTS, P.; ERNST, D.; WEHENKEL, L. Extremely randomized trees. Machine Learning, v. 63, "
    "n. 1, p. 3-42, 2006.",
    "GOMES, L.; VALE, Z.; FARIA, P.; SOARES, J. 2025 Competition on Electric Energy Consumption "
    "Forecast Adopting Multi-criteria Performance Metrics. Versão 4.5.1. Zenodo, 2025. Disponível "
    "em: https://zenodo.org/records/16061225.",
    "HOCHREITER, S.; SCHMIDHUBER, J. Long short-term memory. Neural Computation, v. 9, n. 8, "
    "p. 1735-1780, 1997.",
    "HOERL, A. E.; KENNARD, R. W. Ridge regression: biased estimation for nonorthogonal problems. "
    "Technometrics, v. 12, n. 1, p. 55-67, 1970.",
    "LIM, B.; ARIK, S. O.; LOEFF, N.; PFISTER, T. Temporal Fusion Transformers for interpretable "
    "multi-horizon time series forecasting. International Journal of Forecasting, v. 37, n. 4, "
    "p. 1748-1764, 2021.",
    "MISTRAL AI. Timestral-5M. Hugging Face, 2026. Disponível em: "
    "https://huggingface.co/mistralai/Timestral-5M.",
    "PEDREGOSA, F. et al. Scikit-learn: machine learning in Python. Journal of Machine Learning "
    "Research, v. 12, p. 2825-2830, 2011.",
    "WOLPERT, D. H. Stacked generalization. Neural Networks, v. 5, n. 2, p. 241-259, 1992.",
)


def build_report(
    data: ReportData, crest: Path, path: Path, contents: Sequence[Tuple[int, str, int]] = ()
) -> Path:
    """Monta o relatório em DOCX com o sumário informado."""
    results.check_narrative(data)
    builder = ReportBuilder(_TITLE, _AUTHOR)
    _cover(builder, crest)
    builder.body_section(header_band(), BAND_HEIGHT_CM, _HEADER_TAG, _FOOTER_AUTHOR)
    builder.table_of_contents("SUMÁRIO", contents)
    methodology.introduction(builder)
    methodology.dataset(builder, data)
    methodology.methodology(builder)
    results.results(builder, data)
    discussion.discussion(builder, data)
    discussion.conclusion(builder, data)
    builder.heading("REFERÊNCIAS", new_page=True)
    for reference in _REFERENCES:
        builder.reference(reference)
    discussion.appendices(builder, data)
    return builder.save(path)


def _cover(builder: ReportBuilder, crest: Path) -> None:
    builder.page_background(
        cover_background(crest), "Fundo da capa com o brasão da Universidade Federal do Amazonas"
    )
    builder.cover_line("UNIVERSIDADE FEDERAL DO AMAZONAS (UFAM)", 14, COVER_INSTITUTION, True, 150)
    builder.cover_line("Faculdade de Tecnologia (FT)", 11.5, COVER_SECONDARY)
    builder.cover_line(
        "Programa de Pós-Graduação em Engenharia Elétrica (PPGEE)", 11.5, COVER_SECONDARY
    )
    builder.cover_line(
        "PGENE585 – Transição Energética Sustentável e Mercados de Energia", 11, COVER_COURSE, True
    )
    builder.cover_line(_TITLE, 28, WHITE, True, 60)
    builder.cover_line(
        "Comparação de oito modelos, do linear ao fundacional, por acurácia, tempo e energia "
        "computacional nos dados da competição Zenodo 2025",
        14,
        COVER_SECONDARY,
        space_before=12,
    )
    builder.cover_line(f"Mestrando: {_AUTHOR}", 13, COVER_AUTHOR, True, 80)
    builder.cover_line("Prof. Dr.: Kenny Vinente", 13, COVER_AUTHOR, True)
    builder.cover_line("Manaus - AM   ·   2026", 11, COVER_SECONDARY, space_before=8)
