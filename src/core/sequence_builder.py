"""Construtor causal de janelas sequenciais 3D e normalizador sem vazamento."""

import numpy as np


class TemporalScaler:
    """Normalizador Z-score ajustado exclusivamente no conjunto de treino."""

    def __init__(self) -> None:
        self.x_mean: np.ndarray = np.array([], dtype=np.float32)
        self.x_std: np.ndarray = np.array([], dtype=np.float32)
        self.y_mean: float = 0.0
        self.y_std: float = 1.0

    def fit(self, x_train: np.ndarray, y_train: np.ndarray) -> "TemporalScaler":
        self.x_mean = np.mean(x_train, axis=0).astype(np.float32)
        raw_x_std = np.std(x_train, axis=0).astype(np.float32)
        self.x_std = np.where(raw_x_std < 1e-6, 1.0, raw_x_std)

        self.y_mean = float(np.mean(y_train)) if len(y_train) > 0 else 0.0
        raw_y_std = float(np.std(y_train)) if len(y_train) > 0 else 1.0
        self.y_std = raw_y_std if raw_y_std >= 1e-6 else 1.0
        return self

    def transform_x(self, x_mat: np.ndarray) -> np.ndarray:
        return ((x_mat.astype(np.float32) - self.x_mean) / self.x_std).astype(np.float32)

    def transform_y(self, y_arr: np.ndarray) -> np.ndarray:
        return ((y_arr.astype(np.float32) - self.y_mean) / self.y_std).astype(np.float32)

    def inverse_y(self, y_scaled: np.ndarray) -> np.ndarray:
        return (y_scaled.astype(np.float64) * self.y_std) + self.y_mean


def build_causal_sequences(x_mat: np.ndarray, seq_len: int) -> np.ndarray:
    """Constrói janelas 3D (N, seq_len, F) estritamente causais para cada passo t."""
    n_rows, n_feats = x_mat.shape
    win = max(1, int(seq_len))
    if n_rows == 0:
        return np.empty((0, win, n_feats), dtype=np.float32)

    pad_block = np.repeat(x_mat[:1], max(0, win - 1), axis=0)
    padded = np.vstack([pad_block, x_mat]).astype(np.float32)
    sequences = np.empty((n_rows, win, n_feats), dtype=np.float32)
    for idx in range(n_rows):
        sequences[idx] = padded[idx : idx + win]
    return sequences


def build_test_sequences_with_context(
    x_context: np.ndarray,
    x_test: np.ndarray,
    seq_len: int,
) -> np.ndarray:
    """Constrói janelas 3D para o teste usando o final do treino/warm-up como contexto."""
    win = max(1, int(seq_len))
    n_test = len(x_test)
    if n_test == 0:
        return np.empty((0, win, x_test.shape[1]), dtype=np.float32)

    tail_len = max(0, win - 1)
    ctx_tail = (
        x_context[-tail_len:]
        if len(x_context) > 0 and tail_len > 0
        else np.empty((0, x_test.shape[1]))
    )
    if len(ctx_tail) < tail_len:
        pad_n = tail_len - len(ctx_tail)
        seed_row = ctx_tail[:1] if len(ctx_tail) > 0 else x_test[:1]
        ctx_tail = np.vstack([np.repeat(seed_row, pad_n, axis=0), ctx_tail])

    combined = np.vstack([ctx_tail, x_test]).astype(np.float32)
    sequences = np.empty((n_test, win, x_test.shape[1]), dtype=np.float32)
    for idx in range(n_test):
        sequences[idx] = combined[idx : idx + win]
    return sequences


def resolve_effective_seq_len(scenario: str, requested_seq_len: int) -> int:
    """Limita a janela sequencial a <= 24h no cenário oficial v4."""
    seq_len = max(4, int(requested_seq_len))
    if scenario == "v1_v2_to_v4":
        return min(seq_len, 24)
    return min(seq_len, 72)
