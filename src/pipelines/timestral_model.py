"""Wrapper Zero-Shot do modelo fundacional Mistral Timestral com quantis P10/P50/P90."""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import requests

try:
    from timestral import TimestralForecaster

    TIMESTRAL_AVAILABLE = True
except ImportError:  # pragma: no cover
    TIMESTRAL_AVAILABLE = False
    TimestralForecaster = None  # type: ignore[assignment]

_MODEL_INSTANCE_CACHE: Dict[str, Any] = {}
_REQUIRED_FILES = ("config.json", "model.safetensors")
_EXOGENOUS_PREFIXES = ("hour_sin", "hour_cos", "hour_raw", "temp_", "gen_w")


def _default_models_root() -> str:
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "models"))


def resolve_timestral_local_dir(model_id: str, models_root: Optional[str] = None) -> str:
    """Garante checkpoint local (config.json + model.safetensors) evitando 429 do Hub API."""
    short_name = model_id.split("/")[-1]
    root = models_root or _default_models_root()
    local_dir = os.path.join(root, short_name)
    has_all = all(os.path.exists(os.path.join(local_dir, fn)) for fn in _REQUIRED_FILES)
    if has_all:
        return local_dir

    os.makedirs(local_dir, exist_ok=True)
    for filename in _REQUIRED_FILES:
        target_path = os.path.join(local_dir, filename)
        if os.path.exists(target_path):
            continue
        url = f"https://huggingface.co/{model_id}/resolve/main/{filename}"
        resp = requests.get(url, timeout=120)
        resp.raise_for_status()
        tmp_path = f"{target_path}.tmp"
        with open(tmp_path, "wb") as handle:
            handle.write(resp.content)
        os.replace(tmp_path, target_path)
    return local_dir


def load_timestral_forecaster(model_id: str, models_root: Optional[str] = None) -> Any:
    """Carrega TimestralForecaster em CPU com cache em memória."""
    if not TIMESTRAL_AVAILABLE:
        raise ImportError("Pacote 'timestral' não está instalado neste ambiente.")
    cache_key = f"{model_id}::{models_root or ''}"
    if cache_key in _MODEL_INSTANCE_CACHE:
        return _MODEL_INSTANCE_CACHE[cache_key]

    try:
        local_dir = resolve_timestral_local_dir(model_id, models_root=models_root)
        forecaster = TimestralForecaster.from_pretrained(local_dir, device="cpu")
    except OSError:
        forecaster = TimestralForecaster.from_pretrained(model_id, device="cpu")

    _MODEL_INSTANCE_CACHE[cache_key] = forecaster
    return forecaster


class TimestralZeroShotRegressor:
    """Adaptador Zero-Shot do Timestral para previsão horária 1h com quantis P10/P50/P90."""

    def __init__(
        self,
        model_id: str = "mistralai/Timestral-5M",
        context_length: int = 168,
        use_covariates: bool = True,
        batch_size: int = 64,
        feature_names: Optional[Sequence[str]] = None,
        models_root: Optional[str] = None,
    ) -> None:
        self.model_id = str(model_id)
        self.context_length = max(24, int(context_length))
        self.use_covariates = bool(use_covariates)
        self.batch_size = max(8, int(batch_size))
        self.feature_names = list(feature_names or [])
        self.models_root = models_root

        self.y_train_ref: np.ndarray = np.array([], dtype=np.float32)
        self.x_train_ref: np.ndarray = np.empty((0, 0), dtype=np.float32)
        self.last_p10_test: np.ndarray = np.array([], dtype=np.float64)
        self.last_p90_test: np.ndarray = np.array([], dtype=np.float64)

    def _exogenous_indices(self, n_features: int) -> List[int]:
        if not self.use_covariates or not self.feature_names:
            return []
        return [
            idx
            for idx, name in enumerate(self.feature_names[:n_features])
            if name.startswith(_EXOGENOUS_PREFIXES)
        ]

    def fit(self, x_train: np.ndarray, y_train: np.ndarray) -> "TimestralZeroShotRegressor":
        """Zero-shot: apenas registra o histórico causal de treino sem ajuste de pesos."""
        self.y_train_ref = np.asarray(y_train, dtype=np.float32)
        self.x_train_ref = np.asarray(x_train, dtype=np.float32)
        return self

    def _build_windows(
        self,
        y_history: np.ndarray,
        x_history: np.ndarray,
        target_indices: Sequence[int],
        exog_idx: List[int],
    ) -> Tuple[np.ndarray, Optional[np.ndarray]]:
        ctx_len = self.context_length
        n_targets = len(target_indices)
        ctx_mat = np.empty((n_targets, ctx_len), dtype=np.float32)
        cov_mat = (
            np.empty((n_targets, len(exog_idx), ctx_len + 1), dtype=np.float32)
            if exog_idx
            else None
        )

        for row_i, abs_t in enumerate(target_indices):
            start_t = abs_t - ctx_len
            if start_t >= 0:
                ctx_mat[row_i] = y_history[start_t:abs_t]
            else:
                avail = y_history[:abs_t]
                pad_n = ctx_len - len(avail)
                seed_v = avail[:1] if len(avail) > 0 else np.array([0.0], dtype=np.float32)
                ctx_mat[row_i] = np.concatenate([np.repeat(seed_v, pad_n), avail])

            if cov_mat is not None:
                cov_slice_end = abs_t + 1
                cov_start = cov_slice_end - (ctx_len + 1)
                if cov_start >= 0:
                    cov_mat[row_i] = x_history[cov_start:cov_slice_end, exog_idx].T
                else:
                    avail_x = x_history[:cov_slice_end, exog_idx]
                    pad_x = (ctx_len + 1) - len(avail_x)
                    seed_x = avail_x[:1]
                    padded_x = np.vstack([np.repeat(seed_x, pad_x, axis=0), avail_x])
                    cov_mat[row_i] = padded_x.T

        return ctx_mat, cov_mat

    def _run_batched_forecast(
        self,
        y_history: np.ndarray,
        x_history: np.ndarray,
        target_indices: Sequence[int],
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        if len(target_indices) == 0:
            empty = np.array([], dtype=np.float64)
            return empty, empty, empty

        forecaster = load_timestral_forecaster(self.model_id, models_root=self.models_root)
        exog_idx = self._exogenous_indices(x_history.shape[1] if x_history.ndim == 2 else 0)

        med_parts: List[np.ndarray] = []
        p10_parts: List[np.ndarray] = []
        p90_parts: List[np.ndarray] = []

        for start in range(0, len(target_indices), self.batch_size):
            batch_idx = target_indices[start : start + self.batch_size]
            ctx_mat, cov_mat = self._build_windows(y_history, x_history, batch_idx, exog_idx)
            forecast = forecaster.forecast(
                ctx_mat,
                prediction_length=1,
                known_covariates=cov_mat,
                symmetric_averaging=False,
                clip_nonnegative=True,
            )
            med_parts.append(np.asarray(forecast.median).reshape(-1))
            p10_parts.append(np.asarray(forecast.quantile(0.1)).reshape(-1))
            p90_parts.append(np.asarray(forecast.quantile(0.9)).reshape(-1))

        med = np.clip(np.concatenate(med_parts).astype(np.float64), 0.0, None)
        p10 = np.clip(np.concatenate(p10_parts).astype(np.float64), 0.0, None)
        p90 = np.clip(np.concatenate(p90_parts).astype(np.float64), 0.0, None)
        return med, p10, p90

    def _reconstruct_causal_y(self, x_mat: np.ndarray) -> np.ndarray:
        """Reconstrói série causal y para val/test via power_lag_1 quando disponível."""
        n_rows = len(x_mat)
        if "power_lag_1" in self.feature_names:
            lag1_idx = self.feature_names.index("power_lag_1")
            if n_rows > 1:
                shifted = np.append(x_mat[1:, lag1_idx], x_mat[-1, lag1_idx])
                return np.asarray(shifted, dtype=np.float32)
        fallback = float(np.mean(self.y_train_ref)) if len(self.y_train_ref) else 0.0
        return np.full(n_rows, fallback, dtype=np.float32)

    def predict(self, x_mat: np.ndarray) -> np.ndarray:
        """Prediz em treino (cauda) ou em conjuntos futuros (OOF/teste via lags causais)."""
        n_rows = len(x_mat)
        if n_rows == 0 or len(self.y_train_ref) == 0:
            return np.zeros(n_rows, dtype=np.float64)

        is_same_train = n_rows == len(self.x_train_ref) and np.allclose(x_mat, self.x_train_ref)
        if is_same_train:
            sample_n = min(n_rows, 168)
            start_idx = max(1, n_rows - sample_n)
            indices = list(range(start_idx, n_rows))
            med, _, _ = self._run_batched_forecast(self.y_train_ref, self.x_train_ref, indices)
            if start_idx > 0:
                prefix = self.y_train_ref[:start_idx].astype(np.float64)
                return np.concatenate([prefix, med])
            return med

        x_future = np.asarray(x_mat, dtype=np.float32)
        y_future = self._reconstruct_causal_y(x_future)
        y_all = np.concatenate([self.y_train_ref, y_future])
        x_all = np.vstack([self.x_train_ref, x_future])
        n_train = len(self.y_train_ref)
        indices = list(range(n_train, n_train + n_rows))
        med, _, _ = self._run_batched_forecast(y_all, x_all, indices)
        return med

    def predict_series_with_quantiles(
        self,
        y_train: np.ndarray,
        y_test: np.ndarray,
        x_train: np.ndarray,
        x_test: np.ndarray,
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Previsão causal 1h passo a passo no teste retornando (P50, P10, P90)."""
        y_all = np.concatenate(
            [np.asarray(y_train, dtype=np.float32), np.asarray(y_test, dtype=np.float32)]
        )
        x_all = np.vstack(
            [np.asarray(x_train, dtype=np.float32), np.asarray(x_test, dtype=np.float32)]
        )
        n_train = len(y_train)
        test_indices = list(range(n_train, n_train + len(y_test)))
        med, p10, p90 = self._run_batched_forecast(y_all, x_all, test_indices)
        self.last_p10_test = p10
        self.last_p90_test = p90
        return med, p10, p90
