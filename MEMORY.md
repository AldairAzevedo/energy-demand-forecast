# 🧠 MEMORY.md — Memória de Trabalho e Estado Ativo do Projeto (DOCUMENTO VIVO)

> 🔥 **DOCUMENTO VIVO DE ATUALIZAÇÃO MANDATÓRIA (LIVING MEMORY):**
> 1. **No Início:** Toda IA **DEVE** ler este arquivo imediatamente para obter consciência situacional instantânea de onde o projeto parou.
> 2. **A Cada Nova Tarefa:** Este arquivo **NÃO É ESTÁTICO**. Ele **DEVE SER ATUALIZADO VIVAMENTE** ao final de cada tarefa ou ciclo de trabalho, adicionando a nova atividade e rotacionando as antigas (janela deslizante de 3 a 5 itens).
> 3. **Limite Estrito:** Mantenha o arquivo sempre entre ~50 e 120 linhas (Zero Trash).

---

## 📌 1. Estado Atual do Sistema
* **Escopo Único:** Zenodo 2025 Smart Building — Previsão horária `1h` de consumo elétrico (`power (W)`) em 3 cenários (`v1_internal_split`, `v1_to_v2`, `v1_v2_to_v4`) com avaliação Multi-Critério (RMSE, MAE, R², Treino e Inferência).
* **Banco de Experimentos (`data/db/`, Schema `1.3.0`):** `active_config.json`, `best_models_registry.json` (8 modelos com `champions_by_scenario`), `experiment_runs.json` e `zenodo_forecast_results.json`.
* **Modelos & Engenharia:** `Ridge_Linear`, `Random_Forest`, `Extra_Trees`, `Hist_Gradient_Boosting`, `LSTM_Temporal`, `TFT_Temporal` (PyTorch CPU-only), `Timestral_Foundation` (Mistral Zero-Shot `Timestral-5M`/`28M` com faixa P10–P90) e `Ensemble_Stacking` (OOF `TimeSeriesSplit`), mais inércia térmica (`temp_c`), sinal intra-hora `t-1` (5 min), *clipping* $\ge 0$, Auto-Tuning (`TimeSeriesSplit`) e XAI.
* **Quality Gate:** Flake8 (0 erros, complexidade $\le 12$), Sonar Check (`scripts/sonar_check.py`: `S1192` e `S5713` com 0 warnings), Black + isort (100% formatado), Pytest (44/44 testes passando no Dev Container Linux, Python 3.12.11), `SonarSource.sonarlint-vscode` no Dev Container.
* **Regras de Git:** A IA está **PROIBIDA de fazer push** e **só faz commit quando o usuário pedir expressamente**.
* **Metadados GitHub (*About*):** `Previsão horária de consumo elétrico em Smart Buildings (Zenodo 2025) com Mistral Timestral (Foundation Model Zero-Shot + faixa P10–P90), Ensemble Stacking, Árvores, LSTM e TFT, Auto-Tuning, XAI e avaliação Multi-Critério. PGENE585 – PPGEE/UFAM.` (`Website`: `https://energy-demand-forecast-ufam.streamlit.app/`, `Topics`: `energy-forecasting`, `smart-building`, `timestral`, `foundation-models`, `zero-shot`, `machine-learning`, `ensemble`, `lstm`, `temporal-fusion-transformer`, `streamlit`, `zenodo-2025`).

---

## 🕒 2. Últimas Atividades Realizadas (Janela Deslizante: Últimas 4)

### [Atividade 5] — Nome Fixo do Volume do Dev Container
* **Data:** 19/12/2026
* **O que foi feito:** Volume `vscode-state-energy-demand-forecast` declarado em `mounts` (montado em `~/.vscode-server/data/User`) e `Dockerfile` mínimo que cria a pasta com dono `vscode`. Mesmo padrão nos dois projetos da disciplina; criação do contêiner testada com a CLI `devcontainer`.
* **Atenção:** o volume com sufixo aleatório é criado pela extensão Dev Containers e só deixa de existir com `"dev.containers.stateVolume.enabled": false` no `settings.json` do usuário, antes do rebuild.
* **Arquivos Chave:** `.devcontainer/{devcontainer.json,Dockerfile}`, `README.md`.

### [Atividade 3] — Relatório Acadêmico em DOCX e PDF + Downloads
* **Data:** 19/12/2026
* **O que foi feito:** Criado o relatório de 19 páginas no padrão UFAM/PPGEE do projeto `energy-contracting-risk` (capa, sumário, 13 tabelas, 7 figuras, 4 equações, referências e apêndices), gerado por `python -m src.ui.report` a partir dos resultados salvos. Adicionados dois botões na Central de Downloads, `pymupdf` no `requirements.txt` e `tests/test_report.py`. O PDF exige LibreOffice no Dev Container (README, seção 4.3).
* **Pontos a revisar nos slides (não alterados):** o slide 9 diz que o Timestral supera o Random Forest em `v1 → v2` (hoje 691,5 W contra 688,6 W) e que os pesos são Apache-2.0 (o README do pacote informa MIT modificada para os pesos).
* **Arquivos Chave:** `src/ui/report/`, `src/pipelines/report_data.py`, `report/`, `src/ui/app.py`, `tests/test_report.py`.

### [Atividade 2] — Auditoria de Segredos & Blindagem do `.gitignore`
* **Data:** 19/12/2026
* **O que foi feito:** Auditoria (gitleaks + busca manual) dos 59 commits das branches `main` e `versao-completa-cmu-zenodo` no GitHub público: **0 segredos expostos**, nenhum `.env`/`secrets.toml` versionado e o Timestral baixado sem token. Adicionados `.env`, `.env.*` e `.streamlit/secrets.toml` ao `.gitignore` (preventivo, sem commit).
* **Arquivos Chave:** `.gitignore`, `MEMORY.md`.

### [Atividade 0] — Integração Mistral Timestral (Zero-Shot + P10–P90) & Salto de Acurácia
* **Data:** 14/12/2026
* **O que foi feito:**
  - Integrado `Timestral_Foundation` (`src/pipelines/timestral_model.py`, `mistralai/Timestral-5M` / `28M` via `resolve/main` sem 429, Zero-Shot com covariáveis exógenas e quantis P10/P50/P90) + faixa sombreada P10–P90 no gráfico (`src/ui/charts.py`, `src/core/forecasting.py`) + controles no Laboratório (`src/ui/param_lab.py`) + opção `include_timestral` no `Ensemble_Stacking` + `tests/test_timestral.py`.
  - Mantidos todos os avanços anteriores: Tuning Temporal (`TimeSeriesSplit`), `Extra_Trees`, `Ensemble_Stacking` (`include_neural`), `LSTM`/`TFT`, XAI, `energy_mwh`, `sonar_check.py` e slides PPTX/PDF.
* **Arquivos Chave:** `src/pipelines/timestral_model.py`, `src/core/parameter_schema.py`, `src/core/forecasting.py`, `src/ui/charts.py`, `src/ui/param_lab.py`, `tests/test_timestral.py`.

* *(Compactada)* [Atividade 4] — 19/12/2026: Verificação de autoria dos 61 commits (`main` e `versao-completa-cmu-zenodo`): todos exclusivamente de Aldair Azevedo, sem coautoria. A barra lateral *Contributors* do GitHub exibe dado desatualizado; não reescrever o histórico, a pendência é com o suporte do GitHub.
* *(Compactada)* [Atividade -2] — 06/12/2026: `.cursorrules` substituído por `GEMINI.md` + commit (`GEMINI.md`).
* *(Compactada)* [Atividade -1] — 21/11/2026: Nome fixo `energy-demand-forecast` e Python 3.12 no Dev Container (`.devcontainer/devcontainer.json`).
* *(Compactada)* [Atividade 1] — 14/11/2026: Cross-Dataset (`v1`, `v2`, `v4`), gráfico Ponto de Corte + Covariáveis (`src/core/forecasting.py`, `src/ui/*`).

---

## 🎯 3. Próximos Passos & Onde Parou
* **Onde parou:** Relatório acadêmico (DOCX e PDF) e os dois botões de download prontos e validados (`44/44`) e commitados a pedido do usuário. Slides (18) inalterados.
* **Dev Container:** volume com nome fixo configurado, volume automático da extensão desativado no VS Code do usuário, contêiner reconstruído e volume antigo removido (19/12/2026). O LibreOffice foi reinstalado; um novo rebuild o remove (README, seção 4.3).
* **Segurança:** Auditoria de 19/12/2026 sem segredos expostos; `.gitignore` agora cobre `.env`, `.env.*` e `.streamlit/secrets.toml` (commit `7d460f6`).
* **Pronto para:** Reiniciar o Streamlit (`python -m streamlit run streamlit_app.py`) para uso ao vivo e, quando o usuário solicitar, realizar `git add .` + `git commit` (push manual pelo usuário).
