"""Testes do relatório acadêmico: dados, formatação, documento e downloads."""

from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest
from docx import Document
from matplotlib.figure import Figure

from src.pipelines.report_data import ReportData, ScenarioResult, build_profile, persistence_metrics
from src.ui import app
from src.ui.report.docx_builder import ReportBuilder
from src.ui.report.equations import ACCURACY_METRICS
from src.ui.report.results import SCENARIO_NAMES, check_narrative
from src.ui.report.theme import number, percent

ROOT = Path(__file__).resolve().parents[1]
REPORT_FILES = {f"{app._REPORT_NAME}.pdf": b"%PDF", f"{app._REPORT_NAME}.docx": b"PK"}


def test_numbers_use_brazilian_format():
    """Milhar com ponto, decimal com vírgula e nenhum zero negativo."""
    assert number(1234.56) == "1.234,6"
    assert number(-0.01) == "0,0"
    assert percent(0.9435) == "94,3%"


def test_persistence_repeats_previous_hour():
    """Em uma rampa de 10 W por hora, a persistência erra exatamente 10 W."""
    metrics = persistence_metrics(np.arange(0.0, 100.0, 10.0), 4)
    assert metrics["rmse"] == pytest.approx(10.0)
    assert metrics["mae"] == pytest.approx(10.0)


@pytest.mark.parametrize("test_samples", [0, 3])
def test_persistence_rejects_invalid_test_size(test_samples):
    """O teste precisa de ao menos uma hora anterior conhecida."""
    with pytest.raises(ValueError):
        persistence_metrics(np.ones(3), test_samples)


def test_profile_averages_each_hour_of_day():
    """O perfil agrupa a potência pela hora do dia."""
    hourly = pd.DataFrame({"p": [10.0, 20.0, 30.0], "t": [5.0, 7.0, 9.0], "hour_of_day": [0, 1, 0]})
    profile = build_profile(hourly, "p", "t", 36)
    assert profile.hourly_mean_w == {0: 20.0, 1: 20.0}
    assert (profile.hours, profile.raw_samples, profile.temp_max_c) == (3, 36, 9.0)


def _scenario(ensemble_rmse: float) -> ScenarioResult:
    """Cenário mínimo em que só o RMSE do Ensemble varia."""
    models = {
        key: {
            "metrics": {"rmse": 100.0 + i, "mae": 50.0 + i, "r2": 0.9, "multi_criteria_score": 70}
        }
        for i, key in enumerate(app.MODEL_DESCRIPTIONS)
    }
    models["Ensemble_Stacking"]["metrics"]["rmse"] = ensemble_rmse
    models["Ensemble_Stacking"]["ensemble_weights"] = {key: 0.0 for key in models}
    band = {"real_power_w": 5.0, "pred_timestral_p10_w": 1.0, "pred_timestral_p90_w": 4.0}
    return ScenarioResult(
        {"models_benchmarking": models, "recent_predictions_sample": [band]}, {"rmse": 500.0}
    )


def test_narrative_check_reports_outdated_statement():
    """Resultados que contradizem o texto interrompem a geração."""
    data = ReportData({}, {key: _scenario(400.0) for key in SCENARIO_NAMES})
    with pytest.raises(ValueError, match="Ensemble com o menor RMSE"):
        check_narrative(data)


def test_builder_writes_contents_table_figure_and_equation(tmp_path):
    """O DOCX traz sumário preenchido, tabela, figura e equação numerados."""
    image = BytesIO()
    Figure(figsize=(1, 1)).savefig(image, format="png")
    image.seek(0)
    builder = ReportBuilder("Título", "Autor")
    builder.table_of_contents("SUMÁRIO", [(1, "1 DADOS", 3)])
    builder.heading("1 DADOS")
    builder.table("Resumo", ["A", "B"], [["x", "1"]], widths_cm=(8.0, 8.0))
    builder.figure("Curva", image, "Curva de teste")
    builder.equation(ACCURACY_METRICS[0])
    path = builder.save(tmp_path / "relatorio.docx")
    document = Document(str(path))
    text = "\n".join(paragraph.text for paragraph in document.paragraphs)
    assert "1 DADOS\t3" in text
    assert "Tabela 1 – Resumo" in text
    assert "Figura 1 – Curva" in text
    assert "(1)" in text
    assert document.tables[0].cell(1, 1).text == "1"


def test_app_offers_report_in_pdf_and_docx():
    """A Central de Downloads entrega os dois arquivos do relatório."""
    with patch.object(app, "st") as streamlit:
        streamlit.toggle.return_value = True
        app._render_sidebar_downloads(str(ROOT))
    offered = {
        call.kwargs["file_name"]: call.kwargs["data"]
        for call in streamlit.download_button.call_args_list
    }
    for name, signature in REPORT_FILES.items():
        assert offered[name].startswith(signature)
