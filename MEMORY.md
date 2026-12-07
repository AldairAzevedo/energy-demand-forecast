# 🧠 MEMORY.md — Memória de Trabalho e Estado Ativo do Projeto (DOCUMENTO VIVO)

> 🔥 **DOCUMENTO VIVO DE ATUALIZAÇÃO MANDATÓRIA (LIVING MEMORY):**
> 1. **No Início:** Toda IA **DEVE** ler este arquivo imediatamente para obter consciência situacional instantânea de onde o projeto parou.
> 2. **A Cada Nova Tarefa:** Este arquivo **NÃO É ESTÁTICO**. Ele **DEVE SER ATUALIZADO VIVAMENTE** ao final de cada tarefa ou ciclo de trabalho, adicionando a nova atividade e rotacionando as antigas (janela deslizante de 3 a 5 itens).
> 3. **Limite Estrito:** Mantenha o arquivo sempre entre ~50 e 120 linhas (Zero Trash).

---

## 📌 1. Estado Atual do Sistema
* **Escopo Único:** Zenodo 2025 Smart Building — Previsão horária `1h` de consumo elétrico (`power (W)`) em 3 cenários (`v1_internal_split`, `v1_to_v2`, `v1_v2_to_v4`) com avaliação Multi-Critério (RMSE, MAE, R², Treino e Inferência).
* **Banco de Experimentos (`data/db/`, Schema `1.3.0`):** `active_config.json`, `best_models_registry.json` (7 modelos com `champions_by_scenario`), `experiment_runs.json` e `zenodo_forecast_results.json` (`run_0010` atualizada).
* **Modelos & Engenharia:** `Ridge_Linear`, `Random_Forest`, `Extra_Trees`, `Hist_Gradient_Boosting`, `LSTM_Temporal`, `TFT_Temporal` (PyTorch CPU-only) e `Ensemble_Stacking` (OOF `TimeSeriesSplit`), mais inércia térmica (`temp_c`), sinal intra-hora `t-1` (5 min), *clipping* $\ge 0$, Auto-Tuning (`TimeSeriesSplit`) e XAI.
* **Quality Gate:** Flake8 (0 erros, complexidade $\le 12$), Sonar Check (`scripts/sonar_check.py`: `S1192` e `S5713` com 0 warnings), Black + isort (100% formatado), Pytest (29/29 testes passando no Dev Container Linux, Python 3.12.11), `SonarSource.sonarlint-vscode` no Dev Container.
* **Regras de Git:** A IA está **PROIBIDA de fazer push** e **só faz commit quando o usuário pedir expressamente**.
* **Metadados GitHub (*About*):** `Previsão horária (1h) de consumo elétrico em Smart Buildings (Zenodo 2025) com Ridge, Random Forest, Extra Trees, HistGradientBoosting, Ensemble Stacking, LSTM e TFT, Auto-Tuning (TimeSeriesSplit), XAI e avaliação Multi-Critério (Acurácia, Tempo e Energia mWh). PGENE585 – PPGEE/UFAM.` (`Website`: `https://energy-demand-forecast-ufam.streamlit.app/`, `Topics`: `energy-forecasting`, `smart-building`, `machine-learning`, `ensemble`, `lstm`, `temporal-fusion-transformer`, `streamlit`, `zenodo-2025`).

---

## 🕒 2. Últimas Atividades Realizadas (Janela Deslizante: Últimas 3)

### [Atividade 0] — Salto de Acurácia: Tuning Temporal, Ensemble, LSTM/TFT, XAI & Slides Didáticos
* **Data:** 06/12/2026
* **O que foi feito:**
  - **Fase 1:** Inércia térmica (`temp_diff_1h`, `temp_roll_mean_6h`, `temp_diff_24h`), sinal intra-hora 5 min `t-1` (`dataset_loader.py`), *clipping* $\ge 0$ e `HyperparameterTuner` com `TimeSeriesSplit` (`src/core/tuning.py`, `src/pipelines/tuner.py`, botão no Laboratório).
  - **Fase 2:** `Extra_Trees` e `TemporalEnsembleRegressor` (`src/core/ensemble.py`, `Context-Aware Stacking` OOF com opção `include_neural` para unir LSTM/TFT); em `v1_to_v2` (`run_0010`), `Ensemble_Stacking` reduziu o RMSE para **580,6 W** (vs 630,6–686,6 W individuais).
  - **Fase 3:** `SequenceNeuralRegressor` com `LSTM_Temporal` e `TFT_Temporal` em PyTorch CPU-only (`src/core/sequence_builder.py`, `src/pipelines/neural_models.py`, `requirements.txt`), com `seq_len <= 24h` em `v4`.
  - **Fase 4:** Painel XAI no Diagnóstico (`src/ui/param_lab.py`), Schema `1.3.0`, [`docs/EVOLUCAO_METODOLOGIA.md`](docs/EVOLUCAO_METODOLOGIA.md), slides didáticos PPTX+PDF (`presentation/gerar_slides.py`), Central de Downloads (`src/ui/app.py`), medição de **Eficiência Energética (`energy_mwh`)** nos 3 pilares oficiais e seletor **`Maior Acurácia (Menor RMSE / MAE)`** vs `Multi-Critério Oficial Zenodo`.
* **Arquivos Chave:** `src/core/*`, `src/pipelines/*`, `src/ui/*`, `docs/EVOLUCAO_METODOLOGIA.md`, `presentation/*`, `tests/test_tuning.py`, `tests/test_ensemble.py`, `tests/test_neural_models.py`.

### [Atividade -2] — Substituição de `.cursorrules` por `GEMINI.md` e Commit
* **Data:** 06/12/2026
* **O que foi feito:** Removido `.cursorrules`, adicionado `GEMINI.md` como guia de entrada para Gemini/Antigravity, e realizado `git add .` + `git commit` conforme solicitação do usuário (sem `git push`, respeitando a Regra 05).
* **Arquivos Chave:** `GEMINI.md`, `.cursorrules` (removido), `MEMORY.md`.

* *(Compactada)* [Atividade -1] — 21/11/2026: Nome fixo `energy-demand-forecast` e Python 3.12 no Dev Container (`.devcontainer/devcontainer.json`).
* *(Compactada)* [Atividade 1] — 14/11/2026: Cross-Dataset (`v1`, `v2`, `v4`), gráfico Ponto de Corte + Covariáveis (`src/core/forecasting.py`, `src/ui/*`).

---

## 🎯 3. Próximos Passos & Onde Parou
* **Onde parou:** Fases 1 a 4 concluídas (Domínio, Auto-Tuning, ExtraTrees, Ensemble Stacking, LSTM, TFT, XAI, Slides PPTX/PDF, Metodologia e Central de Downloads) e validadas no Quality Gate (`27 passed`, `flake8` 0 erros).
* **Pronto para:** Reiniciar o Streamlit (`python -m streamlit run streamlit_app.py`) para uso ao vivo e, quando o usuário solicitar, realizar `git add .` + `git commit` (push manual pelo usuário).
