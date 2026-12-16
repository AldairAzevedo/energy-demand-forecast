"""Gerador oficial de slides UFAM/PPGEE (PPTX + PDF) para o desafio Zenodo 2025."""

import json
import os
import sys
import textwrap
from copy import deepcopy
from typing import Any, Dict, List, Tuple

import matplotlib.image as mpimg
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from matplotlib.patches import FancyBboxPatch, Rectangle
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

_ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

from src.core.parameter_schema import MODEL_KEYS, sanitize_model_config  # noqa: E402
from src.pipelines.zenodo_pipeline import ZenodoPipeline  # noqa: E402
from src.utils.experiment_db import ExperimentDatabase  # noqa: E402

NAVY = RGBColor(11, 31, 58)
BLUE = RGBColor(29, 78, 216)
DARK = RGBColor(30, 41, 59)
MUTED = RGBColor(100, 116, 139)
GREEN = RGBColor(5, 150, 105)
AMBER = RGBColor(217, 119, 6)
LIGHT_BG = RGBColor(248, 250, 252)
CARD_BORDER = RGBColor(203, 213, 225)
WHITE = RGBColor(255, 255, 255)

_NAVY_HEX = "#0B1F3A"
_BLUE_HEX = "#1D4ED8"
_DARK_HEX = "#1E293B"
_MUTED_HEX = "#64748B"
_GREEN_HEX = "#059669"
_AMBER_HEX = "#D97706"
_LIGHT_HEX = "#F8FAFC"
_BORDER_HEX = "#CBD5E1"
_WHITE_HEX = "#FFFFFF"

_INST_TOP = "UNIVERSIDADE FEDERAL DO AMAZONAS (UFAM)"
_INST_SUB = (
    "Faculdade de Tecnologia (FT) · Programa de Pós-Graduação em Engenharia Elétrica (PPGEE)"
)
_COURSE_LINE = "PGENE585 — Transição Energética Sustentável e Mercados de Energia"
_HEADER_TAG = "UFAM · PPGEE · PGENE585 | Previsão de Consumo Elétrico (Zenodo 2025)"
_FOOTER_AUTHOR = "Mestrando: Aldair da Silva Azevedo  |  Docente: Prof. Dr. Kenny Vinente"
_BENCH_TITLE = "10. Resultados Reais: Ranking por Maior Acurácia (8 Modelos)"
_CHART_TITLE = "11. Gráfico Comparativo: Contexto Pré-Corte → Previsão 1h"
_CHART_SUBTITLE = (
    "Comparação entre os 8 modelos avaliados · Exibindo o 1º por Maior Acurácia "
    "vs. Timestral (Zero-Shot + P10–P90)"
)
_CONCLUSION_TITLE = "17. Conclusões, Qualidade de Software & Acesso ao Sistema"
_DIAG_TITLE = "16. Diagnóstico Visual: Treino vs. Teste & Erro por Turno"
_DIAG_SUBTITLE = (
    "Comparação entre erro no treino e no teste (Overfitting/Bom Ajuste) e "
    "desempenho por turno do dia"
)
_SCENARIOS_ORDER = ("v1_internal_split", "v1_to_v2", "v1_v2_to_v4")


def _add_chrome_pptx(slide: Any, slide_num: int, total_slides: int, logo_path: str = "") -> None:
    """Adiciona cabeçalho institucional UFAM e rodapé numerado no slide PPTX."""
    top_bar = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.36)
    )
    top_bar.fill.solid()
    top_bar.fill.fore_color.rgb = NAVY
    top_bar.line.fill.background()

    tb_top = slide.shapes.add_textbox(Inches(0.6), Inches(0.05), Inches(12.1), Inches(0.28))
    p_top = tb_top.text_frame.paragraphs[0]
    p_top.text = _HEADER_TAG
    p_top.font.size = Pt(10)
    p_top.font.bold = True
    p_top.font.color.rgb = RGBColor(191, 219, 254)

    accent = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0), Inches(0.36), Inches(13.333), Inches(0.04)
    )
    accent.fill.solid()
    accent.fill.fore_color.rgb = GREEN
    accent.line.fill.background()

    foot_line = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0.6), Inches(7.05), Inches(12.133), Inches(0.015)
    )
    foot_line.fill.solid()
    foot_line.fill.fore_color.rgb = CARD_BORDER
    foot_line.line.fill.background()

    tb_f = slide.shapes.add_textbox(Inches(0.6), Inches(7.1), Inches(9.5), Inches(0.3))
    p_f = tb_f.text_frame.paragraphs[0]
    p_f.text = _FOOTER_AUTHOR
    p_f.font.size = Pt(9.5)
    p_f.font.color.rgb = MUTED

    tb_n = slide.shapes.add_textbox(Inches(10.5), Inches(7.1), Inches(2.233), Inches(0.3))
    p_n = tb_n.text_frame.paragraphs[0]
    p_n.text = f"Slide {slide_num} / {total_slides}"
    p_n.alignment = PP_ALIGN.RIGHT
    p_n.font.size = Pt(9.5)
    p_n.font.bold = True
    p_n.font.color.rgb = NAVY

    if logo_path and os.path.exists(logo_path):
        slide.shapes.add_picture(logo_path, Inches(12.18), Inches(0.48), width=Inches(0.68))


def _add_header(slide: Any, title_text: str, subtitle_text: str) -> None:
    tb = slide.shapes.add_textbox(Inches(0.6), Inches(0.52), Inches(12.1), Inches(1.05))
    tf = tb.text_frame
    tf.word_wrap = True
    p1 = tf.paragraphs[0]
    p1.text = title_text
    p1.font.size = Pt(22)
    p1.font.bold = True
    p1.font.color.rgb = NAVY

    p2 = tf.add_paragraph()
    p2.text = subtitle_text
    p2.font.size = Pt(12.5)
    p2.font.color.rgb = BLUE
    p2.space_before = Pt(3)


def _add_cards(slide: Any, points: List[Tuple[str, str]], top_in: float = 1.65) -> None:
    n_items = max(1, len(points))
    avail_h = 5.2 - (top_in - 1.65)
    gap = 0.16
    card_h = min(1.55, (avail_h - gap * (n_items - 1)) / n_items)
    accents = [BLUE, GREEN, AMBER, NAVY]

    for idx, (head, desc) in enumerate(points):
        y = top_in + idx * (card_h + gap)
        card = slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.6), Inches(y), Inches(12.133), Inches(card_h)
        )
        card.fill.solid()
        card.fill.fore_color.rgb = LIGHT_BG
        card.line.color.rgb = CARD_BORDER
        card.line.width = Pt(1)

        stripe = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0.6), Inches(y), Inches(0.1), Inches(card_h)
        )
        stripe.fill.solid()
        stripe.fill.fore_color.rgb = accents[idx % len(accents)]
        stripe.line.fill.background()

        tb = slide.shapes.add_textbox(
            Inches(0.85), Inches(y + 0.1), Inches(11.7), Inches(card_h - 0.18)
        )
        tf = tb.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        r1 = p.add_run()
        r1.text = head
        r1.font.bold = True
        r1.font.size = Pt(13.5)
        r1.font.color.rgb = NAVY

        r2 = p.add_run()
        r2.text = desc
        r2.font.size = Pt(13)
        r2.font.color.rgb = DARK


def _set_notes(slide: Any, note_text: str) -> None:
    """Adiciona notas do apresentador (Speaker Notes) no slide PPTX."""
    notes_slide = slide.notes_slide
    notes_slide.notes_text_frame.text = note_text


def _add_text_slide(
    prs: Presentation,
    title: str,
    subtitle: str,
    points: List[Tuple[str, str]],
    slide_num: int,
    total_slides: int,
    logo_path: str = "",
) -> Any:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _add_chrome_pptx(slide, slide_num, total_slides, logo_path=logo_path)
    _add_header(slide, title, subtitle)
    _add_cards(slide, points)
    return slide


def _build_cover(prs: Presentation, logo_path: str = "") -> Any:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    bg = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(7.5)
    )
    bg.fill.solid()
    bg.fill.fore_color.rgb = NAVY
    bg.line.fill.background()

    side_bar = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.28), Inches(7.5)
    )
    side_bar.fill.solid()
    side_bar.fill.fore_color.rgb = GREEN
    side_bar.line.fill.background()

    gold_bar = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0.28), Inches(0), Inches(0.08), Inches(7.5)
    )
    gold_bar.fill.solid()
    gold_bar.fill.fore_color.rgb = AMBER
    gold_bar.line.fill.background()

    tb = slide.shapes.add_textbox(Inches(0.95), Inches(1.1), Inches(9.5), Inches(5.5))
    tf = tb.text_frame
    tf.word_wrap = True

    if logo_path and os.path.exists(logo_path):
        badge = slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Inches(10.65), Inches(0.95), Inches(2.0), Inches(2.05)
        )
        badge.fill.solid()
        badge.fill.fore_color.rgb = WHITE
        badge.line.color.rgb = AMBER
        badge.line.width = Pt(2)
        slide.shapes.add_picture(logo_path, Inches(10.83), Inches(1.12), width=Inches(1.64))

    lines = [
        (_INST_TOP, 15, True, RGBColor(110, 231, 183), 0),
        (_INST_SUB, 12.5, False, RGBColor(203, 213, 225), 4),
        (_COURSE_LINE, 12, True, RGBColor(147, 197, 253), 6),
        ("Previsão Horária de Consumo Elétrico em Edifícios Inteligentes", 32, True, WHITE, 24),
        (
            "Do Baseline Linear ao Ensemble Stacking, LSTM, TFT e Modelo Fundacional "
            "Mistral Timestral (Zero-Shot + Faixa P10–P90) — Desafio Zenodo 2025",
            16,
            False,
            RGBColor(226, 232, 240),
            14,
        ),
        (
            "Mestrando: Aldair da Silva Azevedo   |   Docente: Prof. Dr. Kenny Vinente",
            14,
            True,
            RGBColor(253, 224, 71),
            34,
        ),
        ("Manaus - AM   ·   2026", 12, False, RGBColor(148, 163, 184), 6),
    ]
    for idx, (text, sz, bold, color, sp_before) in enumerate(lines):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.text = text
        p.font.size = Pt(sz)
        p.font.bold = bold
        p.font.color.rgb = color
        if sp_before:
            p.space_before = Pt(sp_before)
    return slide


def _ranked_accuracy_items(data: Dict[str, Any]) -> List[Tuple[str, Dict[str, Any]]]:
    bench = data.get("models_benchmarking", {})
    items = [(k, v) for k, v in bench.items() if isinstance(v, dict)]
    return sorted(items, key=lambda kv: float(kv[1].get("metrics", {}).get("rmse", 1e12)))


def _accuracy_subtitle(data: Dict[str, Any]) -> str:
    ranked = _ranked_accuracy_items(data)
    sc_label = data.get("scenario_label", "Zenodo 2025")
    if not ranked:
        return f"Cenário ativo: {sc_label}"
    top_info = ranked[0][1]
    top_rmse = float(top_info.get("metrics", {}).get("rmse", 0.0))
    return (
        f"Cenário ativo: {sc_label}  |  "
        f"Campeão por Maior Acurácia: {top_info.get('name', '-')} (RMSE: {top_rmse:.1f} W)"
    )


def _format_bench_rows(data: Dict[str, Any]) -> List[List[str]]:
    ranked = _ranked_accuracy_items(data)
    rows = [
        [
            "Modelo (Ranking)",
            "RMSE (W)",
            "MAE (W)",
            "R²",
            "Nota (0-100)",
            "Energia (mWh)",
            "Tempo (ms)",
        ]
    ]
    for idx, (_, info) in enumerate(ranked, start=1):
        m = info["metrics"]
        rows.append(
            [
                f"{idx}º {info['name']}",
                f"{m['rmse']:.1f}",
                f"{m['mae']:.1f}",
                f"{m['r2']:.4f} ({m['r2'] * 100.0:.1f}%)",
                f"{m.get('multi_criteria_score', 0.0):.1f}",
                f"{m.get('energy_mwh', 0.0):.2f}",
                f"{m['runtime_ms']:.1f}",
            ]
        )
    return rows


def _build_benchmark_slide(
    prs: Presentation,
    data: Dict[str, Any],
    slide_num: int,
    total_slides: int,
    logo_path: str = "",
    title_text: str = _BENCH_TITLE,
) -> Any:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _add_chrome_pptx(slide, slide_num, total_slides, logo_path=logo_path)
    _add_header(slide, title_text, _accuracy_subtitle(data))

    rows = _format_bench_rows(data)
    table_shape = slide.shapes.add_table(
        len(rows), 7, Inches(0.6), Inches(1.68), Inches(12.133), Inches(4.0)
    )
    table = table_shape.table
    widths = [3.483, 1.25, 1.25, 1.65, 1.45, 1.55, 1.5]
    for idx, w in enumerate(widths):
        table.columns[idx].width = Inches(w)

    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            cell = table.cell(r_idx, c_idx)
            p = cell.text_frame.paragraphs[0]
            p.text = val
            p.font.size = Pt(11)
            if r_idx == 0:
                cell.fill.solid()
                cell.fill.fore_color.rgb = NAVY
                p.font.color.rgb = WHITE
                p.font.bold = True
            else:
                if r_idx % 2 == 0:
                    cell.fill.solid()
                    cell.fill.fore_color.rgb = LIGHT_BG
                p.font.color.rgb = DARK

    _add_cards(
        slide,
        [
            (
                "Leitura Multi-Critério (3 Pilares Zenodo): ",
                "Comparamos acurácia (RMSE, MAE, R²), tempo de execução e energia computacional "
                "(mWh), alternando na interface entre Maior Acurácia e Nota Multi-Critério.",
            ),
        ],
        top_in=5.85,
    )
    return slide


def _build_chart_slide(
    prs: Presentation,
    img_path: str,
    slide_num: int,
    total_slides: int,
    logo_path: str = "",
    title_text: str = _CHART_TITLE,
    subtitle_text: str = _CHART_SUBTITLE,
) -> Any:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _add_chrome_pptx(slide, slide_num, total_slides, logo_path=logo_path)
    _add_header(slide, title_text, subtitle_text)
    if os.path.exists(img_path):
        slide.shapes.add_picture(img_path, Inches(0.65), Inches(1.62), width=Inches(12.0))
    return slide


def _pdf_chrome(fig: Figure, slide_num: int, total_slides: int, logo_path: str = "") -> None:
    fig.patches.append(
        Rectangle(
            (0, 0.94), 1.0, 0.06, transform=fig.transFigure, facecolor=_NAVY_HEX, edgecolor="none"
        )
    )
    fig.patches.append(
        Rectangle(
            (0, 0.933),
            1.0,
            0.007,
            transform=fig.transFigure,
            facecolor=_GREEN_HEX,
            edgecolor="none",
        )
    )
    fig.text(0.05, 0.968, _HEADER_TAG, fontsize=9, fontweight="bold", color="#BFDBFE", va="center")
    fig.text(0.05, 0.025, _FOOTER_AUTHOR, fontsize=8.5, color=_MUTED_HEX, va="center")
    fig.text(
        0.95,
        0.025,
        f"Slide {slide_num} / {total_slides}",
        fontsize=8.5,
        fontweight="bold",
        color=_NAVY_HEX,
        ha="right",
        va="center",
    )
    if logo_path and os.path.exists(logo_path):
        ax_logo = fig.add_axes((0.915, 0.815, 0.055, 0.10))
        ax_logo.imshow(mpimg.imread(logo_path))
        ax_logo.axis("off")


def _pdf_cover_page(pdf: PdfPages, logo_path: str = "") -> None:
    fig = Figure(figsize=(13.333, 7.5))
    fig.patch.set_facecolor(_NAVY_HEX)
    fig.patches.append(
        Rectangle(
            (0, 0), 0.022, 1.0, transform=fig.transFigure, facecolor=_GREEN_HEX, edgecolor="none"
        )
    )
    fig.patches.append(
        Rectangle(
            (0.022, 0),
            0.006,
            1.0,
            transform=fig.transFigure,
            facecolor=_AMBER_HEX,
            edgecolor="none",
        )
    )
    fig.text(0.07, 0.84, _INST_TOP, fontsize=14, fontweight="bold", color="#6EE7B7")
    fig.text(0.07, 0.79, _INST_SUB, fontsize=11, color="#CBD5E1")
    fig.text(0.07, 0.74, _COURSE_LINE, fontsize=10.5, fontweight="bold", color="#93C5FD")
    fig.text(
        0.07,
        0.57,
        "Previsão Horária de Consumo Elétrico\nem Edifícios Inteligentes",
        fontsize=27,
        fontweight="bold",
        color=_WHITE_HEX,
        va="center",
    )
    sub = textwrap.fill(
        "Do Baseline Linear ao Ensemble Stacking, LSTM, TFT e Modelo Fundacional "
        "Mistral Timestral (Zero-Shot + Faixa P10–P90) — Desafio Zenodo 2025",
        width=82,
    )
    fig.text(0.07, 0.39, sub, fontsize=13.5, color="#E2E8F0", va="top")
    fig.text(
        0.07,
        0.20,
        "Mestrando: Aldair da Silva Azevedo   |   Docente: Prof. Dr. Kenny Vinente",
        fontsize=12.5,
        fontweight="bold",
        color="#FDE047",
    )
    fig.text(0.07, 0.14, "Manaus - AM   ·   2026", fontsize=11, color="#94A3B8")
    if logo_path and os.path.exists(logo_path):
        ax_badge = fig.add_axes((0.79, 0.62, 0.16, 0.28))
        ax_badge.set_xlim(0, 1)
        ax_badge.set_ylim(0, 1)
        ax_badge.axis("off")
        ax_badge.add_patch(
            FancyBboxPatch(
                (0.02, 0.02),
                0.96,
                0.96,
                boxstyle="round,pad=0.02,rounding_size=0.08",
                facecolor=_WHITE_HEX,
                edgecolor=_AMBER_HEX,
                linewidth=2.0,
            )
        )
        ax_img = fig.add_axes((0.805, 0.645, 0.13, 0.23))
        ax_img.imshow(mpimg.imread(logo_path))
        ax_img.axis("off")
    pdf.savefig(fig, facecolor=fig.get_facecolor())


def _pdf_text_page(
    pdf: PdfPages,
    title: str,
    subtitle: str,
    points: List[Tuple[str, str]],
    slide_num: int,
    total_slides: int,
    logo_path: str = "",
) -> None:
    fig = Figure(figsize=(13.333, 7.5))
    fig.patch.set_facecolor(_WHITE_HEX)
    _pdf_chrome(fig, slide_num, total_slides, logo_path=logo_path)
    fig.text(0.05, 0.88, title, fontsize=19, fontweight="bold", color=_NAVY_HEX, va="top")
    fig.text(0.05, 0.82, subtitle, fontsize=11.5, color=_BLUE_HEX, va="top")

    ax = fig.add_axes((0.05, 0.08, 0.90, 0.70))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    n_items = max(1, len(points))
    gap = 0.04
    card_h = min(0.28, (0.96 - gap * (n_items - 1)) / n_items)
    accents = [_BLUE_HEX, _GREEN_HEX, _AMBER_HEX, _NAVY_HEX]
    for idx, (head, body) in enumerate(points):
        y_top = 0.98 - idx * (card_h + gap)
        y_bot = y_top - card_h
        ax.add_patch(
            FancyBboxPatch(
                (0.005, y_bot),
                0.99,
                card_h,
                boxstyle="round,pad=0.01,rounding_size=0.015",
                facecolor=_LIGHT_HEX,
                edgecolor=_BORDER_HEX,
                linewidth=1.0,
            )
        )
        ax.add_patch(Rectangle((0.005, y_bot), 0.008, card_h, facecolor=accents[idx % 4]))
        wrapped = textwrap.fill(f"{head}{body}", width=106)
        ax.text(0.025, y_top - 0.03, wrapped, fontsize=11, color=_DARK_HEX, va="top")
    pdf.savefig(fig)


def _pdf_benchmark_page(
    pdf: PdfPages,
    data: Dict[str, Any],
    title_text: str,
    slide_num: int,
    total_slides: int,
    logo_path: str = "",
) -> None:
    fig_tbl = Figure(figsize=(13.333, 7.5))
    fig_tbl.patch.set_facecolor(_WHITE_HEX)
    _pdf_chrome(fig_tbl, slide_num, total_slides, logo_path=logo_path)
    fig_tbl.text(0.05, 0.88, title_text, fontsize=19, fontweight="bold", color=_NAVY_HEX, va="top")
    fig_tbl.text(0.05, 0.82, _accuracy_subtitle(data), fontsize=11.5, color=_BLUE_HEX, va="top")
    ax_t = fig_tbl.add_axes((0.04, 0.12, 0.92, 0.65))
    ax_t.axis("off")
    rows = _format_bench_rows(data)
    if len(rows) > 1:
        tbl = ax_t.table(
            cellText=rows[1:],
            colLabels=rows[0],
            colWidths=[0.30, 0.10, 0.10, 0.14, 0.11, 0.13, 0.12],
            loc="center",
            cellLoc="center",
        )
        tbl.auto_set_font_size(False)
        tbl.set_fontsize(8.5)
        tbl.scale(1.0, 2.0)
        for (r, _c), cell in tbl.get_celld().items():
            if r == 0:
                cell.set_facecolor(_NAVY_HEX)
                cell.set_text_props(color=_WHITE_HEX, fontweight="bold")
            elif r % 2 == 0:
                cell.set_facecolor(_LIGHT_HEX)
    pdf.savefig(fig_tbl, dpi=300)


def _pdf_chart_page(
    pdf: PdfPages,
    img_path: str,
    title_text: str,
    slide_num: int,
    total_slides: int,
    logo_path: str = "",
    subtitle_text: str = _CHART_SUBTITLE,
) -> None:
    if not os.path.exists(img_path):
        return
    fig_img = Figure(figsize=(13.333, 7.5), dpi=300)
    fig_img.patch.set_facecolor(_WHITE_HEX)
    _pdf_chrome(fig_img, slide_num, total_slides, logo_path=logo_path)
    fig_img.text(0.05, 0.88, title_text, fontsize=19, fontweight="bold", color=_NAVY_HEX, va="top")
    fig_img.text(0.05, 0.82, subtitle_text, fontsize=11.5, color=_BLUE_HEX, va="top")
    ax_i = fig_img.add_axes((0.04, 0.07, 0.92, 0.72))
    ax_i.imshow(mpimg.imread(img_path), interpolation="lanczos")
    ax_i.axis("off")
    pdf.savefig(fig_img, dpi=300)


def _export_matching_pdf(
    pdf_path: str,
    slides_content: List[Tuple[str, str, List[Tuple[str, str]]]],
    scenario_bundles: List[Tuple[str, str, Dict[str, Any], str]],
    diag_img: str,
    conclusion: Tuple[str, str, List[Tuple[str, str]]],
    logo_path: str = "",
) -> None:
    """Gera versão PDF institucional UFAM/PPGEE espelhada dos slides PPTX."""
    total_slides = 1 + len(slides_content) + len(scenario_bundles) * 2 + 2
    with PdfPages(pdf_path) as pdf:
        _pdf_cover_page(pdf, logo_path=logo_path)
        for idx, (title, subtitle, points) in enumerate(slides_content, start=2):
            _pdf_text_page(pdf, title, subtitle, points, idx, total_slides, logo_path=logo_path)

        cur_num = len(slides_content) + 2
        for tbl_title, chart_title, sc_data, sc_img in scenario_bundles:
            _pdf_benchmark_page(pdf, sc_data, tbl_title, cur_num, total_slides, logo_path=logo_path)
            _pdf_chart_page(
                pdf, sc_img, chart_title, cur_num + 1, total_slides, logo_path=logo_path
            )
            cur_num += 2

        _pdf_chart_page(
            pdf,
            diag_img,
            _DIAG_TITLE,
            cur_num,
            total_slides,
            logo_path=logo_path,
            subtitle_text=_DIAG_SUBTITLE,
        )
        _pdf_text_page(
            pdf,
            conclusion[0],
            conclusion[1],
            conclusion[2],
            total_slides,
            total_slides,
            logo_path=logo_path,
        )


def _build_slides_content(data: Dict[str, Any]) -> List[Tuple[str, str, List[Tuple[str, str]]]]:
    return [
        (
            "1. O Problema na Prática: Por Que Prever Consumo Elétrico?",
            "Aplicação real na transição energética e mercados de energia (PGENE585)",
            [
                (
                    "O Desafio: ",
                    "Um edifício inteligente consome energia de forma variável e gera energia "
                    "solar no telhado. Precisamos prever quanto ele vai consumir na próxima 1h.",
                ),
                (
                    "Para Que Serve: ",
                    "Permite antecipar picos de carga do edifício, planejar contratação de "
                    "demanda e comparar modelos sob critérios de acurácia, tempo e energia (mWh).",
                ),
                (
                    "Regra de Ouro (Zero Trapaça): ",
                    "O modelo só pode usar informações do passado e do clima previsto — nunca "
                    "olhar o consumo futuro.",
                ),
            ],
        ),
        (
            "2. Dados Brutos e Limpeza (5 min → 1 hora)",
            "Transformando medições ruidosas de sensores em uma série horária confiável",
            [
                (
                    "Leituras Originais (v1.0): ",
                    f"{data['total_5min_samples']} amostras medidas a cada 5 minutos em 1 ano.",
                ),
                (
                    "Agregação Horária: ",
                    f"Convertidas em {data['total_hourly_samples']} horas para eliminar ruídos "
                    "instantâneos (ex.: compressor ligando por 5 min) e alinhar ao mercado 1h.",
                ),
                (
                    "Padronização Multi-Dataset: ",
                    "Corrigimos diferenças de unidades (ºC / ˚C) entre v1.0, v2.0 (40 dias) e "
                    "v4 (3 dias oficiais) com cache em disco.",
                ),
            ],
        ),
        (
            "3. Engenharia de Atributos Causais: Ensinando o Tempo ao Modelo",
            "Memória autoregressiva, Relógio Circular e Sensores Físicos",
            [
                (
                    "Memória (Lags): ",
                    "Consumo de 1h, 2h, 3h, 24h (ontem) e 168h (semana passada) atrás.",
                ),
                (
                    "Relógio Circular (sin/cos): ",
                    "No círculo trigonométrico, o modelo entende que 23h é vizinha da meia-noite.",
                ),
                (
                    "Sensores Externos (Covariáveis): ",
                    "Temperatura externa (°C) e geração solar FV (W) — configuráveis na interface.",
                ),
            ],
        ),
        (
            "4. Primeiros Modelos & Protocolo Sem Vazamento",
            "Comparando Regressão Linear contra Árvores de Decisão em 3 Cenários",
            [
                (
                    "Baseline & Árvores: ",
                    "Ridge Linear (~13 ms), Random Forest e HistGradientBoosting (árvores em "
                    "sequência que corrigem erros residuais).",
                ),
                (
                    "3 Cenários com Ponto de Corte: ",
                    "Split interno em v1, Cross-Dataset v1 → v2 (40 dias inéditos) e Oficial "
                    "v1+v2 → v4 (apenas hora, temperatura e memória <= 24h).",
                ),
                (
                    "Diagnóstico Automático: ",
                    "Classificação entre Bom Ajuste, Overfitting (decorou treino) e Underfitting "
                    "(subajuste), além do mapa de erro por turno do dia.",
                ),
            ],
        ),
        (
            "5. Fase 1: Novos Sinais Físicos + Auto-Ajuste Fino",
            "Antecipando rampas de carga e calibrando hiperparâmetros automaticamente",
            [
                (
                    "Inércia Térmica (temp_c): ",
                    "Diferença de temperatura em 1h e 24h + média móvel de 6h para prever o peso "
                    "do ar-condicionado (compatível inclusive com v4).",
                ),
                (
                    "Sinal Intra-Hora (5 min de t-1): ",
                    "Mede se o consumo estava subindo ou descendo no fim da hora anterior, "
                    "antecipando viradas bruscas de turno.",
                ),
                (
                    "Auto-Tuning (TimeSeriesSplit): ",
                    "Busca automática dos melhores hiperparâmetros testando em blocos futuros do "
                    "treino sem vazamento de dados.",
                ),
            ],
        ),
        (
            "6. Fase 2: Extra Trees + Ensemble Stacking",
            "A 'Sabedoria da Multidão': combinando especialistas para errar menos",
            [
                (
                    "Extra Trees: ",
                    "Árvores extremamente aleatórias que reduzem variância e ruído nos picos.",
                ),
                (
                    "Ensemble Stacking Sensível à Hora: ",
                    "Meta-modelo aprende quanto confiar em cada base conforme o horário usando "
                    "predições out-of-fold (TimeSeriesSplit).",
                ),
                (
                    "Combinação Flexível: ",
                    "Permite incluir ou isolar redes neurais (include_neural) e o modelo "
                    "fundacional Timestral (include_timestral).",
                ),
            ],
        ),
        (
            "7. Fase 3: Redes Neurais Temporais (LSTM & TFT)",
            "Deep Learning sequencial hora a hora em PyTorch CPU",
            [
                (
                    "LSTM Temporal: ",
                    "Rede recorrente com memória de curto/longo prazo em janelas de até 24h–72h.",
                ),
                (
                    "Temporal Fusion Transformer (TFT): ",
                    "Seleção automática de variáveis + LSTM + Atenção Multi-Cabeça com "
                    "explicabilidade (XAI) dos sensores mais relevantes.",
                ),
                (
                    "Lição Científica: ",
                    "Com ~8.760 horas tabulares, Ensembles de árvores ainda superam redes neurais "
                    "treinadas do zero em acurácia e tempo.",
                ),
            ],
        ),
        (
            "8. Fase 4: Mistral Timestral (Foundation Model Zero-Shot)",
            "Deep Learning pré-treinado em bilhões de séries + Faixa de Incerteza P10–P90",
            [
                (
                    "O Que É o Timestral: ",
                    "Transformer fundacional open-weight da Mistral AI (família 5M/28M/123M/209M; "
                    "Timestral-5M Apache-2.0 local via config.json + model.safetensors).",
                ),
                (
                    "Zero-Shot com Covariáveis: ",
                    "Prevê 1h à frente sem treino local (0,5 ms de ajuste), usando contexto "
                    "recente e clima/hora — batendo Random Forest, LSTM e TFT em v1 → v2.",
                ),
                (
                    "Faixa P10–P90 (80% de Confiança): ",
                    "Além da mediana (P50), exibe limites inferior (P10) e superior (P90) no "
                    "gráfico para quantificar a incerteza da previsão horária.",
                ),
            ],
        ),
        (
            "9. Eficiência Energética & Critérios Oficiais Zenodo",
            "Equilíbrio entre Acurácia Preditiva, Tempo de Execução e Consumo (mWh)",
            [
                (
                    "3 Pilares da Competição: ",
                    "1) Acurácia (menor RMSE e MAE); 2) Desempenho computacional (ms); 3) "
                    "Eficiência energética da máquina durante treino e inferência (mWh).",
                ),
                (
                    "Critério Selecionável na Interface: ",
                    "O usuário alterna ao vivo entre Maior Acurácia (Menor RMSE/MAE) e Nota "
                    "Multi-Critério Oficial Zenodo (0–100).",
                ),
                (
                    "Explicabilidade (XAI) & Diagnóstico: ",
                    "Pesos do Ensemble, importância de variáveis do TFT e histórico versionado em "
                    "data/db/ (Schema 1.3.0).",
                ),
            ],
        ),
    ]


def _collect_scenario_bundles(
    base_dir: str, active_data: Dict[str, Any]
) -> List[Tuple[str, str, Dict[str, Any], str]]:
    """Carrega dados (via cache ou pipeline) e gera gráficos HD dos 3 cenários."""
    db_dir = os.path.join(base_dir, "data", "db")
    assets_dir = os.path.join(base_dir, "presentation", "assets")
    results_dir = os.path.join(base_dir, "results")
    os.makedirs(assets_dir, exist_ok=True)

    cfgs = ExperimentDatabase(db_dir).load_active_configs()
    active_sc = str(active_data.get("evaluation_scenario", "v1_internal_split"))
    titles = {
        "v1_internal_split": (
            "10. Resultados Reais (v1.0 80/20): Ranking por Maior Acurácia",
            "11. Gráfico Comparativo (v1.0 80/20): Contexto → Previsão 1h",
        ),
        "v1_to_v2": (
            "12. Resultados Reais (v1 → v2 · 40 Dias): Ranking por Maior Acurácia",
            "13. Gráfico Comparativo (v1 → v2): Contexto → Previsão 1h",
        ),
        "v1_v2_to_v4": (
            "14. Resultados Reais (v1+v2 → v4 Oficial): Ranking por Maior Acurácia",
            "15. Gráfico Comparativo (v1+v2 → v4 Oficial): Contexto → Previsão 1h",
        ),
    }

    bundles: List[Tuple[str, str, Dict[str, Any], str]] = []
    for sc in _SCENARIOS_ORDER:
        sc_cfgs = deepcopy(cfgs)
        for k in MODEL_KEYS:
            sc_cfgs[k]["split"]["evaluation_scenario"] = sc
        resolved = {k: sanitize_model_config(k, sc_cfgs.get(k)) for k in MODEL_KEYS}
        horizon_pref = int(resolved[MODEL_KEYS[0]]["split"].get("horizon_hours", 168))

        if sc == active_sc:
            sc_data = active_data
        else:
            pipe_cache = ZenodoPipeline(
                data_dir=os.path.join(base_dir, "data", "zenodo"),
                output_dir=db_dir,
                results_dir=assets_dir,
            )
            c_hash = pipe_cache._scenario_cache_hash(sc, resolved, horizon_pref)
            cache_file = os.path.join(db_dir, "_forecast_cache", f"{c_hash}.json")
            if os.path.exists(cache_file):
                with open(cache_file, "r", encoding="utf-8") as fh:
                    sc_data = json.load(fh)
            else:
                tmp_pipe = ZenodoPipeline(
                    data_dir=os.path.join(base_dir, "data", "zenodo"),
                    output_dir=os.path.join("/tmp", f"slides_{sc}"),
                    results_dir=assets_dir,
                )
                sc_data = tmp_pipe.run(model_configs=sc_cfgs, export_figure=False)

        exp_pipe = ZenodoPipeline(
            data_dir=os.path.join(base_dir, "data", "zenodo"),
            output_dir=db_dir,
            results_dir=assets_dir,
        )
        exp_pipe._export_figure(sc_data)
        src_png = os.path.join(assets_dir, "zenodo_forecast.png")
        dst_png = os.path.join(assets_dir, f"chart_{sc}.png")
        os.replace(src_png, dst_png)
        if sc == active_sc:
            ZenodoPipeline(
                data_dir=os.path.join(base_dir, "data", "zenodo"),
                output_dir=db_dir,
                results_dir=results_dir,
            )._export_figure(sc_data)

        tbl_t, ch_t = titles[sc]
        bundles.append((tbl_t, ch_t, sc_data, dst_png))
    return bundles


def _export_diagnostics_chart(base_dir: str, data: Dict[str, Any]) -> str:
    """Exporta gráfico HD lado a lado: Treino vs. Teste (RMSE) e Erro por Turno (MAE)."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    assets_dir = os.path.join(base_dir, "presentation", "assets")
    os.makedirs(assets_dir, exist_ok=True)
    out_png = os.path.join(assets_dir, "diagnostico_xai.png")

    ranked = _ranked_accuracy_items(data)
    fig = Figure(figsize=(14, 5.6))
    FigureCanvasAgg(fig)
    ax1, ax2 = fig.subplots(1, 2)

    names = [info["name"].split(" (")[0] for _, info in ranked]
    tr_vals = [float(info.get("train_metrics", {}).get("rmse", 0.0)) for _, info in ranked]
    te_vals = [float(info.get("metrics", {}).get("rmse", 0.0)) for _, info in ranked]
    x_pos = list(range(len(names)))
    w = 0.38
    ax1.bar([x - w / 2 for x in x_pos], tr_vals, width=w, label="Treino (Passado)", color="#10B981")
    ax1.bar([x + w / 2 for x in x_pos], te_vals, width=w, label="Teste (Novo)", color="#0284C7")
    ax1.set_xticks(x_pos)
    ax1.set_xticklabels(names, rotation=22, ha="right", fontsize=8.5)
    ax1.set_ylabel("RMSE (W)", fontsize=10)
    ax1.set_title("Treino vs. Teste — RMSE (Menor = Melhor)", fontsize=11.5, fontweight="bold")
    ax1.grid(True, axis="y", linestyle="--", alpha=0.4)
    ax1.legend(fontsize=9)

    periods = ["Madrugada (00h–05h)", "Manhã (06h–11h)", "Tarde (12h–17h)", "Noite (18h–23h)"]
    short_p = ["Madrugada", "Manhã", "Tarde", "Noite"]
    top_sel = [ranked[0]] + [item for item in ranked if item[0] == "Timestral_Foundation"]
    if len(ranked) > 1 and ranked[1][0] != "Timestral_Foundation":
        top_sel.append(ranked[1])
    colors = [_BLUE_HEX, _AMBER_HEX, _GREEN_HEX]
    px = list(range(len(periods)))
    bw = 0.25
    for idx, (_mk, info) in enumerate(top_sel[:3]):
        by_p = {
            row["period"]: float(row["mae_w"])
            for row in info.get("error_diagnostics", {}).get("period_breakdown", [])
        }
        vals = [by_p.get(p, 0.0) for p in periods]
        offset = (idx - (len(top_sel[:3]) - 1) / 2.0) * bw
        ax2.bar(
            [x + offset for x in px],
            vals,
            width=bw,
            label=info["name"].split(" (")[0],
            color=colors[idx % 3],
        )
    ax2.set_xticks(px)
    ax2.set_xticklabels(short_p, fontsize=9.5)
    ax2.set_ylabel("MAE (W)", fontsize=10)
    ax2.set_title(
        "Erro por Turno do Dia — MAE (Campeão vs. Timestral)", fontsize=11.5, fontweight="bold"
    )
    ax2.grid(True, axis="y", linestyle="--", alpha=0.4)
    ax2.legend(fontsize=8.5)

    fig.tight_layout()
    fig.savefig(out_png, dpi=350, bbox_inches="tight")
    return out_png


def build_presentation(base_dir: str) -> str:
    """Constrói apresentação oficial UFAM/PPGEE (PPTX e PDF) alinhada ao projeto."""
    json_path = os.path.join(base_dir, "data", "db", "zenodo_forecast_results.json")
    with open(json_path, "r", encoding="utf-8") as file:
        data: Dict[str, Any] = json.load(file)

    slides_content = _build_slides_content(data)
    scenario_bundles = _collect_scenario_bundles(base_dir, data)
    diag_img = _export_diagnostics_chart(base_dir, data)
    conclusion_points: List[Tuple[str, str]] = [
        (
            "Impacto em Mercados de Energia: ",
            "Previsão horária (1h) de power (W) com faixa P10–P90 apoia eficiência energética "
            "predial, planejamento de demanda e escolha sustentável de modelos (menor mWh).",
        ),
        (
            "Engenharia de Software & Qualidade: ",
            "Arquitetura SOLID em camadas, Flake8 + Sonar Check com 0 warnings, Black/isort e "
            "36 testes automatizados 100% aprovados.",
        ),
        ("Aplicação Web Online: ", "https://energy-demand-forecast-ufam.streamlit.app/"),
        ("Repositório GitHub: ", "https://github.com/AldairAzevedo/energy-demand-forecast"),
    ]

    logo_path = os.path.join(base_dir, "presentation", "assets", "brasao_ufam.jpg")
    total_slides = 1 + len(slides_content) + len(scenario_bundles) * 2 + 2
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    cover = _build_cover(prs, logo_path=logo_path)
    _set_notes(
        cover,
        "Apresentação oficial da disciplina PGENE585 (PPGEE/UFAM). "
        "Objetivo: previsão horária (1h) de consumo elétrico no desafio Zenodo 2025.",
    )
    for idx, (title, subtitle, points) in enumerate(slides_content, start=2):
        sl = _add_text_slide(prs, title, subtitle, points, idx, total_slides, logo_path=logo_path)
        _set_notes(sl, f"{title} — {subtitle}. Destacar os pontos-chave sem jargões.")

    cur_num = len(slides_content) + 2
    for tbl_t, ch_t, sc_data, sc_img in scenario_bundles:
        s_tbl = _build_benchmark_slide(
            prs, sc_data, cur_num, total_slides, logo_path=logo_path, title_text=tbl_t
        )
        _set_notes(s_tbl, f"{tbl_t}: {_accuracy_subtitle(sc_data)}.")
        s_ch = _build_chart_slide(
            prs, sc_img, cur_num + 1, total_slides, logo_path=logo_path, title_text=ch_t
        )
        _set_notes(
            s_ch,
            "Apontar o Ponto de Corte (linha vermelha), a aderência do 1º colocado, "
            "a faixa P10–P90 do Timestral e a relação direta da temperatura (°C) com os picos.",
        )
        cur_num += 2

    s_diag = _build_chart_slide(
        prs,
        diag_img,
        cur_num,
        total_slides,
        logo_path=logo_path,
        title_text=_DIAG_TITLE,
        subtitle_text=_DIAG_SUBTITLE,
    )
    _set_notes(
        s_diag,
        "À esquerda, comparar barra verde (treino) e azul (teste) para checar overfitting. "
        "À direita, mostrar que a madrugada tem menor erro e manhã/tarde concentram os picos.",
    )

    s_end = _add_text_slide(
        prs,
        _CONCLUSION_TITLE,
        "Entrega oficial PGENE585 — PPGEE / UFAM (auditável e reprodutível)",
        conclusion_points,
        total_slides,
        total_slides,
        logo_path=logo_path,
    )
    _set_notes(s_end, "Fechar destacando qualidade de software (36 testes, Sonar 0) e link online.")

    out_pptx = os.path.join(base_dir, "presentation", "slides_apresentacao.pptx")
    prs.save(out_pptx)

    out_pdf = os.path.join(base_dir, "presentation", "slides_apresentacao.pdf")
    _export_matching_pdf(
        out_pdf,
        slides_content,
        scenario_bundles,
        diag_img,
        (
            _CONCLUSION_TITLE,
            "Entrega oficial PGENE585 — PPGEE / UFAM (auditável e reprodutível)",
            conclusion_points,
        ),
        logo_path=logo_path,
    )
    return out_pptx


if __name__ == "__main__":
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    print(f"Apresentação atualizada: {build_presentation(root)}")
