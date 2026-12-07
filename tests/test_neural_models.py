"""Testes unitários e de integração para LSTM_Temporal, TFT_Temporal e janelas causais."""

import numpy as np

from src.core.sequence_builder import (
    TemporalScaler,
    build_causal_sequences,
    build_test_sequences_with_context,
    resolve_effective_seq_len,
)
from src.pipelines.neural_models import SequenceNeuralRegressor


def test_sequence_builder_and_scaler_causality() -> None:
    x_tr = np.arange(60, dtype=np.float32).reshape(20, 3)
    y_tr = np.linspace(500.0, 1500.0, 20, dtype=np.float32)

    scaler = TemporalScaler().fit(x_tr, y_tr)
    x_scaled = scaler.transform_x(x_tr)
    seq = build_causal_sequences(x_scaled, seq_len=6)
    assert seq.shape == (20, 6, 3)

    x_te = np.arange(30, dtype=np.float32).reshape(10, 3)
    seq_te = build_test_sequences_with_context(x_tr, x_te, seq_len=6)
    assert seq_te.shape == (10, 6, 3)
    assert np.allclose(seq_te[0, :-1], x_tr[-5:])
    assert np.allclose(seq_te[0, -1], x_te[0])

    assert resolve_effective_seq_len("v1_v2_to_v4", 48) == 24
    assert resolve_effective_seq_len("v1_internal_split", 48) == 48


def test_lstm_and_tft_fit_predict_and_xai() -> None:
    rng = np.random.default_rng(7)
    n_rows = 80
    hours = np.arange(n_rows) % 24
    x_mat = np.column_stack(
        [
            np.sin(2.0 * np.pi * hours / 24.0),
            np.cos(2.0 * np.pi * hours / 24.0),
            rng.normal(24.0, 2.0, size=n_rows),
            rng.normal(1000.0, 150.0, size=n_rows),
        ]
    ).astype(np.float32)
    y_arr = np.clip(1200.0 + 350.0 * x_mat[:, 0] + 0.2 * x_mat[:, 3], 0.0, None)

    lstm = SequenceNeuralRegressor(
        arch="LSTM_Temporal", seq_len=12, hidden_size=24, epochs=6, batch_size=32, random_state=42
    )
    lstm.fit(x_mat[:60], y_arr[:60])
    preds_lstm = lstm.predict_with_context(x_mat[:60], x_mat[60:])
    assert preds_lstm.shape == (20,)
    assert np.all(preds_lstm >= 0.0)

    tft = SequenceNeuralRegressor(
        arch="TFT_Temporal",
        seq_len=12,
        hidden_size=24,
        num_heads=4,
        epochs=6,
        batch_size=32,
        random_state=42,
    )
    tft.fit(x_mat[:60], y_arr[:60])
    preds_tft = tft.predict_with_context(x_mat[:60], x_mat[60:])
    assert preds_tft.shape == (20,)
    assert np.all(preds_tft >= 0.0)

    xai = tft.get_xai_summary(["hour_sin", "hour_cos", "temp_c", "power_lag_1"])
    assert "top_features" in xai
    assert len(xai["top_features"]) == 4
    assert "recent_attention_tail" in xai
