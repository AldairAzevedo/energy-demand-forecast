"""Testes unitários e de integração para o modelo Mistral Timestral (Zero-Shot)."""

import numpy as np

from src.core.parameter_schema import sanitize_model_config
from src.pipelines.timestral_model import TimestralZeroShotRegressor


def test_timestral_config_sanitization() -> None:
    cfg = sanitize_model_config(
        "Timestral_Foundation",
        {"hyperparameters": {"model_id": "invalid/repo", "context_length": 9999}},
    )
    assert cfg["hyperparameters"]["model_id"] == "mistralai/Timestral-5M"
    assert cfg["hyperparameters"]["context_length"] == 512


def test_timestral_zero_shot_quantiles_and_covariates() -> None:
    rng = np.random.default_rng(123)
    n_train, n_test = 60, 12
    hours = np.arange(n_train + n_test) % 24
    x_all = np.column_stack(
        [
            np.sin(2.0 * np.pi * hours / 24.0),
            np.cos(2.0 * np.pi * hours / 24.0),
            24.0 + 4.0 * np.sin(2.0 * np.pi * hours / 24.0),
            rng.normal(1200.0, 100.0, size=n_train + n_test),
        ]
    ).astype(np.float32)
    y_all = np.clip(
        1400.0 + 350.0 * x_all[:, 0] + rng.normal(0, 40, size=n_train + n_test), 0, None
    )

    reg = TimestralZeroShotRegressor(
        model_id="mistralai/Timestral-5M",
        context_length=48,
        use_covariates=True,
        batch_size=8,
        feature_names=["hour_sin", "hour_cos", "temp_c", "power_lag_1"],
    )
    reg.fit(x_all[:n_train], y_all[:n_train])
    med, p10, p90 = reg.predict_series_with_quantiles(
        y_all[:n_train],
        y_all[n_train:],
        x_all[:n_train],
        x_all[n_train:],
    )

    assert med.shape == (n_test,)
    assert p10.shape == (n_test,)
    assert p90.shape == (n_test,)
    assert np.all(med >= 0.0)
    assert np.all(p10 <= med + 1e-3)
    assert np.all(med <= p90 + 1e-3)


def test_timestral_legend_order_follows_rank() -> None:
    from src.ui.charts import build_zenodo_chart

    payload = {
        "scenario_label": "Teste",
        "context_sample": [],
        "recent_predictions_sample": [
            {
                "hour": 0,
                "timestamp": "2024-01-01 00:00",
                "real_power_w": 1000.0,
                "pred_ensemble_w": 990.0,
                "pred_ridge_w": 1050.0,
                "pred_timestral_w": 1010.0,
                "pred_timestral_p10_w": 920.0,
                "pred_timestral_p90_w": 1100.0,
            }
        ],
        "models_benchmarking": {
            "Ensemble_Stacking": {"metrics": {"rmse": 10.0, "mae": 8.0, "r2": 0.99}},
            "Timestral_Foundation": {"metrics": {"rmse": 20.0, "mae": 15.0, "r2": 0.95}},
            "Ridge_Linear": {"metrics": {"rmse": 30.0, "mae": 25.0, "r2": 0.90}},
        },
    }
    fig = build_zenodo_chart(
        payload,
        visible_models={
            "Ensemble_Stacking": True,
            "Timestral_Foundation": True,
            "Ridge_Linear": True,
        },
    )
    legend_traces = sorted(
        [t for t in fig.data if t.showlegend is not False and t.legendrank is not None],
        key=lambda t: t.legendrank,
    )
    names = [t.name for t in legend_traces]
    ts_idx = next(i for i, n in enumerate(names) if "Timestral (Mistral)" in n)
    assert names[ts_idx + 1] == "Faixa P10–P90 (Timestral)"
    assert "1º Ensemble Stacking" in names[1]
    assert "3º Ridge Linear" in names[-1]


def test_default_visibility_marks_only_champion_and_timestral() -> None:
    from src.ui.app import compute_default_visibility

    ranked = [
        ("Ensemble_Stacking", {}),
        ("Extra_Trees", {}),
        ("Ridge_Linear", {}),
        ("Timestral_Foundation", {}),
        ("Random_Forest", {}),
    ]
    vis = compute_default_visibility(ranked)
    assert vis == {
        "Ensemble_Stacking": True,
        "Extra_Trees": False,
        "Ridge_Linear": False,
        "Timestral_Foundation": True,
        "Random_Forest": False,
    }


def test_model_descriptions_cover_all_model_keys() -> None:
    from src.core.parameter_schema import MODEL_KEYS
    from src.ui.app import MODEL_DESCRIPTIONS

    for key in MODEL_KEYS:
        assert key in MODEL_DESCRIPTIONS
        assert len(MODEL_DESCRIPTIONS[key]) > 20
