"""Pipeline parametrizável cross-dataset de previsão 1h (Competição Zenodo 2025)."""

import hashlib
import json
import os
import time
from collections import OrderedDict
from copy import deepcopy
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from sklearn.ensemble import (
    ExtraTreesRegressor,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
)
from sklearn.linear_model import Ridge

from src.core.diagnostics import (
    compute_error_diagnostics,
    compute_multi_criteria_score,
    diagnose_learning_status,
    rank_benchmarking_models,
)
from src.core.ensemble import TemporalEnsembleRegressor
from src.core.forecasting import (
    SCENARIO_LABELS,
    build_context_records,
    build_post_cutoff_records,
    resolve_effective_feature_config,
    resolve_warmup_length,
    sanitize_scenario,
    scenario_supports_generation,
)
from src.core.metrics import MetricsCalculator
from src.core.parameter_schema import (
    MODEL_DISPLAY_NAMES,
    MODEL_KEYS,
    MODEL_PRED_FIELDS,
    MODEL_VISUAL_STYLES,
    get_default_all_configs,
    get_parameter_taxonomy,
    sanitize_model_config,
)
from src.core.sequence_builder import resolve_effective_seq_len
from src.pipelines.dataset_loader import load_hourly_series, load_v4_days
from src.pipelines.neural_models import SequenceNeuralRegressor
from src.pipelines.timestral_model import TimestralZeroShotRegressor
from src.utils.file_resilience import read_bytes_resilient
from src.utils.json_io import load_json, save_json

DatasetBundle = Tuple[pd.DataFrame, Dict[str, Optional[str]], int]
_MAX_FORECAST_CACHE = 16
_FORECAST_MEMORY_CACHE: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()


def clear_pipeline_cache() -> None:
    """Limpa o cache em memória de execuções completas do pipeline."""
    _FORECAST_MEMORY_CACHE.clear()


class ZenodoPipeline:
    """Orquestra atributos causais, treino 1h e validação cross-dataset com Ponto de Corte."""

    def __init__(self, data_dir: str, output_dir: str, results_dir: str) -> None:
        self.data_dir = data_dir
        self.output_dir = output_dir
        self.results_dir = results_dir
        self.main_file = os.path.join(data_dir, "data_v1.0.xlsx")
        self.v2_file = os.path.join(data_dir, "data_v2.0.xlsx")

    def _load_scenario_tables(self, scenario: str) -> Dict[str, DatasetBundle]:
        """Carrega apenas os arquivos Excel exigidos pelo cenário escolhido."""
        tables: Dict[str, DatasetBundle] = {
            "v1": load_hourly_series(self.main_file, dataset_tag="v1")
        }
        if scenario in ("v1_to_v2", "v1_v2_to_v4"):
            tables["v2"] = load_hourly_series(self.v2_file, dataset_tag="v2")
        if scenario == "v1_v2_to_v4":
            tables["v4"] = load_v4_days(self.data_dir, days=(1, 2, 3))
        return tables

    @staticmethod
    def _append_time_features(
        features: pd.DataFrame,
        hourly: pd.DataFrame,
        feat_cfg: Dict[str, Any],
    ) -> None:
        hours = hourly["hour_of_day"].astype(float)
        if feat_cfg.get("use_cyclical_hour", True):
            features["hour_sin"] = np.sin(2.0 * np.pi * hours / 24.0)
            features["hour_cos"] = np.cos(2.0 * np.pi * hours / 24.0)
        if feat_cfg.get("use_raw_hour", False):
            features["hour_raw"] = hours

    @staticmethod
    def _append_thermal_features(
        features: pd.DataFrame,
        hourly: pd.DataFrame,
        temp_col: Optional[str],
        feat_cfg: Dict[str, Any],
    ) -> None:
        if not (feat_cfg.get("use_temperature", True) and temp_col):
            return
        temp_s = hourly[temp_col].astype(float)
        features["temp_c"] = temp_s
        if feat_cfg.get("use_thermal_dynamics", True):
            features["temp_diff_1h"] = temp_s.diff(1).fillna(0.0)
            features["temp_roll_mean_6h"] = temp_s.rolling(6, min_periods=1).mean().bfill()
            features["temp_diff_24h"] = temp_s.diff(24).fillna(0.0)

    @staticmethod
    def _append_covariate_features(
        features: pd.DataFrame,
        hourly: pd.DataFrame,
        col_map: Dict[str, Optional[str]],
        feat_cfg: Dict[str, Any],
    ) -> None:
        ZenodoPipeline._append_thermal_features(features, hourly, col_map["temp"], feat_cfg)
        if feat_cfg.get("use_generation", True) and col_map["gen"]:
            features["gen_w"] = hourly[col_map["gen"]].astype(float)
        if feat_cfg.get("use_electrical_lags", True):
            if col_map["volt"]:
                features["voltage_lag_1"] = (
                    hourly[col_map["volt"]].astype(float).shift(1).bfill().fillna(0.0)
                )
            if col_map["amp"]:
                features["amperage_lag_1"] = (
                    hourly[col_map["amp"]].astype(float).shift(1).bfill().fillna(0.0)
                )

    @staticmethod
    def _append_lag_and_rolling_features(
        features: pd.DataFrame,
        y_series: pd.Series,
        feat_cfg: Dict[str, Any],
    ) -> None:
        fallback_power = float(y_series.mean()) if len(y_series) > 0 else 0.0
        for lag in feat_cfg.get("power_lags", []):
            features[f"power_lag_{lag}"] = y_series.shift(lag).bfill().fillna(fallback_power)

        shifted = y_series.shift(1)
        for win in feat_cfg.get("rolling_mean_windows", []):
            features[f"power_roll_mean_{win}"] = (
                shifted.rolling(win, min_periods=1).mean().bfill().fillna(fallback_power)
            )
        for win in feat_cfg.get("rolling_std_windows", []):
            features[f"power_roll_std_{win}"] = (
                shifted.rolling(win, min_periods=1).std().fillna(0.0)
            )

    @staticmethod
    def _append_intraday_features(
        features: pd.DataFrame,
        hourly: pd.DataFrame,
        y_series: pd.Series,
        feat_cfg: Dict[str, Any],
    ) -> None:
        if not feat_cfg.get("use_intraday_slope", True):
            return
        fallback_power = float(y_series.mean()) if len(y_series) > 0 else 0.0
        if "power_last_5min" in hourly.columns:
            features["power_last_5min_lag_1"] = (
                hourly["power_last_5min"].astype(float).shift(1).bfill().fillna(fallback_power)
            )
        if "power_intra_slope" in hourly.columns:
            features["power_intra_slope_lag_1"] = (
                hourly["power_intra_slope"].astype(float).shift(1).fillna(0.0)
            )
        features["power_diff_1h_lag_1"] = (y_series.shift(1) - y_series.shift(2)).fillna(0.0)

    def _build_feature_matrix(
        self,
        hourly: pd.DataFrame,
        col_map: Dict[str, Optional[str]],
        feat_cfg: Dict[str, Any],
    ) -> Tuple[np.ndarray, np.ndarray, List[str]]:
        """Constrói matriz causal X e vetor alvo y conforme hiperparâmetros e covariáveis."""
        power_col = col_map["power"]
        if not power_col:
            raise ValueError("Coluna de potência ativa 'power (W)' não encontrada no dataset.")

        y_series = hourly[power_col].astype(float)
        features = pd.DataFrame(index=hourly.index)

        self._append_time_features(features, hourly, feat_cfg)
        self._append_covariate_features(features, hourly, col_map, feat_cfg)
        self._append_lag_and_rolling_features(features, y_series, feat_cfg)
        self._append_intraday_features(features, hourly, y_series, feat_cfg)

        if features.shape[1] == 0:
            hours = hourly["hour_of_day"].astype(float)
            features["hour_sin"] = np.sin(2.0 * np.pi * hours / 24.0)
            features["hour_cos"] = np.cos(2.0 * np.pi * hours / 24.0)

        feature_names = list(features.columns)
        return (
            features.fillna(0.0).to_numpy(dtype=float),
            y_series.to_numpy(dtype=float),
            feature_names,
        )

    @staticmethod
    def _build_ensemble_estimator(
        hp: Dict[str, Any],
        scenario: str,
        feature_names: Optional[List[str]],
        all_configs: Optional[Dict[str, Dict[str, Any]]],
    ) -> TemporalEnsembleRegressor:
        cfgs_src = all_configs or {}
        base_keys: Tuple[str, ...] = (
            "Ridge_Linear",
            "Random_Forest",
            "Extra_Trees",
            "Hist_Gradient_Boosting",
        )
        if bool(hp.get("include_neural", False)):
            base_keys = (*base_keys, "LSTM_Temporal", "TFT_Temporal")
        if bool(hp.get("include_timestral", False)):
            base_keys = (*base_keys, "Timestral_Foundation")
        factories = {
            bk: (
                lambda k=bk, c=cfgs_src.get(bk, sanitize_model_config(bk, None)): (
                    ZenodoPipeline._build_estimator(k, c, scenario=scenario)
                )
            )
            for bk in base_keys
        }
        ctx_cols = [
            idx for idx, name in enumerate(feature_names or []) if name in ("hour_sin", "hour_cos")
        ]
        return TemporalEnsembleRegressor(
            base_factories=factories,
            strategy=str(hp.get("strategy", "context_stacking")),
            meta_alpha=float(hp.get("meta_alpha", 1.0)),
            cv_splits=int(hp.get("cv_splits", 4)),
            context_col_indices=ctx_cols,
        )

    @staticmethod
    def _build_estimator(
        model_key: str,
        cfg: Dict[str, Any],
        feature_names: Optional[List[str]] = None,
        all_configs: Optional[Dict[str, Dict[str, Any]]] = None,
        scenario: str = "v1_internal_split",
    ) -> Any:
        hp = cfg["hyperparameters"]
        seed = int(cfg["split"]["random_state"])
        n_jobs = min(2, os.cpu_count() or 1)

        if model_key == "Ridge_Linear":
            return Ridge(alpha=float(hp["alpha"]))

        if model_key == "Random_Forest":
            return RandomForestRegressor(
                n_estimators=int(hp["n_estimators"]),
                max_depth=int(hp["max_depth"]),
                min_samples_leaf=int(hp["min_samples_leaf"]),
                max_features=1.0,
                random_state=seed,
                n_jobs=n_jobs,
            )

        if model_key == "Extra_Trees":
            return ExtraTreesRegressor(
                n_estimators=int(hp["n_estimators"]),
                max_depth=int(hp["max_depth"]),
                min_samples_leaf=int(hp["min_samples_leaf"]),
                max_features=1.0,
                random_state=seed,
                n_jobs=n_jobs,
            )

        if model_key == "Timestral_Foundation":
            raw_ctx = int(hp.get("context_length", 168))
            eff_ctx = min(raw_ctx, 168) if scenario == "v1_v2_to_v4" else raw_ctx
            return TimestralZeroShotRegressor(
                model_id=str(hp.get("model_id", "mistralai/Timestral-5M")),
                context_length=eff_ctx,
                use_covariates=bool(hp.get("use_covariates", True)),
                feature_names=feature_names,
            )

        if model_key in ("LSTM_Temporal", "TFT_Temporal"):
            eff_seq = resolve_effective_seq_len(scenario, int(hp.get("seq_len", 24)))
            return SequenceNeuralRegressor(
                arch=model_key,
                seq_len=eff_seq,
                hidden_size=int(hp.get("hidden_size", 48)),
                num_layers=int(hp.get("num_layers", 1)),
                num_heads=int(hp.get("num_heads", 4)),
                dropout=float(hp.get("dropout", 0.15)),
                epochs=int(hp.get("epochs", 25)),
                learning_rate=float(hp.get("learning_rate", 0.003)),
                random_state=seed,
            )

        if model_key == "Ensemble_Stacking":
            return ZenodoPipeline._build_ensemble_estimator(
                hp, scenario, feature_names, all_configs
            )

        hgb_depth = int(hp["max_depth"])
        return HistGradientBoostingRegressor(
            max_iter=int(hp["max_iter"]),
            learning_rate=float(hp["learning_rate"]),
            max_depth=None if hgb_depth == 0 else hgb_depth,
            l2_regularization=float(hp["l2_regularization"]),
            random_state=seed,
        )

    @staticmethod
    def _train_and_evaluate(
        model: Any,
        x_train: np.ndarray,
        y_train: np.ndarray,
        x_test: np.ndarray,
        y_test: np.ndarray,
    ) -> Tuple[np.ndarray, Dict[str, Any], Dict[str, Any]]:
        t_train_start = time.perf_counter()
        cpu_train_start = time.process_time()
        model.fit(x_train, y_train)
        train_cpu_ms = (time.process_time() - cpu_train_start) * 1000.0
        train_time_ms = (time.perf_counter() - t_train_start) * 1000.0

        preds_train = np.clip(model.predict(x_train), 0.0, None)
        train_metrics = MetricsCalculator.evaluate_all(y_train, preds_train)

        t_inf_start = time.perf_counter()
        cpu_inf_start = time.process_time()
        if hasattr(model, "predict_series_with_quantiles"):
            preds_test, _, _ = model.predict_series_with_quantiles(y_train, y_test, x_train, x_test)
        elif hasattr(model, "predict_with_context"):
            preds_test = np.clip(model.predict_with_context(x_train, x_test), 0.0, None)
        else:
            preds_test = np.clip(model.predict(x_test), 0.0, None)
        inf_cpu_ms = (time.process_time() - cpu_inf_start) * 1000.0
        inference_time_ms = (time.perf_counter() - t_inf_start) * 1000.0

        test_metrics = MetricsCalculator.evaluate_all(
            y_test,
            preds_test,
            train_time_ms=train_time_ms,
            inference_time_ms=inference_time_ms,
            cpu_time_ms=train_cpu_ms + inf_cpu_ms,
        )
        return preds_test, test_metrics, train_metrics

    def _prepare_scenario_arrays(
        self,
        scenario: str,
        eff_feat: Dict[str, Any],
        split_cfg: Dict[str, Any],
        tables: Dict[str, DatasetBundle],
    ) -> Dict[str, Any]:
        """Prepara matrizes Treino/Teste, warm-up sem leakage e fatias de contexto/corte."""
        ctx_hours = int(split_cfg.get("context_hours", 72))

        if scenario == "v1_to_v2":
            hourly_v1, col_v1, _ = tables["v1"]
            hourly_v2, col_v2, _ = tables["v2"]
            x_train, y_train, feat_names = self._build_feature_matrix(hourly_v1, col_v1, eff_feat)
            x_v2, y_v2, _ = self._build_feature_matrix(hourly_v2, col_v2, eff_feat)
            warmup = resolve_warmup_length(len(y_v2), ctx_hours)
            return {
                "x_train": x_train,
                "y_train": y_train,
                "x_test": x_v2[warmup:],
                "y_test": y_v2[warmup:],
                "feature_names": feat_names,
                "context_df": hourly_v2.iloc[max(0, warmup - ctx_hours) : warmup],
                "context_col_map": col_v2,
                "test_df": hourly_v2.iloc[warmup:],
                "test_col_map": col_v2,
                "cutoff_label": f"Corte em v2.0 após {warmup}h de aquecimento (Treino 100% v1.0)",
            }

        if scenario == "v1_v2_to_v4":
            hourly_v1, col_v1, _ = tables["v1"]
            hourly_v2, col_v2, _ = tables["v2"]
            hourly_v4, col_v4, _ = tables["v4"]
            x_v1, y_v1, feat_names = self._build_feature_matrix(hourly_v1, col_v1, eff_feat)
            x_v2, y_v2, _ = self._build_feature_matrix(hourly_v2, col_v2, eff_feat)
            x_v4, y_v4, _ = self._build_feature_matrix(hourly_v4, col_v4, eff_feat)
            warmup = min(24, max(1, len(y_v4) // 3))
            return {
                "x_train": np.vstack([x_v1, x_v2]),
                "y_train": np.concatenate([y_v1, y_v2]),
                "x_test": x_v4[warmup:],
                "y_test": y_v4[warmup:],
                "feature_names": feat_names,
                "context_df": hourly_v4.iloc[:warmup],
                "context_col_map": col_v4,
                "test_df": hourly_v4.iloc[warmup:],
                "test_col_map": col_v4,
                "cutoff_label": "Corte após Dia 1 (24h) de v4 → Teste Dias 2–3 (48h)",
            }

        hourly_v1, col_v1, _ = tables["v1"]
        x_mat, y_arr, feat_names = self._build_feature_matrix(hourly_v1, col_v1, eff_feat)
        split_idx = max(1, min(len(y_arr) - 1, int(float(split_cfg["train_ratio"]) * len(y_arr))))
        return {
            "x_train": x_mat[:split_idx],
            "y_train": y_arr[:split_idx],
            "x_test": x_mat[split_idx:],
            "y_test": y_arr[split_idx:],
            "feature_names": feat_names,
            "context_df": hourly_v1.iloc[max(0, split_idx - ctx_hours) : split_idx],
            "context_col_map": col_v1,
            "test_df": hourly_v1.iloc[split_idx:],
            "test_col_map": col_v1,
            "cutoff_label": f"Corte em t={split_idx}h ({int(split_cfg['train_ratio'] * 100)}%)",
        }

    def _scenario_cache_hash(
        self, scenario: str, resolved_cfgs: Dict[str, Dict[str, Any]], horizon_pref: int
    ) -> str:
        """Constrói hash SHA-256 portável entre Windows/Linux por cenário, configs e dados."""
        files_to_check = [self.main_file]
        if scenario in ("v1_to_v2", "v1_v2_to_v4"):
            files_to_check.append(self.v2_file)
        if scenario == "v1_v2_to_v4":
            for day_idx in (1, 2, 3):
                files_to_check.append(
                    os.path.join(
                        self.data_dir, f"data_v4.{day_idx}.1_weather_forecast_day_{day_idx}.xlsx"
                    )
                )
                files_to_check.append(
                    os.path.join(
                        self.data_dir, f"data_v4.{day_idx}.2_real_consumption_day_{day_idx}.xlsx"
                    )
                )
        file_sigs: Dict[str, Dict[str, Any]] = {}
        for path in files_to_check:
            raw = read_bytes_resilient(path)
            file_sigs[os.path.basename(path)] = {
                "size": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
            }
        canonical = json.dumps(
            {
                "cache_version": "2",
                "scenario": scenario,
                "horizon_pref": horizon_pref,
                "configs": resolved_cfgs,
                "files": file_sigs,
            },
            sort_keys=True,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]

    def _run_single_model(
        self,
        model_key: str,
        cfg: Dict[str, Any],
        scenario: str,
        tables: Dict[str, DatasetBundle],
        arrays_cache: Optional[Dict[str, Dict[str, Any]]] = None,
        all_configs: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> Tuple[Dict[str, Any], np.ndarray, Dict[str, Any]]:
        eff_feat = resolve_effective_feature_config(scenario, cfg["features"])
        split_cfg = cfg["split"]
        arrays_key = json.dumps(
            {
                "eff_feat": eff_feat,
                "train_ratio": float(split_cfg.get("train_ratio", 0.8)),
                "context_hours": int(split_cfg.get("context_hours", 72)),
            },
            sort_keys=True,
        )
        if arrays_cache is not None and arrays_key in arrays_cache:
            arrays = arrays_cache[arrays_key]
        else:
            arrays = self._prepare_scenario_arrays(scenario, eff_feat, split_cfg, tables)
            if arrays_cache is not None:
                arrays_cache[arrays_key] = arrays
        x_train, y_train = arrays["x_train"], arrays["y_train"]
        x_test, y_test = arrays["x_test"], arrays["y_test"]
        test_hours = arrays["test_df"]["hour_of_day"].to_numpy(dtype=float)

        estimator = self._build_estimator(
            model_key,
            cfg,
            feature_names=arrays["feature_names"],
            all_configs=all_configs,
            scenario=scenario,
        )
        preds_test, test_metrics, train_metrics = self._train_and_evaluate(
            estimator, x_train, y_train, x_test, y_test
        )
        test_metrics["multi_criteria_score"] = compute_multi_criteria_score(
            test_metrics,
            train_metrics,
            mean_ref_power_w=float(np.mean(y_test)) if len(y_test) > 0 else 2000.0,
        )

        learning_diagnosis = diagnose_learning_status(
            train_metrics["r2"],
            test_metrics["r2"],
            train_metrics["rmse"],
            test_metrics["rmse"],
        )
        error_diagnostics = compute_error_diagnostics(y_test, preds_test, test_hours)

        bench_entry = {
            "name": MODEL_DISPLAY_NAMES[model_key],
            "metrics": test_metrics,
            "train_metrics": train_metrics,
            "learning_diagnosis": learning_diagnosis,
            "error_diagnostics": error_diagnostics,
            "features_used": arrays["feature_names"],
            "num_features": len(arrays["feature_names"]),
            "train_samples": len(y_train),
            "test_samples": len(y_test),
            "config_used": cfg,
            "effective_features": eff_feat,
        }
        if hasattr(estimator, "get_model_weights"):
            bench_entry["ensemble_weights"] = estimator.get_model_weights()
        if hasattr(estimator, "get_xai_summary"):
            bench_entry["neural_xai"] = estimator.get_xai_summary(arrays["feature_names"])
        if len(getattr(estimator, "last_p10_test", [])) > 0:
            arrays["_quantile_band"] = (estimator.last_p10_test, estimator.last_p90_test)
        return bench_entry, preds_test, arrays

    @staticmethod
    def _extract_col_list(df: pd.DataFrame, col_name: Optional[str]) -> Optional[List[float]]:
        if not col_name or col_name not in df.columns:
            return None
        return df[col_name].astype(float).tolist()

    def _build_forecast_payload(
        self,
        scenario: str,
        tables: Dict[str, DatasetBundle],
        benchmarking: Dict[str, Any],
        predictions: Dict[str, np.ndarray],
        ref_arrays: Dict[str, Any],
        horizon_pref: int,
        quantile_bands: Optional[Dict[str, Tuple[np.ndarray, np.ndarray]]] = None,
    ) -> Dict[str, Any]:
        ranked = rank_benchmarking_models(benchmarking)
        best_key = ranked[0][0]
        y_test = ref_arrays["y_test"]
        horizon_len = min(horizon_pref, len(y_test))

        ctx_df: pd.DataFrame = ref_arrays["context_df"]
        ctx_map: Dict[str, Optional[str]] = ref_arrays["context_col_map"]
        test_df: pd.DataFrame = ref_arrays["test_df"].iloc[:horizon_len]
        test_map: Dict[str, Optional[str]] = ref_arrays["test_col_map"]

        context_sample = build_context_records(
            y_context=self._extract_col_list(ctx_df, ctx_map["power"]) or [],
            timestamps=ctx_df["timestamp_label"].astype(str).tolist(),
            temp_values=self._extract_col_list(ctx_df, ctx_map["temp"]),
            gen_values=self._extract_col_list(ctx_df, ctx_map["gen"]),
        )
        sliced_bands = {
            k: (low[:horizon_len], high[:horizon_len])
            for k, (low, high) in (quantile_bands or {}).items()
        }
        post_sample = build_post_cutoff_records(
            y_test=y_test[:horizon_len],
            preds_by_model={k: predictions[k][:horizon_len] for k in MODEL_KEYS},
            timestamps=test_df["timestamp_label"].astype(str).tolist(),
            horizon_len=horizon_len,
            temp_values=self._extract_col_list(test_df, test_map["temp"]),
            gen_values=self._extract_col_list(test_df, test_map["gen"]),
            pred_fields=MODEL_PRED_FIELDS,
            quantile_bands=sliced_bands,
        )

        total_5min = sum(bundle[2] for bundle in tables.values())
        total_hourly = sum(len(bundle[0]) for bundle in tables.values())
        any_temp = any(
            bool(benchmarking[k].get("effective_features", {}).get("use_temperature", True))
            for k in benchmarking
        )
        any_gen = any(
            bool(benchmarking[k].get("effective_features", {}).get("use_generation", True))
            for k in benchmarking
        )
        return {
            "competition": "2025 Competition on Electric Energy Consumption Forecast (Zenodo)",
            "title": "Previsão de Consumo Elétrico em Smart Building (Zenodo 2025)",
            "target_variable": "power (W)",
            "evaluation_scenario": scenario,
            "scenario_label": SCENARIO_LABELS[scenario],
            "cutoff_label": ref_arrays["cutoff_label"],
            "has_generation": scenario_supports_generation(scenario),
            "active_covariates": {
                "use_temperature": any_temp,
                "use_generation": any_gen and scenario_supports_generation(scenario),
            },
            "active_run_id": "-",
            "context_hours": len(context_sample),
            "horizon_hours": len(post_sample),
            "total_5min_samples": total_5min,
            "total_hourly_samples": total_hourly,
            "train_samples": benchmarking[best_key]["train_samples"],
            "test_samples": benchmarking[best_key]["test_samples"],
            "mean_test_power_w": round(float(np.mean(y_test)), 2),
            "best_model_key": best_key,
            "best_model_name": benchmarking[best_key]["name"],
            "parameter_taxonomy": get_parameter_taxonomy(),
            "models_benchmarking": benchmarking,
            "context_sample": context_sample,
            "recent_predictions_sample": post_sample,
        }

    def _load_cached_forecast(
        self,
        scenario: str,
        mem_key: str,
        disk_cache_path: str,
    ) -> Optional[Dict[str, Any]]:
        """Recupera previsão em cache (RAM ou JSON em disco) quando idêntica ao pedido."""
        cached_payload = _FORECAST_MEMORY_CACHE.get(mem_key)
        if cached_payload is not None:
            _FORECAST_MEMORY_CACHE.move_to_end(mem_key)
            return deepcopy(cached_payload)

        if not os.path.exists(disk_cache_path):
            return None
        try:
            disk_payload = load_json(disk_cache_path)
            is_valid = (
                isinstance(disk_payload, dict)
                and "models_benchmarking" in disk_payload
                and disk_payload.get("evaluation_scenario") == scenario
            )
            if is_valid:
                self._store_memory_forecast(mem_key, disk_payload)
                return disk_payload
        except (OSError, ValueError):
            return None
        return None

    @staticmethod
    def _store_memory_forecast(mem_key: str, forecast_data: Dict[str, Any]) -> None:
        _FORECAST_MEMORY_CACHE[mem_key] = deepcopy(forecast_data)
        if len(_FORECAST_MEMORY_CACHE) > _MAX_FORECAST_CACHE:
            _FORECAST_MEMORY_CACHE.popitem(last=False)

    def run(
        self,
        model_configs: Optional[Dict[str, Dict[str, Any]]] = None,
        export_figure: bool = True,
        callback: Optional[Callable[[str], None]] = None,
    ) -> Dict[str, Any]:
        """Executa o pipeline completo no cenário ativo com corte causal e previsão 1h."""
        log = callback if callback is not None else (lambda _msg: None)
        raw_cfgs = model_configs if model_configs is not None else get_default_all_configs()
        resolved_cfgs = {key: sanitize_model_config(key, raw_cfgs.get(key)) for key in MODEL_KEYS}

        base_split = resolved_cfgs[MODEL_KEYS[0]]["split"]
        scenario = sanitize_scenario(base_split.get("evaluation_scenario"))
        horizon_pref = int(base_split.get("horizon_hours", 168))

        out_path = os.path.join(self.output_dir, "zenodo_forecast_results.json")
        cache_hash = self._scenario_cache_hash(scenario, resolved_cfgs, horizon_pref)
        mem_key = f"{os.path.abspath(self.data_dir)}::{cache_hash}"
        disk_cache_path = os.path.join(self.output_dir, "_forecast_cache", f"{cache_hash}.json")

        cached_forecast = self._load_cached_forecast(scenario, mem_key, disk_cache_path)
        if cached_forecast is not None:
            log(f" -> [Cache] Previsão recuperada do snapshot ({cache_hash[:8]}) sem retreino.")
            save_json(cached_forecast, out_path)
            if export_figure:
                self._export_figure(cached_forecast)
            return cached_forecast

        log(f" -> [ZenodoPipeline] Carregando tabelas horárias ({scenario})...")
        tables = self._load_scenario_tables(scenario)

        benchmarking: Dict[str, Any] = {}
        predictions: Dict[str, np.ndarray] = {}
        quantile_bands: Dict[str, Tuple[np.ndarray, np.ndarray]] = {}
        ref_arrays: Optional[Dict[str, Any]] = None
        arrays_cache: Dict[str, Dict[str, Any]] = {}

        for key in MODEL_KEYS:
            log(f" -> [Treino] Ajustando {MODEL_DISPLAY_NAMES[key]}...")
            entry, preds, arrays = self._run_single_model(
                key,
                resolved_cfgs[key],
                scenario,
                tables,
                arrays_cache=arrays_cache,
                all_configs=resolved_cfgs,
            )
            benchmarking[key] = entry
            predictions[key] = preds
            if "_quantile_band" in arrays:
                quantile_bands["pred_timestral"] = arrays.pop("_quantile_band")
            m_entry = entry["metrics"]
            log(
                f"    • {key}: RMSE={m_entry['rmse']:.1f} W | "
                f"Nota={m_entry['multi_criteria_score']:.1f} | {m_entry['runtime_ms']:.1f} ms"
            )
            if ref_arrays is None:
                ref_arrays = arrays

        assert ref_arrays is not None
        forecast_data = self._build_forecast_payload(
            scenario,
            tables,
            benchmarking,
            predictions,
            ref_arrays,
            horizon_pref,
            quantile_bands=quantile_bands,
        )

        self._store_memory_forecast(mem_key, forecast_data)
        try:
            save_json(forecast_data, disk_cache_path)
        except OSError:
            pass

        save_json(forecast_data, out_path)
        if export_figure:
            self._export_figure(forecast_data)
        return forecast_data

    @staticmethod
    def _plot_covariate_strip(
        ax_cov: Any,
        ctx: List[Dict[str, Any]],
        post: List[Dict[str, Any]],
        field: str,
        y_label: str,
        color: str,
        is_active: bool,
    ) -> None:
        if ctx:
            bridge = ctx + [post[0]]
            ax_cov.plot(
                [item["hour"] for item in bridge],
                [item.get(field) for item in bridge],
                color=color,
                linewidth=1.6,
                alpha=0.9,
            )
        if post:
            x_post = [item["hour"] for item in post]
            y_post = [item.get(field) for item in post]
            post_color = color if is_active else "#94A3B8"
            post_ls = "-" if is_active else ":"
            ax_cov.plot(x_post, y_post, color=post_color, linestyle=post_ls, linewidth=1.7)
            if is_active:
                ax_cov.fill_between(
                    x_post,
                    [float(v or 0.0) for v in y_post],
                    0.0,
                    color=color,
                    alpha=0.12,
                )
        ax_cov.axvline(x=0.5, color="#EF4444", linestyle="--", linewidth=1.4)
        ax_cov.set_ylabel(y_label, fontsize=9.5)
        ax_cov.grid(True, linestyle="--", alpha=0.4)

    def _export_figure(self, forecast_data: Dict[str, Any]) -> None:
        """Gera e salva figura 350 DPI com potência, temperatura e solar FV."""
        os.makedirs(self.results_dir, exist_ok=True)
        ctx = forecast_data.get("context_sample", [])
        post = forecast_data.get("recent_predictions_sample", [])
        combined = ctx + post
        has_temp = any(item.get("temp_c") is not None for item in combined)
        has_gen = any(item.get("gen_w") is not None for item in combined)
        ratios = [3.0] + ([1.0] if has_temp else []) + ([1.0] if has_gen else [])
        n_rows = len(ratios)

        fig = Figure(figsize=(14, {1: 5.5, 2: 6.8, 3: 7.8}.get(n_rows, 5.5)))
        FigureCanvasAgg(fig)
        axes = fig.subplots(n_rows, 1, sharex=True, gridspec_kw={"height_ratios": ratios})
        if n_rows == 1:
            axes = [axes]
        ax = axes[0]

        if ctx:
            x_ctx = [item["hour"] for item in ctx]
            y_ctx = [item["real_power_w"] for item in ctx]
            ax.plot(
                x_ctx,
                y_ctx,
                label="Contexto Pré-Corte (Real)",
                color="#A78BFA",
                linewidth=2.0,
                alpha=0.85,
            )

        x_post = [item["hour"] for item in post]
        ax.plot(
            x_post,
            [item["real_power_w"] for item in post],
            label="Consumo Real Medido (W)",
            color="#8B5CF6",
            linewidth=2.5,
        )
        bench = forecast_data.get("models_benchmarking", {})
        ranked = (
            rank_benchmarking_models(bench, criterion="accuracy_first")
            if bench
            else [(k, {}) for k in MODEL_VISUAL_STYLES]
        )
        for idx, (m_key, _) in enumerate(ranked):
            if idx != 0 and m_key != "Timestral_Foundation":
                continue
            style = MODEL_VISUAL_STYLES.get(m_key)
            field = MODEL_PRED_FIELDS.get(m_key)
            if not style or not field or not post or field not in post[0]:
                continue
            rank_tag = "1º Maior Acurácia" if idx == 0 else f"{idx + 1}º"
            lw = 2.4 if idx == 0 else 2.0
            ax.plot(
                x_post,
                [item[field] for item in post],
                label=f"[{rank_tag}] {style['short']} (W)",
                color=style["color"],
                linestyle=style["mpl_ls"],
                linewidth=lw,
            )
            if (
                m_key == "Timestral_Foundation"
                and "pred_timestral_p10_w" in post[0]
                and "pred_timestral_p90_w" in post[0]
            ):
                ax.fill_between(
                    x_post,
                    [item["pred_timestral_p10_w"] for item in post],
                    [item["pred_timestral_p90_w"] for item in post],
                    color=style["color"],
                    alpha=0.16,
                    label="Faixa P10–P90 (Timestral)",
                )

        ax.axvline(x=0.5, color="#EF4444", linestyle="--", linewidth=1.6, label="Ponto de Corte")
        sc_label = forecast_data.get("scenario_label", "Zenodo 2025")
        n_total = len(ranked)
        ax.set_title(
            f"{sc_label} — 1º Maior Acurácia vs. Timestral (entre {n_total} modelos avaliados)",
            fontsize=12.5,
            fontweight="bold",
            pad=46,
        )
        ax.set_ylabel("Potência Ativa (W)", fontsize=10.5)
        ax.grid(True, linestyle="--", alpha=0.45)
        ax.legend(
            loc="lower center",
            bbox_to_anchor=(0.5, 1.02),
            ncol=3,
            framealpha=0.95,
            fontsize=9.5,
        )

        active_cov = forecast_data.get("active_covariates", {})
        next_ax = 1
        if has_temp:
            self._plot_covariate_strip(
                axes[next_ax],
                ctx,
                post,
                "temp_c",
                "Temp (°C)",
                "#F59E0B",
                bool(active_cov.get("use_temperature", True)),
            )
            next_ax += 1
        if has_gen:
            self._plot_covariate_strip(
                axes[next_ax],
                ctx,
                post,
                "gen_w",
                "Solar FV (W)",
                "#10B981",
                bool(active_cov.get("use_generation", True)),
            )

        ax_bottom = axes[-1]
        ax_bottom.set_xlabel("Tempo Relativo ao Ponto de Corte (horas e dias)", fontsize=10.5)
        min_h = int(ctx[0]["hour"]) if ctx else 0
        max_h = int(post[-1]["hour"]) if post else 24
        start_tick = (min_h // 24) * 24
        ticks = list(range(start_tick, max_h + 1, 24))
        tick_labels = ["0h" if h == 0 else f"{h:+d}h\n({h // 24:+d}d)" for h in ticks]
        ax_bottom.set_xticks(ticks)
        ax_bottom.set_xticklabels(tick_labels, fontsize=9)
        fig.tight_layout()

        fig_path = os.path.join(self.results_dir, "zenodo_forecast.png")
        fig.savefig(fig_path, dpi=350, bbox_inches="tight")
