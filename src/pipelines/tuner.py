"""Orquestrador de Auto-Tuning temporal com TimeSeriesSplit (Zero Data Leakage)."""

import os
import time
from copy import deepcopy
from typing import Any, Callable, Dict, Optional

import numpy as np
from sklearn.ensemble import (
    ExtraTreesRegressor,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
)
from sklearn.linear_model import Ridge
from sklearn.model_selection import RandomizedSearchCV, TimeSeriesSplit

from src.core.forecasting import resolve_effective_feature_config, sanitize_scenario
from src.core.parameter_schema import MODEL_DISPLAY_NAMES, MODEL_KEYS, sanitize_model_config
from src.core.tuning import compute_cv_folds, get_tuning_search_space, normalize_tuned_params
from src.pipelines.zenodo_pipeline import ZenodoPipeline


class HyperparameterTuner:
    """Executa busca aleatória causal (TimeSeriesSplit) sobre os modelos configurados."""

    def __init__(self, pipeline: ZenodoPipeline) -> None:
        self.pipeline = pipeline

    @staticmethod
    def _create_base_estimator(model_key: str, seed: int) -> Any:
        n_jobs = min(2, os.cpu_count() or 1)
        if model_key == "Ridge_Linear":
            return Ridge()
        if model_key == "Random_Forest":
            return RandomForestRegressor(
                min_samples_leaf=1,
                max_features=1.0,
                random_state=seed,
                n_jobs=n_jobs,
            )
        if model_key == "Extra_Trees":
            return ExtraTreesRegressor(
                min_samples_leaf=2,
                max_features=1.0,
                random_state=seed,
                n_jobs=n_jobs,
            )
        return HistGradientBoostingRegressor(learning_rate=0.05, random_state=seed)

    @staticmethod
    def _prepare_search_space(model_key: str) -> Dict[str, Any]:
        space = get_tuning_search_space(model_key)
        if model_key == "Hist_Gradient_Boosting" and "max_depth" in space:
            space["max_depth"] = [None if d == 0 else d for d in space["max_depth"]]
        return space

    def tune_all(
        self,
        base_configs: Dict[str, Dict[str, Any]],
        n_iter: int = 12,
        max_splits: int = 4,
        callback: Optional[Callable[[str], None]] = None,
    ) -> Dict[str, Any]:
        """Otimiza hiperparâmetros de cada modelo exclusivamente sobre x_train/y_train."""
        log = callback or (lambda _msg: None)
        t_start = time.perf_counter()

        sanitized = {key: sanitize_model_config(key, base_configs.get(key)) for key in MODEL_KEYS}
        scenario = sanitize_scenario(sanitized[MODEL_KEYS[0]]["split"]["evaluation_scenario"])
        tables = self.pipeline._load_scenario_tables(scenario)

        tuned_configs: Dict[str, Dict[str, Any]] = {}
        summary: Dict[str, Dict[str, Any]] = {}
        arrays_cache: Dict[str, Dict[str, Any]] = {}

        for key in MODEL_KEYS:
            cfg = deepcopy(sanitized[key])
            space = self._prepare_search_space(key)
            if not space:
                tuned_configs[key] = sanitize_model_config(key, cfg)
                continue
            eff_feat = resolve_effective_feature_config(scenario, cfg["features"])
            split_cfg = cfg["split"]
            arrays_key = f"{scenario}_{sorted(eff_feat.items())}_{split_cfg['train_ratio']}"
            if arrays_key not in arrays_cache:
                arrays_cache[arrays_key] = self.pipeline._prepare_scenario_arrays(
                    scenario, eff_feat, split_cfg, tables
                )
            arrays = arrays_cache[arrays_key]
            x_train, y_train = arrays["x_train"], arrays["y_train"]

            seed = int(split_cfg["random_state"])
            n_splits = compute_cv_folds(len(y_train), max_splits=max_splits)
            tscv = TimeSeriesSplit(n_splits=n_splits)
            total_combos = int(np.prod([len(v) for v in space.values()]))
            eff_iter = max(1, min(int(n_iter), total_combos))

            log(
                f"🎯 [Auto-Tuning] {MODEL_DISPLAY_NAMES[key]} "
                f"({eff_iter} iterações, {n_splits} folds TimeSeriesSplit)..."
            )
            search = RandomizedSearchCV(
                estimator=self._create_base_estimator(key, seed),
                param_distributions=space,
                n_iter=eff_iter,
                cv=tscv,
                scoring="neg_root_mean_squared_error",
                random_state=seed,
                n_jobs=1,
                refit=False,
            )
            search.fit(x_train, y_train)

            best_hp = normalize_tuned_params(key, search.best_params_)
            cfg["hyperparameters"] = {**cfg["hyperparameters"], **best_hp}
            tuned_configs[key] = sanitize_model_config(key, cfg)
            cv_rmse = round(float(-search.best_score_), 2)
            summary[key] = {
                "cv_rmse_w": cv_rmse,
                "best_hyperparameters": tuned_configs[key]["hyperparameters"],
                "n_splits": n_splits,
                "n_iter": eff_iter,
            }
            log(f"   ✓ Melhor CV-RMSE = {cv_rmse:.2f} W | Params = {best_hp}")

        elapsed_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
        return {
            "scenario": scenario,
            "tuned_configs": tuned_configs,
            "summary": summary,
            "elapsed_ms": elapsed_ms,
        }
