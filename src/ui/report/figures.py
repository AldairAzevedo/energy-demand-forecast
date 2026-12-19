"""Figuras do relatório, desenhadas no tamanho em que aparecem na página A4."""

from io import BytesIO
from typing import Any, Dict, List, Mapping, Sequence, Tuple

from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter

from src.core.parameter_schema import MODEL_PRED_FIELDS, MODEL_VISUAL_STYLES
from src.pipelines.report_data import DatasetProfile, ScenarioResult
from src.ui.report.theme import AMBER, BLUE, BORDER, DARK, GREEN, MUTED, number

_DPI = 300
_WIDTH_IN = 6.3
_FONT_SIZE = 8.5
_CUTOFF_COLOR = "#DC2626"
_SERIES_COLORS = (BLUE, AMBER, GREEN)
_TIMESTRAL = "Timestral_Foundation"
_LABEL_BELOW = "LSTM_Temporal"


def short_name(model_key: str) -> str:
    """Nome curto do modelo, igual ao do aplicativo."""
    return MODEL_VISUAL_STYLES[model_key]["short"]


def _canvas(height: float, rows: int = 1, **grid: Any) -> Tuple[Figure, Sequence[Axes]]:
    figure = Figure(figsize=(_WIDTH_IN, height), dpi=_DPI)
    FigureCanvasAgg(figure)
    axes = list(figure.subplots(rows, 1, squeeze=False, **grid)[:, 0])
    for axis in axes:
        axis.grid(True, color=BORDER, linewidth=0.5, alpha=0.7)
        axis.set_axisbelow(True)
        axis.spines[["top", "right"]].set_visible(False)
        axis.spines[["left", "bottom"]].set_color(BORDER)
        axis.tick_params(labelsize=_FONT_SIZE, colors=DARK, length=2)
    return figure, axes


def _label(axis: Axes, x_label: str, y_label: str) -> None:
    axis.set_xlabel(x_label, fontsize=_FONT_SIZE, color=DARK)
    axis.set_ylabel(y_label, fontsize=_FONT_SIZE, color=DARK)


def _thousands(axis: Axes) -> None:
    axis.yaxis.set_major_formatter(FuncFormatter(lambda value, _: number(value, 0)))


def _legend(axis: Axes, columns: int) -> None:
    axis.legend(
        loc="lower center",
        bbox_to_anchor=(0.5, 1.0),
        ncol=columns,
        frameon=False,
        fontsize=_FONT_SIZE,
        columnspacing=1.2,
        handlelength=1.6,
    )


def _to_png(figure: Figure) -> BytesIO:
    figure.tight_layout()
    stream = BytesIO()
    figure.savefig(stream, format="png", dpi=_DPI)
    stream.seek(0)
    return stream


def _column(rows: Sequence[Mapping[str, Any]], field: str) -> List[float]:
    return [float(row[field]) for row in rows]


def daily_profile(profiles: Mapping[str, DatasetProfile], labels: Mapping[str, str]) -> BytesIO:
    """Consumo médio por hora do dia em cada base."""
    figure, (axis,) = _canvas(2.7)
    for (tag, profile), color, marker in zip(profiles.items(), _SERIES_COLORS, "os^"):
        hours = sorted(profile.hourly_mean_w)
        axis.plot(
            hours,
            [profile.hourly_mean_w[hour] for hour in hours],
            color=color,
            marker=marker,
            markersize=3,
            linewidth=1.5,
            label=labels[tag],
        )
    axis.set_xticks(range(0, 24, 3))
    axis.set_ylim(bottom=0)
    _thousands(axis)
    _label(axis, "Hora do dia", "Potência média (W)")
    _legend(axis, 3)
    return _to_png(figure)


def forecast_curve(result: ScenarioResult) -> BytesIO:
    """Consumo real, modelo de menor RMSE e faixa do Timestral em torno do corte."""
    context = result.payload["context_sample"]
    rows = result.payload["recent_predictions_sample"]
    everything = [*context, *rows]
    figure, (axis, temperature) = _canvas(
        3.6, rows=2, sharex=True, gridspec_kw={"height_ratios": [4, 1]}
    )
    _plot_power(axis, context, rows, result.ranking()[0][0])
    temperature.plot(
        _column(everything, "hour"), _column(everything, "temp_c"), color=GREEN, linewidth=1.1
    )
    for panel in (axis, temperature):
        panel.axvline(0.5, color=_CUTOFF_COLOR, linestyle="--", linewidth=1)
    temperature.set_xticks(range(-24 * (len(context) // 24), len(rows) + 1, 24))
    _thousands(axis)
    _label(axis, "", "Potência (W)")
    _label(temperature, "Horas a partir do ponto de corte", "Temp. (°C)")
    _legend(axis, 5)
    figure.align_ylabels()
    return _to_png(figure)


def _plot_power(
    axis: Axes,
    context: Sequence[Mapping[str, Any]],
    rows: Sequence[Mapping[str, Any]],
    best_key: str,
) -> None:
    hours = _column(rows, "hour")
    axis.plot(
        _column(context, "hour"),
        _column(context, "real_power_w"),
        color=MUTED,
        linewidth=1.1,
        label="Antes do corte",
    )
    axis.plot(hours, _column(rows, "real_power_w"), color=DARK, linewidth=1.5, label="Real")
    for key, color in ((best_key, BLUE), (_TIMESTRAL, AMBER)):
        values = _column(rows, MODEL_PRED_FIELDS[key])
        axis.plot(hours, values, color=color, linewidth=1.1, label=short_name(key))
    axis.fill_between(
        hours,
        _column(rows, "pred_timestral_p10_w"),
        _column(rows, "pred_timestral_p90_w"),
        color=AMBER,
        alpha=0.25,
        linewidth=0,
        label="P10–P90",
    )


def train_test_bars(models: Sequence[Tuple[str, Dict[str, Any]]]) -> BytesIO:
    """RMSE de treino e de teste de cada modelo."""
    figure, (axis,) = _canvas(2.8)
    positions = range(len(models))
    for offset, field, label, color in (
        (-0.2, "train_metrics", "Treino", GREEN),
        (0.2, "metrics", "Teste", BLUE),
    ):
        values = [info[field]["rmse"] for _, info in models]
        axis.bar([x + offset for x in positions], values, 0.38, color=color, label=label)
    axis.set_xticks(list(positions), [_stacked_name(key) for key, _ in models])
    axis.tick_params(axis="x", labelsize=7.5)
    _label(axis, "", "RMSE (W)")
    _legend(axis, 2)
    return _to_png(figure)


def _stacked_name(model_key: str) -> str:
    return short_name(model_key).replace(" ", "\n").replace("HistGradient", "HistGradient\n")


def period_bars(models: Sequence[Tuple[str, Dict[str, Any]]]) -> BytesIO:
    """MAE por turno do dia para três modelos."""
    figure, (axis,) = _canvas(2.6)
    width = 0.26
    names: List[str] = []
    for index, ((key, info), color) in enumerate(zip(models, _SERIES_COLORS)):
        periods = info["error_diagnostics"]["period_breakdown"]
        names = [row["period"].replace(" (", "\n(") for row in periods]
        offsets = [x + (index - 1) * width for x in range(len(periods))]
        axis.bar(offsets, _column(periods, "mae_w"), width, color=color, label=short_name(key))
    axis.set_xticks(range(len(names)), names)
    _label(axis, "", "MAE (W)")
    _legend(axis, 3)
    return _to_png(figure)


def accuracy_energy(result: ScenarioResult) -> BytesIO:
    """Relação entre RMSE de teste e energia computacional estimada."""
    figure, (axis,) = _canvas(2.9)
    for key, info in result.ranking():
        x_value, y_value = info["metrics"]["energy_mwh"], info["metrics"]["rmse"]
        axis.scatter(x_value, y_value, s=34, color=MODEL_VISUAL_STYLES[key]["color"], zorder=3)
        axis.annotate(
            short_name(key),
            (x_value, y_value),
            xytext=(0, -13 if key == _LABEL_BELOW else 6),
            textcoords="offset points",
            ha="center",
            fontsize=7.5,
            color=DARK,
        )
    axis.set_xscale("log")
    axis.xaxis.set_major_formatter(
        FuncFormatter(lambda value, _: number(value, 0 if value >= 1 else 2))
    )
    axis.margins(x=0.12, y=0.15)
    _label(axis, "Energia computacional estimada (mWh, escala logarítmica)", "RMSE de teste (W)")
    return _to_png(figure)
