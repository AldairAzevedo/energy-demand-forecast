"""Redes Neurais Temporais enxutas em PyTorch CPU-only (LSTM e Temporal Fusion Transformer)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, List, Optional, Sequence

import numpy as np

from src.core.sequence_builder import (
    TemporalScaler,
    build_causal_sequences,
    build_test_sequences_with_context,
)

if TYPE_CHECKING:
    from torch import Tensor

try:
    import torch
    import torch.nn as nn
    from torch.utils.data import DataLoader, TensorDataset

    TORCH_AVAILABLE = True
except ImportError:  # pragma: no cover
    TORCH_AVAILABLE = False
    torch = None  # type: ignore[assignment]
    nn = None  # type: ignore[assignment]


if TORCH_AVAILABLE:

    class _GatedResidualBlock(nn.Module):
        """Bloco GRN compacto com skip connection e LayerNorm (base do TFT)."""

        def __init__(self, dim: int, dropout: float) -> None:
            super().__init__()
            self.fc1 = nn.Linear(dim, dim)
            self.elu = nn.ELU()
            self.fc2 = nn.Linear(dim, dim)
            self.drop = nn.Dropout(dropout)
            self.gate = nn.Linear(dim, dim)
            self.norm = nn.LayerNorm(dim)

        def forward(self, x: Tensor) -> Tensor:
            hidden = self.drop(self.fc2(self.elu(self.fc1(x))))
            gated = torch.sigmoid(self.gate(x)) * hidden
            return self.norm(x + gated)

    class LSTMForecasterNet(nn.Module):
        """Rede LSTM causal com LayerNorm e cabeça linear para previsão 1h."""

        def __init__(
            self,
            n_features: int,
            hidden_size: int = 48,
            num_layers: int = 1,
            dropout: float = 0.15,
        ) -> None:
            super().__init__()
            eff_drop = dropout if num_layers > 1 else 0.0
            self.lstm = nn.LSTM(
                input_size=n_features,
                hidden_size=hidden_size,
                num_layers=num_layers,
                batch_first=True,
                dropout=eff_drop,
            )
            self.norm = nn.LayerNorm(hidden_size)
            self.drop = nn.Dropout(dropout)
            self.head = nn.Linear(hidden_size, 1)

        def forward(self, x_seq: Tensor) -> Tensor:
            out, _ = self.lstm(x_seq)
            last_h = self.norm(out[:, -1, :])
            return self.head(self.drop(last_h)).squeeze(-1)

    class TFTForecasterNet(nn.Module):
        """Temporal Fusion Transformer enxuto (VSN + LSTM + Multi-Head Attention)."""

        def __init__(
            self,
            n_features: int,
            hidden_size: int = 48,
            num_heads: int = 4,
            dropout: float = 0.15,
        ) -> None:
            super().__init__()
            safe_heads = max(1, min(num_heads, hidden_size))
            while hidden_size % safe_heads != 0 and safe_heads > 1:
                safe_heads -= 1

            self.feature_logits = nn.Parameter(torch.zeros(n_features))
            self.input_proj = nn.Linear(n_features, hidden_size)
            self.vsn_grn = _GatedResidualBlock(hidden_size, dropout)
            self.encoder_lstm = nn.LSTM(
                input_size=hidden_size,
                hidden_size=hidden_size,
                num_layers=1,
                batch_first=True,
            )
            self.enc_norm = nn.LayerNorm(hidden_size)
            self.attn = nn.MultiheadAttention(
                embed_dim=hidden_size,
                num_heads=safe_heads,
                dropout=dropout,
                batch_first=True,
            )
            self.attn_norm = nn.LayerNorm(hidden_size)
            self.post_grn = _GatedResidualBlock(hidden_size, dropout)
            self.head = nn.Linear(hidden_size, 1)
            self.last_attn_weights: Optional[np.ndarray] = None

        def forward(self, x_seq: Tensor) -> Tensor:
            feat_weights = torch.softmax(self.feature_logits, dim=0)
            weighted_x = x_seq * feat_weights.view(1, 1, -1)
            emb = self.vsn_grn(self.input_proj(weighted_x))
            lstm_out, _ = self.encoder_lstm(emb)
            enc = self.enc_norm(emb + lstm_out)
            attn_out, attn_w = self.attn(enc, enc, enc, need_weights=True)
            if not self.training:
                self.last_attn_weights = attn_w[:, -1, :].detach().cpu().numpy().mean(axis=0)
            fused = self.attn_norm(enc + attn_out)
            refined = self.post_grn(fused[:, -1, :])
            return self.head(refined).squeeze(-1)

        def get_feature_weights(self) -> np.ndarray:
            with torch.no_grad():
                return torch.softmax(self.feature_logits, dim=0).cpu().numpy()


class SequenceNeuralRegressor:
    """Wrapper estilo scikit-learn com normalização causal, early stopping e XAI."""

    def __init__(
        self,
        arch: str = "LSTM_Temporal",
        seq_len: int = 24,
        hidden_size: int = 48,
        num_layers: int = 1,
        num_heads: int = 4,
        dropout: float = 0.15,
        epochs: int = 25,
        learning_rate: float = 0.003,
        batch_size: int = 128,
        random_state: int = 42,
    ) -> None:
        self.arch = arch
        self.seq_len = max(4, int(seq_len))
        self.hidden_size = max(16, int(hidden_size))
        self.num_layers = max(1, int(num_layers))
        self.num_heads = max(1, int(num_heads))
        self.dropout = float(dropout)
        self.epochs = max(3, int(epochs))
        self.learning_rate = float(learning_rate)
        self.batch_size = max(16, int(batch_size))
        self.random_state = int(random_state)

        self.scaler = TemporalScaler()
        self.net: Optional[Any] = None
        self.last_x_train: Optional[np.ndarray] = None
        self.best_val_loss: float = 0.0

    def _build_network(self, n_features: int) -> Any:
        if not TORCH_AVAILABLE:
            raise ImportError("PyTorch não está instalado neste ambiente.")
        if self.arch == "TFT_Temporal":
            return TFTForecasterNet(
                n_features=n_features,
                hidden_size=self.hidden_size,
                num_heads=self.num_heads,
                dropout=self.dropout,
            )
        return LSTMForecasterNet(
            n_features=n_features,
            hidden_size=self.hidden_size,
            num_layers=self.num_layers,
            dropout=self.dropout,
        )

    def fit(self, x_train: np.ndarray, y_train: np.ndarray) -> "SequenceNeuralRegressor":
        """Treina a rede neural com validação temporal (últimos 15% do treino) e early stopping."""
        if not TORCH_AVAILABLE:
            raise ImportError("PyTorch não está instalado neste ambiente.")

        torch.manual_seed(self.random_state)
        np.random.seed(self.random_state)
        self.last_x_train = x_train.copy()

        self.scaler.fit(x_train, y_train)
        x_scaled = self.scaler.transform_x(x_train)
        y_scaled = self.scaler.transform_y(y_train)
        x_seq = build_causal_sequences(x_scaled, self.seq_len)

        n_total = len(x_seq)
        val_len = max(8, int(0.15 * n_total)) if n_total >= 40 else max(1, n_total // 5)
        split_at = max(1, n_total - val_len)

        tr_ds = TensorDataset(
            torch.from_numpy(x_seq[:split_at]), torch.from_numpy(y_scaled[:split_at])
        )
        tr_loader = DataLoader(tr_ds, batch_size=self.batch_size, shuffle=False, num_workers=0)
        val_x = torch.from_numpy(x_seq[split_at:])
        val_y = torch.from_numpy(y_scaled[split_at:])

        self.net = self._build_network(x_train.shape[1])
        optimizer = torch.optim.AdamW(
            self.net.parameters(), lr=self.learning_rate, weight_decay=1e-4
        )
        criterion = nn.HuberLoss(delta=1.0)

        best_loss = float("inf")
        best_state: Optional[Dict[str, Any]] = None
        patience_left = 5

        for _ in range(self.epochs):
            self.net.train()
            for bx, by in tr_loader:
                optimizer.zero_grad()
                loss = criterion(self.net(bx), by)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.net.parameters(), 1.0)
                optimizer.step()

            self.net.eval()
            with torch.no_grad():
                val_loss = float(criterion(self.net(val_x), val_y).item())
            if val_loss < best_loss - 1e-4:
                best_loss = val_loss
                best_state = {k: v.detach().clone() for k, v in self.net.state_dict().items()}
                patience_left = 5
            else:
                patience_left -= 1
                if patience_left <= 0:
                    break

        if best_state is not None:
            self.net.load_state_dict(best_state)
        self.best_val_loss = round(best_loss, 5)
        return self

    def _predict_sequences(self, x_seq: np.ndarray) -> np.ndarray:
        if self.net is None:
            raise RuntimeError("Modelo neural precisa ser treinado antes de predizer.")
        self.net.eval()
        preds_scaled: List[np.ndarray] = []
        with torch.no_grad():
            for start in range(0, len(x_seq), 512):
                batch = torch.from_numpy(x_seq[start : start + 512])
                out = self.net(batch).cpu().numpy()
                preds_scaled.append(out)
        joined = np.concatenate(preds_scaled) if preds_scaled else np.array([], dtype=np.float32)
        return np.clip(self.scaler.inverse_y(joined), 0.0, None)

    def predict(self, x_mat: np.ndarray) -> np.ndarray:
        """Prediz sobre matriz 2D usando janelas causais."""
        x_scaled = self.scaler.transform_x(x_mat)
        return self._predict_sequences(build_causal_sequences(x_scaled, self.seq_len))

    def predict_with_context(self, x_context: np.ndarray, x_test: np.ndarray) -> np.ndarray:
        """Prediz no conjunto de teste usando o final do treino/warm-up como contexto."""
        ctx_scaled = self.scaler.transform_x(x_context)
        test_scaled = self.scaler.transform_x(x_test)
        x_seq = build_test_sequences_with_context(ctx_scaled, test_scaled, self.seq_len)
        return self._predict_sequences(x_seq)

    def get_xai_summary(self, feature_names: Sequence[str]) -> Dict[str, Any]:
        """Extrai pesos de seleção de variáveis e atenção temporal (quando TFT)."""
        summary: Dict[str, Any] = {"arch": self.arch, "seq_len": self.seq_len}
        if self.net is not None and hasattr(self.net, "get_feature_weights"):
            weights = self.net.get_feature_weights()
            paired = sorted(
                zip(feature_names, [round(float(w), 4) for w in weights]),
                key=lambda item: -item[1],
            )
            summary["top_features"] = [
                {"feature": name, "weight": weight} for name, weight in paired[:8]
            ]
        if self.net is not None and getattr(self.net, "last_attn_weights", None) is not None:
            attn = self.net.last_attn_weights
            summary["recent_attention_tail"] = [round(float(v), 4) for v in attn[-6:]]
        return summary
