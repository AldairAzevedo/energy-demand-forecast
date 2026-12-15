"""Testes unitários e de integração para TemporalEnsembleRegressor e ExtraTrees."""

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.tree import DecisionTreeRegressor

from src.core.ensemble import TemporalEnsembleRegressor
from src.core.parameter_schema import MODEL_KEYS, get_default_all_configs, sanitize_model_config
from src.pipelines.zenodo_pipeline import ZenodoPipeline


def test_ensemble_weighted_blend_and_context_stacking() -> None:
    rng = np.random.default_rng(42)
    n_samples = 120
    hours = np.arange(n_samples) % 24
    x_mat = np.column_stack(
        [
            np.sin(2.0 * np.pi * hours / 24.0),
            np.cos(2.0 * np.pi * hours / 24.0),
            rng.normal(25.0, 3.0, size=n_samples),
        ]
    )
    y_arr = np.clip(1200.0 + 400.0 * x_mat[:, 0] + 20.0 * x_mat[:, 2], 0.0, None)

    factories = {
        "Ridge": lambda: Ridge(alpha=1.0),
        "Tree": lambda: DecisionTreeRegressor(max_depth=4, random_state=42),
    }

    blend = TemporalEnsembleRegressor(
        base_factories=factories, strategy="weighted_blend", cv_splits=3
    )
    blend.fit(x_mat[:90], y_arr[:90])
    weights = blend.get_model_weights()
    assert abs(sum(weights.values()) - 1.0) < 1e-3
    assert all(w >= 0.0 for w in weights.values())
    preds_blend = blend.predict(x_mat[90:])
    assert len(preds_blend) == 30
    assert np.all(preds_blend >= 0.0)

    stack = TemporalEnsembleRegressor(
        base_factories=factories,
        strategy="context_stacking",
        meta_alpha=1.0,
        cv_splits=3,
        context_col_indices=(0, 1),
    )
    stack.fit(x_mat[:90], y_arr[:90])
    preds_stack = stack.predict(x_mat[90:])
    assert len(preds_stack) == 30
    assert np.all(preds_stack >= 0.0)


def test_pipeline_runs_extra_trees_and_ensemble(tmp_path) -> None:
    pipe = ZenodoPipeline(
        data_dir="data/zenodo",
        output_dir=str(tmp_path / "db"),
        results_dir=str(tmp_path / "results"),
    )
    cfgs = get_default_all_configs()
    res = pipe.run(model_configs=cfgs, export_figure=False)
    for key in MODEL_KEYS:
        assert key in res["models_benchmarking"]
    assert "ensemble_weights" in res["models_benchmarking"]["Ensemble_Stacking"]


def test_ensemble_include_neural_option() -> None:
    cfg = sanitize_model_config("Ensemble_Stacking", {"hyperparameters": {"include_neural": True}})
    assert cfg["hyperparameters"]["include_neural"] is True
    est = ZenodoPipeline._build_estimator(
        "Ensemble_Stacking",
        cfg,
        feature_names=["hour_sin", "hour_cos"],
        all_configs=get_default_all_configs(),
    )
    assert "LSTM_Temporal" in est.base_keys
    assert "TFT_Temporal" in est.base_keys


def test_ensemble_include_timestral_option() -> None:
    cfg = sanitize_model_config(
        "Ensemble_Stacking", {"hyperparameters": {"include_timestral": True}}
    )
    assert cfg["hyperparameters"]["include_timestral"] is True
    est = ZenodoPipeline._build_estimator(
        "Ensemble_Stacking",
        cfg,
        feature_names=["hour_sin", "hour_cos"],
        all_configs=get_default_all_configs(),
    )
    assert "Timestral_Foundation" in est.base_keys
