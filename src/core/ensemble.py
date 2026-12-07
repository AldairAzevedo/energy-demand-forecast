"""Ensemble temporal anti-leakage (Weighted Blending e Context-Aware Stacking)."""

from typing import Any, Callable, Dict, List, Optional, Sequence

import numpy as np
from scipy.optimize import minimize
from sklearn.linear_model import Ridge
from sklearn.model_selection import TimeSeriesSplit

from src.core.tuning import compute_cv_folds


class TemporalEnsembleRegressor:
    """Combina estimadores heterogêneos via OOF TimeSeriesSplit sem vazamento."""

    def __init__(
        self,
        base_factories: Dict[str, Callable[[], Any]],
        strategy: str = "context_stacking",
        meta_alpha: float = 1.0,
        cv_splits: int = 4,
        context_col_indices: Sequence[int] = (),
    ) -> None:
        self.base_factories = dict(base_factories)
        self.base_keys: List[str] = list(self.base_factories.keys())
        self.strategy = strategy
        self.meta_alpha = float(meta_alpha)
        self.cv_splits = int(cv_splits)
        self.context_col_indices = list(context_col_indices)

        self.fitted_bases: Dict[str, Any] = {}
        self.meta_model: Optional[Ridge] = None
        self.blend_weights: np.ndarray = np.ones(max(1, len(self.base_keys))) / max(
            1, len(self.base_keys)
        )

    def _build_oof_matrix(
        self, x_train: np.ndarray, y_train: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray]:
        n_samples = len(y_train)
        n_models = len(self.base_keys)
        oof_preds = np.zeros((n_samples, n_models), dtype=float)
        valid_mask = np.zeros(n_samples, dtype=bool)

        n_splits = compute_cv_folds(n_samples, max_splits=self.cv_splits)
        tscv = TimeSeriesSplit(n_splits=n_splits)

        for tr_idx, val_idx in tscv.split(x_train):
            valid_mask[val_idx] = True
            for col_idx, key in enumerate(self.base_keys):
                est = self.base_factories[key]()
                est.fit(x_train[tr_idx], y_train[tr_idx])
                oof_preds[val_idx, col_idx] = np.clip(est.predict(x_train[val_idx]), 0.0, None)

        return oof_preds[valid_mask], valid_mask

    def _fit_blend_weights(self, oof_mat: np.ndarray, y_oof: np.ndarray) -> np.ndarray:
        n_models = oof_mat.shape[1]
        init_w = np.ones(n_models, dtype=float) / float(n_models)

        def loss_fn(weights: np.ndarray) -> float:
            pred = oof_mat @ weights
            return float(np.mean((y_oof - pred) ** 2))

        bounds = [(0.0, 1.0)] * n_models
        constraints = {"type": "eq", "fun": lambda w: float(np.sum(w) - 1.0)}
        res = minimize(loss_fn, init_w, method="SLSQP", bounds=bounds, constraints=constraints)
        if res.success and np.all(np.isfinite(res.x)):
            weights = np.clip(res.x, 0.0, 1.0)
            total = float(np.sum(weights))
            return weights / total if total > 0 else init_w
        return init_w

    def _extract_context(self, x_mat: np.ndarray) -> np.ndarray:
        valid_idx = [idx for idx in self.context_col_indices if 0 <= idx < x_mat.shape[1]]
        if not valid_idx:
            return np.empty((len(x_mat), 0), dtype=float)
        return x_mat[:, valid_idx]

    def fit(self, x_train: np.ndarray, y_train: np.ndarray) -> "TemporalEnsembleRegressor":
        """Gera OOF causal com TimeSeriesSplit, ajusta meta-modelo e treina bases finais."""
        oof_mat, valid_mask = self._build_oof_matrix(x_train, y_train)
        y_oof = y_train[valid_mask]

        if self.strategy == "weighted_blend" or len(y_oof) < 10:
            self.blend_weights = self._fit_blend_weights(oof_mat, y_oof)
            self.meta_model = None
        else:
            ctx_oof = self._extract_context(x_train[valid_mask])
            meta_x = np.hstack([oof_mat, ctx_oof]) if ctx_oof.shape[1] > 0 else oof_mat
            self.meta_model = Ridge(alpha=self.meta_alpha)
            self.meta_model.fit(meta_x, y_oof)
            raw_coef = np.clip(self.meta_model.coef_[: len(self.base_keys)], 0.0, None)
            total = float(np.sum(raw_coef))
            self.blend_weights = (
                raw_coef / total
                if total > 0
                else np.ones(len(self.base_keys)) / len(self.base_keys)
            )

        self.fitted_bases = {}
        for key in self.base_keys:
            est = self.base_factories[key]()
            est.fit(x_train, y_train)
            self.fitted_bases[key] = est
        return self

    def predict(self, x_mat: np.ndarray) -> np.ndarray:
        """Prediz combinando os estimadores-base e aplicando clipping físico >= 0."""
        base_preds = np.column_stack(
            [np.clip(self.fitted_bases[k].predict(x_mat), 0.0, None) for k in self.base_keys]
        )
        if self.meta_model is not None:
            ctx = self._extract_context(x_mat)
            meta_x = np.hstack([base_preds, ctx]) if ctx.shape[1] > 0 else base_preds
            return np.clip(self.meta_model.predict(meta_x), 0.0, None)
        return np.clip(base_preds @ self.blend_weights, 0.0, None)

    def get_model_weights(self) -> Dict[str, float]:
        """Retorna participação normalizada de cada modelo-base para explicabilidade (XAI)."""
        return {
            key: round(float(self.blend_weights[idx]), 4) for idx, key in enumerate(self.base_keys)
        }
