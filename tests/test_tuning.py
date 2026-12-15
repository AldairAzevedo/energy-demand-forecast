"""Testes unitários e de integração para Engenharia de Domínio e Auto-Tuning Temporal."""

import numpy as np
import pandas as pd

from src.core.forecasting import resolve_effective_feature_config
from src.core.parameter_schema import MODEL_KEYS, get_default_all_configs
from src.core.tuning import compute_cv_folds, get_tuning_search_space, normalize_tuned_params
from src.pipelines.tuner import HyperparameterTuner
from src.pipelines.zenodo_pipeline import ZenodoPipeline


def test_tuning_domain_helpers() -> None:
    for key in ("Ridge_Linear", "Random_Forest", "Extra_Trees", "Hist_Gradient_Boosting"):
        space = get_tuning_search_space(key)
        assert len(space) > 0

    assert compute_cv_folds(20) == 2
    assert compute_cv_folds(200, max_splits=4) == 4
    assert normalize_tuned_params("Hist_Gradient_Boosting", {"max_depth": None})["max_depth"] == 0


def test_thermal_and_intraday_features_respect_v4_constraints() -> None:
    n_rows = 48
    hourly = pd.DataFrame(
        {
            "power (w)": np.linspace(500.0, 2500.0, n_rows),
            "temperature (ºc)": 20.0 + np.sin(np.arange(n_rows) / 4.0) * 5.0,
            "hour_of_day": np.arange(n_rows) % 24,
            "power_last_5min": np.linspace(520.0, 2520.0, n_rows),
            "power_intra_slope": np.full(n_rows, 20.0),
        }
    )
    col_map = {
        "power": "power (w)",
        "temp": "temperature (ºc)",
        "gen": None,
        "volt": None,
        "amp": None,
        "time": None,
    }
    pipe = ZenodoPipeline(data_dir="data/zenodo", output_dir="data/db", results_dir="results")

    base_feat = get_default_all_configs()["Ridge_Linear"]["features"]
    _, _, names_v1 = pipe._build_feature_matrix(hourly, col_map, base_feat)
    assert "temp_diff_1h" in names_v1
    assert "temp_roll_mean_6h" in names_v1
    assert "power_last_5min_lag_1" in names_v1
    assert "power_intra_slope_lag_1" in names_v1

    v4_feat = resolve_effective_feature_config("v1_v2_to_v4", base_feat)
    _, _, names_v4 = pipe._build_feature_matrix(hourly, col_map, v4_feat)
    assert "temp_diff_1h" in names_v4
    assert "power_last_5min_lag_1" not in names_v4


def test_hyperparameter_tuner_runs_on_v1_internal(tmp_path) -> None:
    pipe = ZenodoPipeline(
        data_dir="data/zenodo",
        output_dir=str(tmp_path / "db"),
        results_dir=str(tmp_path / "results"),
    )
    tuner = HyperparameterTuner(pipe)
    configs = get_default_all_configs()
    res = tuner.tune_all(configs, n_iter=2, max_splits=2)

    assert res["scenario"] == "v1_internal_split"
    assert set(res["tuned_configs"].keys()) == set(MODEL_KEYS)
    for key in MODEL_KEYS:
        if key in res["summary"]:
            assert res["summary"][key]["cv_rmse_w"] > 0.0


def test_cycle_manager_exposes_zenodo_pipe_for_tuner(tmp_path) -> None:
    from src.pipelines.cycle_manager import CycleManager

    manager = CycleManager(str(tmp_path))
    tuner = HyperparameterTuner(manager.zenodo_pipe)
    assert tuner.pipeline is manager.zenodo_pipe
