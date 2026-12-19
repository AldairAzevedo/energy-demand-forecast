"""Reúne os resultados persistidos e as estatísticas dos dados usados no relatório."""

import os
from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

from src.core.diagnostics import rank_benchmarking_models
from src.core.forecasting import EVALUATION_SCENARIOS
from src.core.metrics import MetricsCalculator
from src.core.parameter_schema import MODEL_KEYS, sanitize_model_config
from src.pipelines.dataset_loader import load_hourly_series, load_v4_days
from src.pipelines.zenodo_pipeline import ZenodoPipeline
from src.utils.experiment_db import ExperimentDatabase
from src.utils.json_io import load_json

RankedModels = List[Tuple[str, Dict[str, Any]]]
_SCENARIO_DATASET = {"v1_internal_split": "v1", "v1_to_v2": "v2", "v1_v2_to_v4": "v4"}


@dataclass(frozen=True)
class DatasetProfile:
    """Resumo estatístico de uma base horária."""

    hours: int
    raw_samples: int
    mean_w: float
    std_w: float
    max_w: float
    temp_min_c: float
    temp_max_c: float
    hourly_mean_w: Dict[int, float]


@dataclass(frozen=True)
class ScenarioResult:
    """Resultado persistido de um cenário e o erro da persistência no mesmo teste."""

    payload: Dict[str, Any]
    persistence: Dict[str, float]

    @property
    def models(self) -> Dict[str, Dict[str, Any]]:
        """Resultados por modelo."""
        return self.payload["models_benchmarking"]

    def ranking(self, criterion: str = "accuracy_first") -> RankedModels:
        """Modelos do melhor ao pior pelo critério informado."""
        return rank_benchmarking_models(self.models, criterion)

    def metric(self, model_key: str, name: str) -> float:
        """Métrica de teste de um modelo."""
        return float(self.models[model_key]["metrics"][name])

    def band_coverage(self) -> float:
        """Fração das horas exibidas em que o consumo real caiu na faixa P10–P90."""
        rows = self.payload["recent_predictions_sample"]
        inside = [
            row["pred_timestral_p10_w"] <= row["real_power_w"] <= row["pred_timestral_p90_w"]
            for row in rows
        ]
        return float(np.mean(inside))


@dataclass(frozen=True)
class ReportData:
    """Tudo o que o relatório apresenta."""

    profiles: Dict[str, DatasetProfile]
    scenarios: Dict[str, ScenarioResult]


def persistence_metrics(series: np.ndarray, test_samples: int) -> Dict[str, float]:
    """Erro da previsão ingênua que repete a hora anterior nas últimas horas da série."""
    if not 0 < test_samples < len(series):
        raise ValueError("O teste precisa ser menor que a série e não vazio.")
    observed = series[-test_samples:]
    repeated = series[-test_samples - 1 : -1]
    return {
        "rmse": MetricsCalculator.rmse(observed, repeated),
        "mae": MetricsCalculator.mae(observed, repeated),
        "r2": MetricsCalculator.r2_score(observed, repeated),
    }


def build_profile(
    hourly: pd.DataFrame, power_col: str, temp_col: str, raw_samples: int
) -> DatasetProfile:
    """Calcula o resumo estatístico de uma base horária."""
    power, temperature = hourly[power_col], hourly[temp_col]
    by_hour = power.groupby(hourly["hour_of_day"].astype(int)).mean()
    return DatasetProfile(
        hours=len(hourly),
        raw_samples=raw_samples,
        mean_w=float(power.mean()),
        std_w=float(power.std()),
        max_w=float(power.max()),
        temp_min_c=float(temperature.min()),
        temp_max_c=float(temperature.max()),
        hourly_mean_w={int(hour): float(value) for hour, value in by_hour.items()},
    )


def _load_payload(pipeline: ZenodoPipeline, scenario: str) -> Dict[str, Any]:
    """Lê o resultado do cenário com as configurações ativas, sem treinar novamente."""
    configs = deepcopy(ExperimentDatabase(pipeline.output_dir).load_active_configs())
    for key in MODEL_KEYS:
        configs[key]["split"]["evaluation_scenario"] = scenario
    resolved = {key: sanitize_model_config(key, configs[key]) for key in MODEL_KEYS}
    horizon = int(resolved[MODEL_KEYS[0]]["split"]["horizon_hours"])
    cache_hash = pipeline._scenario_cache_hash(scenario, resolved, horizon)
    path = os.path.join(pipeline.output_dir, "_forecast_cache", f"{cache_hash}.json")
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"Sem resultado salvo para o cenário {scenario} com as configurações ativas. "
            "Execute-o no aplicativo antes de gerar o relatório."
        )
    return load_json(path)


def load_report_data(base_dir: str) -> ReportData:
    """Carrega as três bases e os resultados persistidos dos três cenários."""
    data_dir = os.path.join(base_dir, "data", "zenodo")
    pipeline = ZenodoPipeline(
        data_dir, os.path.join(base_dir, "data", "db"), os.path.join(base_dir, "results")
    )
    tables = {
        "v1": load_hourly_series(pipeline.main_file, "v1"),
        "v2": load_hourly_series(pipeline.v2_file, "v2"),
        "v4": load_v4_days(data_dir),
    }
    profiles = {
        tag: build_profile(hourly, str(columns["power"]), str(columns["temp"]), samples)
        for tag, (hourly, columns, samples) in tables.items()
    }
    scenarios = {}
    for scenario in EVALUATION_SCENARIOS:
        payload = _load_payload(pipeline, scenario)
        hourly, columns, _ = tables[_SCENARIO_DATASET[scenario]]
        series = hourly[str(columns["power"])].to_numpy(dtype=float)
        scenarios[scenario] = ScenarioResult(
            payload, persistence_metrics(series, int(payload["test_samples"]))
        )
    return ReportData(profiles, scenarios)
