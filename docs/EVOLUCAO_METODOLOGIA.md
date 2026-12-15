# 📖 Evolução Metodológica & Guia de Defesa (PGENE585 — Zenodo 2025)

Este documento registra, passo a passo e em linguagem clara, **toda a trajetória técnica** percorrida desde o início do projeto até os modelos avançados (**Auto-Tuning, Ensemble Stacking, LSTM e Temporal Fusion Transformer**), explicando **o que foi feito** e **por que cada decisão foi tomada**.

---

## Parte 1 — Como Começamos e Como Chegamos à Base Sólida (Passos 1 a 6)

### Passo 1 — Definição do Problema Físico (Desafio Zenodo 2025)
- **O que foi feito:** Focamos o sistema exclusivamente na competição *2025 Competition on Electric Energy Consumption Forecast Adopting Multi-criteria Performance Metrics* (`data_v1.0.xlsx`, `data_v2.0.xlsx` e `data_v4.1..4.3`), removendo códigos legados fora do escopo.
- **Por quê:** O objetivo real em gestão de energia de um edifício inteligente (*Smart Building*) é prever com 1 hora de antecedência o consumo elétrico ativo (`power (W)`). Com essa previsão, o operador consegue calcular a **Demanda Líquida** ($P_{\text{líquida}} = P_{\text{consumo}} - P_{\text{solar}}$), antecipar a **Curva do Pato** e planejar o despacho de baterias (**BESS**).

### Passo 2 — Tratamento e Limpeza dos Dados (`src/pipelines/dataset_loader.py`)
- **O que foi feito:**
  - Os arquivos originais traziam **105.120 leituras de 5 em 5 minutos** (`v1.0`). Agregamos esses dados em **8.760 horas exatas** (`v1.0`), **960 horas** (`v2.0`) e **72 horas** (`v4`, juntando Dias 1, 2 e 3).
  - Padronizamos nomes de colunas com caracteres diferentes (ex.: `ºC` vs `˚C`) e criamos leitura resiliente com cache em disco (`_hourly_cache`).
- **Por quê:** Leituras de 5 minutos têm muito ruído instantâneo (equipamentos ligando/desligando por poucos minutos), enquanto a competição e o mercado horário operam em janelas de `1h`. Sem essa limpeza e alinhamento, os modelos aprendiam ruído em vez de tendência.

### Passo 3 — Engenharia de Atributos sem "Cola" do Futuro (`src/pipelines/zenodo_pipeline.py`)
- **O que foi feito:** Separamos claramente **Hiperparâmetros de ML** (o que ajustamos) de **Covariáveis Exógenas** (leituras físicas reais dos sensores):
  - **Memória do Consumo (*Lags*):** mostramos ao modelo quanto o prédio consumiu há 1h, 2h, 3h, 24h (ontem à mesma hora), 48h e 168h (semana passada à mesma hora), além de médias e desvios móveis calculados apenas com dados passados (`shift(1)`).
  - **Relógio Circular (`hour_sin`, `hour_cos`):** em vez de usar a hora como número solto (`0..23`), colocamos a hora em um círculo para que o modelo entenda que **23h é vizinha de 00h**.
  - **Sensores Externos:** temperatura (`temp_c`), geração solar fotovoltaica (`gen_w`) e grandezas elétricas da hora anterior (`voltage_lag_1`, `amperage_lag_1`).
- **Por quê:** Se usássemos dados da própria hora `t` sem defasagem, cometeríamos *data leakage* ("dar cola da prova"), inflando a nota artificialmente sem funcionar na vida real.

### Passo 4 — Escolha dos 3 Modelos Matemáticos Iniciais
- **O que foi feito:** Escolhemos três abordagens clássicas e complementares:
  1. **`Ridge_Linear` (Baseline Linear):** traça uma equação linear suavizada; é ultrarrápido (~1–9 ms) e ótimo para relações proporcionais.
  2. **`Random_Forest` (Floresta Aleatória):** cria dezenas de árvores de decisão independentes e tira a média; lida bem com relações não-lineares.
  3. **`Hist_Gradient_Boosting` (Boosting em Histogramas):** constrói árvores em sequência onde cada árvore aprende a corrigir os erros da anterior; costuma ser o estado da arte em tabelas.
- **Por quê:** Precisávamos de uma régua justa: comparar uma linha reta (`Ridge`) contra votação paralela (`Random Forest`) e correção sequencial (`HistGradientBoosting`).

### Passo 5 — Como Testamos Sem Trapacear (`src/core/forecasting.py`)
- **O que foi feito:** Criamos **3 cenários oficiais com Ponto de Corte Temporal**:
  - `v1_internal_split`: treina no passado de `v1` e testa no futuro inédito de `v1`.
  - `v1_to_v2`: treina em 100% de `v1` (1 ano) e testa em `v2` (40 dias inéditos), usando as primeiras horas de `v2` apenas para "aquecer" a memória (*warm-up*) sem olhar o futuro.
  - `v1_v2_to_v4`: treina em `v1 + v2` e testa nos Dias 2–3 de `v4` (usando apenas hora, temperatura e memória `<= 24h`, pois `v4` não possui solar nem tensão/corrente).
- **Por quê:** Embaralhar horas aleatoriamente misturaria passado e futuro; o corte cronológico prova que o modelo realmente generaliza para dias novos.

### Passo 6 — Avaliação Multi-Critério & Diagnóstico por Turno (`src/core/diagnostics.py`)
- **O que foi feito:** Criamos uma nota composta **Multi-Critério Zenodo (0–100)**: `80%` Acurácia (`RMSE + MAE + R²`), `15%` Equilíbrio Treino–Teste (penaliza decoro/overfitting) e `5%` Velocidade.
- **Diagnóstico Antes da Nova Feature:** No cenário interno `v1`, `Hist_Gradient_Boosting` alcançou **$R^2 = 0{,}935$** e **RMSE = 271,35 W** (na madrugada o acerto dentro de 200 W já passava de **95%**). Porém, nos turnos da **Manhã (`06h–11h`)** e **Tarde (`12h–17h`)**, os picos repentinos de carga geravam os maiores erros, e no teste cross-dataset (`v1 → v2`) modelos individuais ainda oscilavam bastante (**RMSE 640–687 W**).

---

## Parte 2 — O Salto de Acurácia (Fases 1 a 4 Implementadas)

Para extrair o máximo possível de precisão sem *data leakage*, implementamos 4 evoluções estruturadas:

### Fase 1 — Engenharia Física Extra & Auto-Ajuste Fino (`TimeSeriesSplit`)
- **Novos Atributos Físicos Causais:**
  - **Inércia & Gradiente Térmico (`temp_diff_1h`, `temp_roll_mean_6h`, `temp_diff_24h`):** mede se o prédio está esquentando/esfriando rápido e se hoje está mais quente que ontem à mesma hora (100% compatível com `v4`).
  - **Dinâmica Intra-Hora de 5 minutos (`power_last_5min_lag_1`, `power_intra_slope_lag_1`):** em vez de olhar apenas a média da hora anterior, captura se o consumo estava **subindo ou descendo** nos últimos minutos de `t-1` para antecipar viradas de turno.
  - **Restrição Física (`power >= 0`):** impede fisicamente qualquer previsão negativa de consumo.
- **Auto-Tuning Temporal (`src/pipelines/tuner.py`):** busca automática de hiperparâmetros (`RandomizedSearchCV` com `TimeSeriesSplit`) exclusivamente dentro dos dados de treino.

### Fase 2 — Diversidade com `Extra_Trees` & `Ensemble_Stacking` ("Sabedoria da Multidão")
- **O que foi feito:** Adicionamos `Extra_Trees` (árvores com cortes aleatórios que reduzem variância) e criamos o **`TemporalEnsembleRegressor`** (`src/core/ensemble.py`).
- **Como funciona para um leigo:** Em vez de apostar em um único especialista, treinamos 4 especialistas diferentes (`Ridge`, `Random Forest`, `Extra Trees` e `HistGradientBoosting`) em blocos cronológicos (`TimeSeriesSplit` *out-of-fold*) e um **Meta-Modelo** aprende a combinar as respostas de cada um conforme a hora do dia (`hour_sin`, `hour_cos`).
- **Ganho Real Observado (`v1 → v2`, `run_0010`):**
  - Modelos individuais em `v1 → v2`: `Random_Forest` (**686,6 W**), `Hist_Gradient_Boosting` (**656,0 W**), `Ridge_Linear` (**640,0 W**), `Extra_Trees` (**630,6 W**).
  - **`Ensemble_Stacking`:** baixou o erro para **RMSE = 580,6 W** — o **menor erro absoluto** entre todos os modelos, reduzindo o RMSE em **50 a 106 W** frente aos modelos individuais!

### Fase 3 — Redes Neurais Temporais (`LSTM_Temporal` e `TFT_Temporal`)
- **O que foi feito:** Implementamos em **PyTorch CPU-only** (`src/pipelines/neural_models.py` + `src/core/sequence_builder.py`):
  - **`LSTM_Temporal`:** rede recorrente com memória de curto/longo prazo que lê a sequência contínua das últimas `seq_len` horas (`<= 24h` em `v4`) em vez de linhas isoladas.
  - **`TFT_Temporal` (*Temporal Fusion Transformer*):** combina seleção automática de variáveis (*Gated Residual Network*), codificador LSTM e **Atenção Multi-Cabeça** (*Multi-Head Attention*), permitindo inspecionar quais atributos mais pesaram na decisão (**XAI**).
- **Por que comparar com modelos tabulares:** Redes neurais brilham quando há grandes volumes sequenciais, enquanto árvores/boosting e ensembles tabulares costumam dominar séries horárias médias (~8.760 h) com menor custo computacional — mostrar essa comparação empírica lado a lado comprova rigor científico na defesa.

### Fase 4 — Explicabilidade (XAI), Eficiência Energética, Mistral Timestral & Central de Downloads
- **O que foi feito:** Painel **XAI** na aba *Diagnóstico* (pesos do Ensemble + variáveis selecionadas pelo TFT), opções **`include_neural`** e **`include_timestral`** (ativadas por padrão) no `Ensemble_Stacking` (unindo tabulares + LSTM + TFT + Timestral no Stacking OOF), integração do modelo fundacional *open-weight* **Mistral Timestral** (`Timestral_Foundation` — família `Timestral-5M` Apache-2.0 / `28M` / `123M` / `209M`, usando `5M` por padrão em CPU com covariáveis e **faixa de confiança P10–P90** no gráfico), refinamentos de UX (inicialização focada no **1º Campeão + Timestral**, legenda ordenada com P10–P90 sempre após o Timestral, tooltips didáticos nos 8 modelos, `use_generation=False` por padrão e logs duplos no Terminal de Execução e `stdout`), medição de **Eficiência Energética Computacional (`energy_mwh`)** nos 3 pilares oficiais Zenodo, seletor entre **🎯 Maior Acurácia (Menor RMSE / MAE)** e **⚖️ Multi-Critério Oficial**, Schema `1.3.0` no banco JSON (`data/db/`), apresentação didática atualizada (`presentation/slides_apresentacao.pptx` e `.pdf`) e sincronização completa da **Central de Downloads**.
