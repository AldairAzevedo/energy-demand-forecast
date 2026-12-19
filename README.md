# Sistema Monolítico Full Stack de Previsão de Consumo Elétrico (Zenodo 2025)

[![Python](https://img.shields.io/badge/Python-3.12-3776AB.svg?style=flat&logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Security: Policy](https://img.shields.io/badge/Security-Policy-brightgreen.svg)](SECURITY.md)
[![Code Style: Black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)
[![Imports: isort](https://img.shields.io/badge/%20imports-isort-%231674b1?style=flat&square)](https://pycqa.github.io/isort/)
[![Linter: Flake8](https://img.shields.io/badge/linter-flake8-green.svg)](https://flake8.pycqa.org/)
[![Tests: Pytest](https://img.shields.io/badge/tests-pytest-blue.svg)](https://docs.pytest.org/)

Aplicação acadêmica monolítica desenvolvida para a disciplina **PGENE585 – Transição Energética Sustentável e Mercados de Energia**, com foco exclusivo no desafio **Zenodo Smart Building (2025)** — combinando ML Clássico, **Ensemble Stacking**, Deep Learning (**LSTM** e **TFT**) e o modelo fundacional *open-weight* **Mistral Timestral** (*Zero-Shot* com faixa de confiança **P10–P90**).

---

## 1. Visão Geral da Arquitetura

O sistema implementa uma arquitetura **monolítica moderna 100% em Python**, combinando Programação Orientada a Objetos (**POO**), princípios **SOLID**, design limpo (**Clean Code**) e uma interface reativa em **Streamlit + Plotly**.

```
energy-demand-forecast/
├── .githooks/                # Hooks pré-commit e pré-push para garantia de qualidade
├── data/
│   ├── baseline/zenodo/      # Cópia protegida do dataset original oficial
│   ├── db/                   # Persistência JSON (active_config, best_models_registry, experiment_runs, zenodo_forecast_results)
│   └── zenodo/               # Datasets da Competição Zenodo 2025
├── docs/                     # Documentação e enunciado (zenodo.pdf)
├── presentation/             # Apresentação em slides (PPTX e PDF)
├── report/                   # Relatório acadêmico (DOCX e PDF) gerado por src/ui/report
├── results/                  # Figuras renderizadas em 300 DPI para publicação
├── rules/                    # Diretrizes obrigatórias de governança para IAs (SOLID, Clean Code, Git)
├── scripts/                  # Scripts utilitários de formatação e verificação de qualidade
├── src/
│   ├── core/                 # Domínio: métricas, diagnóstico, tuning, ensemble, sequências 3D e esquema
│   ├── pipelines/            # Carga cross-dataset, ZenodoPipeline, HyperparameterTuner, LSTM/TFT, Timestral e CLI
│   ├── ui/                   # Dashboard Streamlit, Laboratório (Auto-Tuning + XAI), gráficos Plotly e relatório acadêmico (report/)
│   └── utils/                # I/O atômico JSON, banco de experimentos (Schema 1.3.0) e leitura resiliente
├── tests/                    # Suíte completa de testes unitários e de integração (44 testes)
├── streamlit_app.py          # Ponto de entrada para Streamlit Community Cloud
├── .flake8                   # Configuração do linter estático e complexidade Sonar
├── pyproject.toml            # Configuração unificada do Black, isort e pytest
├── requirements.txt          # Dependências do projeto
├── MEMORY.md                 # Memória persistente de atividades recentes (rolling buffer)
└── README.md                 # Este guia de operação
```

---

## 2. Pipeline Zenodo Smart Building & Banco de Experimentos (`data/db/`)

Todos os resultados do último treino (`zenodo_forecast_results.json`), o estado configurável, o histórico de experimentos e os campeões são persistidos de forma atômica em `data/db/`:

- **Validação Cross-Dataset com Ponto de Corte Temporal (`src/core/forecasting.py` & `src/pipelines/dataset_loader.py`):**
  - Leitores resilientes para `data_v1.0.xlsx` (`8.760 h`), `data_v2.0.xlsx` (`960 h`, normalizando `ºC` e `˚C`) e `data_v4.1..4.3` (`72 h` de previsão climática + consumo real), mantendo horizonte estrito de **`1h` (passo único)** e *warm-up* causal sem vazamento (*data leakage*).
  - **3 Cenários Oficiais no Topo do Painel:** `v1.0 Split Interno (80/20)`, `Treino v1.0 → Teste v2.0` e `Treino v1+v2 → Teste v4 Oficial` (este último restringindo automaticamente atributos compatíveis com `v4`: `time`, `temp_c` e memória `≤ 24 h`).
- **Hiperparâmetros de ML vs. Covariáveis (`src/core/parameter_schema.py`):**
  - _Hiperparâmetros de ML (Configuráveis):_ Engenharia Temporal (`power_lags`, `rolling_mean_windows`, `rolling_std_windows`, `hour_sin/cos`, `hour_raw`, inércia térmica `temp_diff_1h`/`temp_roll_mean_6h`/`temp_diff_24h`, tendência intra-hora `t-1`), Auto-Tuning Temporal (`TimeSeriesSplit`) e Hiperparâmetros do Algoritmo (`Ridge`, `Random Forest`, `Extra Trees`, `HistGradientBoosting`, `LSTM_Temporal`, `TFT_Temporal`, `Timestral_Foundation` Zero-Shot da Mistral AI, `Ensemble_Stacking`).
  - _Covariáveis Exógenas (Imutáveis — On/Off):_ temperatura externa (`temp_c`), geração solar FV (`gen_w`) e grandezas elétricas defasadas (`voltage_lag_1`, `amperage_lag_1`); `power (W)` permanece sempre como alvo imutável (`y`), com *clipping* físico $\ge 0$.
- **Modelos Avaliados, XAI, Campeões por Cenário & Limpeza (`src/core/diagnostics.py`, `src/utils/experiment_db.py`):** 8 modelos (`Ridge_Linear`, `Random_Forest`, `Extra_Trees`, `Hist_Gradient_Boosting`, `LSTM_Temporal`, `TFT_Temporal`, `Timestral_Foundation` Zero-Shot da Mistral AI com faixa de confiança P10–P90, `Ensemble_Stacking` com `include_neural=True` e `include_timestral=True` por padrão) avaliados em Treino e Teste com **Eficiência Energética (`energy_mwh`)**, seletor entre **🎯 Maior Acurácia (Menor RMSE / MAE)** e **⚖️ Multi-Critério Oficial Zenodo (0–100)**, gráfico inicializando focado no **1º Campeão + Timestral** com legenda ordenada e tooltips explicativos, `use_generation=False` por padrão, painel **XAI**, seleção isolada por `evaluation_scenario` e compactação de histórico (`🧹 Limpar Histórico`). Toda a trajetória metodológica está documentada em [`docs/EVOLUCAO_METODOLOGIA.md`](docs/EVOLUCAO_METODOLOGIA.md).

---

## 3. Instalação e Configuração

### 3.1. Ambiente Recomendado: Dev Container (Docker)

O repositório inclui [`.devcontainer/devcontainer.json`](.devcontainer/devcontainer.json) e um `Dockerfile` mínimo: imagem `mcr.microsoft.com/devcontainers/python:1-3.12-bookworm` (Debian 12 + **Python 3.12**), extensões Python/Pylance/SonarLint (`python.defaultInterpreterPath` e `extraPaths` pré-configurados) e instalação automática do `requirements.txt` na criação do contêiner. A porta **8501** (Streamlit) é encaminhada para o host e o contêiner recebe o nome fixo **`energy-demand-forecast`** (`runArgs`), facilitando comandos como `docker exec -it energy-demand-forecast bash`.

```bash
# VS Code: Ctrl+Shift+P -> "Dev Containers: Reopen in Container"
# ou pela CLI oficial (npm install -g @devcontainers/cli):
devcontainer up --workspace-folder .
```

O estado do VS Code no contêiner (histórico local e armazenamento das extensões) fica no volume **`vscode-state-energy-demand-forecast`**, que sobrevive ao rebuild. A extensão Dev Containers também cria, por padrão, um volume próprio com sufixo aleatório (`vscode-state-energy-demand-forecast-<hash>`), e esse nome não é configurável. Para ficar só com o volume de nome fixo, adicione ao `settings.json` **do usuário** no VS Code, antes do rebuild:

```json
"dev.containers.stateVolume.enabled": false
```

O Streamlit **não** sobe automaticamente; execute-o quando precisar (seção 4.1). Após alterar o `requirements.txt` ou a pasta `.devcontainer/`, use **Dev Containers: Rebuild Container**.

### 3.2. Instalação Manual

```bash
pip install -r requirements.txt
```

---

## 4. Como Executar a Aplicação

### 4.1. Dashboard Web Interativo (Streamlit)

```bash
python -m streamlit run streamlit_app.py
```

A interface carregará com 2 módulos de navegação:

1. **Previsão de Consumo (Zenodo 2025):** Seletor de cenários no topo (`v1.0`, `v1 → v2`, `v1+v2 → v4`) com indicador da **`run_XXXX` ativa**, gráfico principal no estilo **Ponto de Corte Temporal** (Contexto Pré-Corte à esquerda + previsão `1h` à direita + switches de **Covariáveis** abaixo), tabela Multi-Critério e **Bancada de Pesquisa** em 3 abas (**Diagnóstico**, **Laboratório de Parâmetros** e **Histórico & Comparação** com *backdrop* unificado de processamento e botão `🧹 Limpar Histórico (Manter Só Campeão)`).
2. **Auditoria Técnica (JSON):** Consulte a tabela de campeões por critério (`best_models_registry.json`), o histórico completo (`experiment_runs.json`) e inspecione os JSONs completos do pipeline usando exclusivamente os dados oficiais do desafio.

### 4.2. Executar via Terminal (CLI)

```bash
# Executa o pipeline Zenodo
python -m src.pipelines.cycle_manager --run-all

# Verifica a integridade do JSON gerado
python -m src.pipelines.cycle_manager --check
```

### 4.3. Gerar o Relatório Acadêmico (DOCX e PDF)

O relatório usa os resultados já salvos em `data/db/`, sem treinar novamente, e grava `report/Relatorio_PGENE585_Aldair_Azevedo.docx` e `.pdf`. Os dois arquivos estão na **Central de Downloads** do aplicativo. A conversão para PDF usa o LibreOffice, instalado uma vez no Dev Container:

```bash
sudo apt-get update && sudo apt-get install -y --no-install-recommends libreoffice-writer libreoffice-math fonts-liberation
python -m src.ui.report
```

Se novos resultados contradisserem o texto (por exemplo, outro modelo com o menor RMSE), a geração para e informa qual afirmação revisar em `src/ui/report/`.

---

## 5. Qualidade de Código, Linting, Formatação e Testes (SonarQube Ready)

O projeto adota uma esteira completa de engenharia de software para garantir conformidade estrita com o **SonarQube**, **PEP 8** e cobertura de **testes automatizados**.

### 5.1. Ferramentas Utilizadas

| Ferramenta   | Propósito Técnico                                                                                                   |
| :----------- | :------------------------------------------------------------------------------------------------------------------ |
| **`black`**  | Formatador determinístico de código (estilo Prettier para Python), configurado para 100 caracteres.                 |
| **`isort`**  | Organizador e ordenador semântico de imports em blocos (built-in, terceiros e locais).                              |
| **`flake8`** | Linter estático que verifica aderência à PEP 8 e penaliza complexidade ciclomática elevada (`max-complexity = 12`). |
| **`sonar_check`** | Script AST (`scripts/sonar_check.py`) que bloqueia literais duplicados (`S1192`), exceções redundantes (`S5713`), `DataLoader` sem `num_workers` (`S6983`), `dict()` (`S7498`) e ternários aninhados (`S3358`). |
| **`pytest`** | Framework de testes unitários (cálculo de métricas) e testes de integração (execução do pipeline).                  |

---

### 5.2. Comandos Disponíveis para o Desenvolvedor

#### 🎨 1. Formatar Código Automaticamente

Aplica o `isort` e o `black` em todos os módulos Python do projeto em um único comando:

```bash
python scripts/format_code.py
```

#### 🔍 2. Verificar Quality Gate Completo (Sem Modificar Arquivos)

Executa a validação de imports, formatação, análise estática e todos os testes:

```bash
python scripts/verify_quality.py
```

#### 🧪 3. Executar Apenas os Testes Automatizados

```bash
python -m pytest tests/ -v
```

#### 📋 4. Executar Apenas o Linter Estático (Flake8)

```bash
python -m flake8 src/ tests/ presentation/ scripts/ streamlit_app.py
```

---

### 5.3. Automação de Qualidade no Git (Pre-Commit & Pre-Push Hooks)

Para garantir que nenhum código com erro de sintaxe, complexidade excessiva ou falha em testes seja gravado ou enviado ao GitHub, configuramos dois **Git Hooks automatizados**:

```mermaid
flowchart TD
    subgraph CommitFlow ["Fluxo Local: git commit"]
        COMMIT["git commit"] --> HOOK_C[".githooks/pre-commit"]
        HOOK_C --> CHECK_C["python scripts/verify_quality.py"]
        CHECK_C -->|Falha| BLOCK_C["❌ Commit Cancelado"]
        CHECK_C -->|100% OK| ALLOW_C["✅ Commit Realizado"]
    end

    subgraph PushFlow ["Fluxo Remoto: git push"]
        PUSH["git push"] --> HOOK_P[".githooks/pre-push"]
        HOOK_P --> CHECK_P["python scripts/verify_quality.py"]
        CHECK_P -->|Falha| BLOCK_P["❌ Push Cancelado"]
        CHECK_P -->|100% OK| ALLOW_P["🚀 Envio ao GitHub Autorizado"]
    end
```

- **Pre-Commit Hook (`.githooks/pre-commit`):** Executa automaticamente a cada `git commit`, validando `isort`, `black`, `flake8` e `pytest`. Se houver falha, o commit é abortado imediatamente.
- **Pre-Push Hook (`.githooks/pre-push`):** Executa automaticamente a cada `git push`, servindo como segunda barreira de proteção antes do código atingir o repositório remoto no GitHub.
- **Ativação dos Hooks:**
  ```bash
  git config core.hooksPath .githooks
  ```

---

## 6. Governança e Regras para IAs

As diretrizes detalhadas de arquitetura, POO com SOLID, Zero Trash, testes e controle de versão estão formalizadas no diretório [`rules/`](rules/README.md) e no ponto de entrada [`AGENTS.md`](AGENTS.md):

- [`rules/01_ARCHITECTURE_SOLID.md`](rules/01_ARCHITECTURE_SOLID.md): Arquitetura monolítica em camadas e SOLID.
- [`rules/02_CLEAN_CODE_ZERO_TRASH.md`](rules/02_CLEAN_CODE_ZERO_TRASH.md): Clean Code, legibilidade e política de zero resíduos.
- [`rules/03_SONARQUBE_AND_QUALITY.md`](rules/03_SONARQUBE_AND_QUALITY.md): Conformidade SonarQube e complexidade ciclomática.
- [`rules/04_TESTING_STANDARDS.md`](rules/04_TESTING_STANDARDS.md): Testes unitários e de integração obrigatórios.
- [`rules/05_GIT_AND_COMMIT_POLICY.md`](rules/05_GIT_AND_COMMIT_POLICY.md): Conventional Commits e **proibição total de push pela IA**.
- [`rules/06_DOCUMENTATION_EVOLUTION.md`](rules/06_DOCUMENTATION_EVOLUTION.md): **Evolução mandatória do README.md** a cada mudança.
- [`rules/07_AGENT_MEMORY_POLICY.md`](rules/07_AGENT_MEMORY_POLICY.md): **Memória Viva (Living Memory & Rolling Buffer)** via [`MEMORY.md`](MEMORY.md) com atualização mandatória a cada tarefa.

---

## 7. Licença e Autor

- **Licença:** [MIT](LICENSE) © 2026 Aldair da Silva Azevedo.
- **Autor:** **Aldair da Silva Azevedo** ([LinkedIn](https://www.linkedin.com/in/aldair-azevedo/) | [GitHub](https://github.com/AldairAzevedo)).
