"""Domínio puro de espaços de busca e validação cruzada temporal (TimeSeriesSplit)."""

from typing import Any, Dict, List

TUNING_PARAM_DISTRIBUTIONS: Dict[str, Dict[str, List[Any]]] = {
    "Ridge_Linear": {
        "alpha": [0.05, 0.1, 0.5, 1.0, 2.5, 5.0, 10.0, 25.0, 50.0, 100.0],
    },
    "Random_Forest": {
        "n_estimators": [100, 150, 200, 300],
        "max_depth": [10, 14, 18, 24, 30],
        "min_samples_leaf": [1, 2, 4, 6],
    },
    "Extra_Trees": {
        "n_estimators": [100, 150, 200, 300],
        "max_depth": [10, 14, 18, 24, 30],
        "min_samples_leaf": [1, 2, 4, 6],
    },
    "Hist_Gradient_Boosting": {
        "max_iter": [150, 250, 350, 500],
        "learning_rate": [0.02, 0.03, 0.05, 0.08, 0.1],
        "max_depth": [4, 6, 8, 12, 0],
        "l2_regularization": [0.0, 0.1, 0.5, 1.0, 5.0],
    },
}


def get_tuning_search_space(model_key: str) -> Dict[str, List[Any]]:
    """Retorna o espaço de busca de hiperparâmetros para o modelo informado."""
    if model_key not in TUNING_PARAM_DISTRIBUTIONS:
        return {}
    return {k: list(v) for k, v in TUNING_PARAM_DISTRIBUTIONS[model_key].items()}


def compute_cv_folds(n_samples: int, max_splits: int = 4) -> int:
    """Calcula quantidade segura de folds temporais conforme o tamanho do treino."""
    if n_samples < 30:
        return 2
    return max(2, min(int(max_splits), n_samples // 15))


def normalize_tuned_params(model_key: str, best_params: Dict[str, Any]) -> Dict[str, Any]:
    """Converte parâmetros do estimador sklearn de volta para o esquema do domínio."""
    normalized = dict(best_params)
    if model_key == "Hist_Gradient_Boosting" and normalized.get("max_depth") is None:
        normalized["max_depth"] = 0
    return normalized
