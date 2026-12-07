"""Módulo para cálculo de métricas quantitativas de acurácia e desempenho computacional."""

from typing import Any, Dict

import numpy as np

_NOMINAL_CPU_POWER_W = 15.0


class MetricsCalculator:
    """Calculadora de métricas de avaliação multi-critério para o desafio Zenodo 2025."""

    @staticmethod
    def estimate_energy_mwh(cpu_time_ms: float) -> float:
        """Estima consumo energético computacional em mWh via tempo ativo de CPU."""
        safe_cpu_ms = max(0.0, float(cpu_time_ms))
        return round((safe_cpu_ms / 3_600_000.0) * (_NOMINAL_CPU_POWER_W * 1000.0), 4)

    @staticmethod
    def mse(y_true: np.ndarray, y_pred: np.ndarray) -> float:
        """Calcula o Erro Quadrático Médio (Mean Squared Error)."""
        residuals = np.asarray(y_true).ravel() - np.asarray(y_pred).ravel()
        return float(np.mean(residuals**2))

    @staticmethod
    def rmse(y_true: np.ndarray, y_pred: np.ndarray) -> float:
        """Calcula a Raiz do Erro Quadrático Médio (Root Mean Squared Error)."""
        return float(np.sqrt(MetricsCalculator.mse(y_true, y_pred)))

    @staticmethod
    def mae(y_true: np.ndarray, y_pred: np.ndarray) -> float:
        """Calcula o Erro Absoluto Médio (Mean Absolute Error)."""
        residuals = np.asarray(y_true).ravel() - np.asarray(y_pred).ravel()
        return float(np.mean(np.abs(residuals)))

    @staticmethod
    def r2_score(y_true: np.ndarray, y_pred: np.ndarray) -> float:
        """Calcula o Coeficiente de Determinação (R² Score)."""
        y_true_arr = np.asarray(y_true).ravel()
        y_pred_arr = np.asarray(y_pred).ravel()
        total_ss = np.sum((y_true_arr - np.mean(y_true_arr)) ** 2)
        if total_ss < 1e-12:
            return 1.0 if np.allclose(y_true_arr, y_pred_arr) else 0.0
        residual_ss = np.sum((y_true_arr - y_pred_arr) ** 2)
        return float(1.0 - (residual_ss / total_ss))

    @staticmethod
    def evaluate_all(
        y_true: np.ndarray,
        y_pred: np.ndarray,
        train_time_ms: float = 0.0,
        inference_time_ms: float = 0.0,
        runtime_ms: float | None = None,
        cpu_time_ms: float = 0.0,
        energy_mwh: float | None = None,
    ) -> Dict[str, Any]:
        """Calcula acurácia (RMSE, MAE, R²), desempenho e eficiência energética."""
        total_ms = runtime_ms if runtime_ms is not None else (train_time_ms + inference_time_ms)
        eff_cpu_ms = cpu_time_ms if cpu_time_ms > 0.0 else total_ms
        eff_energy = (
            energy_mwh
            if energy_mwh is not None
            else MetricsCalculator.estimate_energy_mwh(eff_cpu_ms)
        )
        return {
            "mse": round(MetricsCalculator.mse(y_true, y_pred), 4),
            "rmse": round(MetricsCalculator.rmse(y_true, y_pred), 4),
            "mae": round(MetricsCalculator.mae(y_true, y_pred), 4),
            "r2": round(MetricsCalculator.r2_score(y_true, y_pred), 4),
            "train_time_ms": round(train_time_ms, 2),
            "inference_time_ms": round(inference_time_ms, 2),
            "runtime_ms": round(total_ms, 2),
            "cpu_time_ms": round(eff_cpu_ms, 2),
            "energy_mwh": round(float(eff_energy), 4),
        }
