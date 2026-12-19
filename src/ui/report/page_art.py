"""Fundos gráficos das páginas do relatório (capa e faixa do cabeçalho)."""

from io import BytesIO
from pathlib import Path

from matplotlib import image as mpl_image
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import FancyBboxPatch, Rectangle

from src.ui.report.theme import AMBER, GREEN, NAVY, WHITE

BAND_HEIGHT_CM = 1.15
_PAGE_WIDTH_CM = 21.0
_PAGE_HEIGHT_CM = 29.7
_ACCENT_HEIGHT_CM = 0.12
_CM_PER_INCH = 2.54
_DPI = 200


def _canvas(height_cm: float) -> Figure:
    """Figura sem margens, com coordenadas em centímetros."""
    figure = Figure(figsize=(_PAGE_WIDTH_CM / _CM_PER_INCH, height_cm / _CM_PER_INCH), dpi=_DPI)
    figure.patch.set_facecolor(NAVY)
    FigureCanvasAgg(figure)
    axes = figure.add_axes((0, 0, 1, 1))
    axes.set_xlim(0, _PAGE_WIDTH_CM)
    axes.set_ylim(0, height_cm)
    axes.axis("off")
    return figure


def _to_png(figure: Figure) -> BytesIO:
    stream = BytesIO()
    figure.savefig(stream, format="png", dpi=_DPI, facecolor=figure.get_facecolor())
    stream.seek(0)
    return stream


def cover_background(crest: Path) -> BytesIO:
    """Capa azul-marinho com faixas laterais verde e âmbar e o brasão da UFAM."""
    figure = _canvas(_PAGE_HEIGHT_CM)
    axes = figure.axes[0]
    axes.add_patch(Rectangle((0, 0), 0.7, _PAGE_HEIGHT_CM, color=GREEN, linewidth=0))
    axes.add_patch(Rectangle((0.7, 0), 0.2, _PAGE_HEIGHT_CM, color=AMBER, linewidth=0))
    axes.add_patch(
        FancyBboxPatch(
            (3.2, 23.2),
            3.8,
            3.8,
            boxstyle="round,pad=0.2,rounding_size=0.3",
            facecolor=WHITE,
            edgecolor=AMBER,
            linewidth=2,
        )
    )
    axes.imshow(mpl_image.imread(crest), extent=(3.3, 6.9, 23.3, 26.9), zorder=3)
    axes.set_xlim(0, _PAGE_WIDTH_CM)
    axes.set_ylim(0, _PAGE_HEIGHT_CM)
    return _to_png(figure)


def header_band() -> BytesIO:
    """Faixa azul-marinho com filete verde para o topo das páginas."""
    figure = _canvas(BAND_HEIGHT_CM)
    figure.axes[0].add_patch(
        Rectangle((0, 0), _PAGE_WIDTH_CM, _ACCENT_HEIGHT_CM, color=GREEN, linewidth=0)
    )
    return _to_png(figure)
