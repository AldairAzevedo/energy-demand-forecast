"""Seções de introdução, dados e metodologia do relatório."""

from typing import Any, Dict, List

from src.core.parameter_schema import MODEL_KEYS
from src.pipelines.report_data import DatasetProfile, ReportData
from src.ui.report.docx_builder import ReportBuilder
from src.ui.report.equations import ACCURACY_METRICS, SCORE
from src.ui.report.figures import daily_profile, short_name
from src.ui.report.theme import BLUE, number

DATA_SOURCE = "Dados de Gomes et al. (2025)."
DATASET_LABELS = {"v1": "v1.0 (1 ano)", "v2": "v2.0 (40 dias)", "v4": "v4 (3 dias)"}
_MODEL_SUMMARIES = {
    "Ridge_Linear": (
        "Linear",
        "Regressão linear com penalização L2 (HOERL; KENNARD, 1970). É a referência mais simples.",
    ),
    "Random_Forest": (
        "Árvores",
        "Média de árvores treinadas em amostras diferentes dos dados (BREIMAN, 2001).",
    ),
    "Extra_Trees": (
        "Árvores",
        "Árvores com pontos de corte sorteados, o que reduz a variância (GEURTS; ERNST; "
        "WEHENKEL, 2006).",
    ),
    "Hist_Gradient_Boosting": (
        "Árvores",
        "Árvores em sequência, em que cada uma corrige o erro das anteriores.",
    ),
    "LSTM_Temporal": (
        "Rede neural",
        "Rede recorrente que lê as últimas 24 h em ordem (HOCHREITER; SCHMIDHUBER, 1997).",
    ),
    "TFT_Temporal": (
        "Rede neural",
        "Versão enxuta do Temporal Fusion Transformer, com pesos por variável, LSTM e atenção "
        "(LIM et al., 2021).",
    ),
    "Timestral_Foundation": (
        "Fundacional",
        "Transformer pré-treinado de 5 milhões de parâmetros, usado sem ajuste aos dados do "
        "edifício (MISTRAL AI, 2026).",
    ),
    "Ensemble_Stacking": (
        "Combinação",
        "Um Ridge aprende a combinar os outros sete modelos e a hora do dia (WOLPERT, 1992).",
    ),
}


def introduction(builder: ReportBuilder) -> None:
    """Problema, justificativa e objetivos."""
    builder.heading("1 INTRODUÇÃO", new_page=True)
    builder.heading("1.1 Contexto e problema", level=2)
    builder.paragraph(
        "A expansão das fontes solar e eólica torna a oferta de energia mais variável e aumenta a "
        "importância de conhecer a demanda com antecedência. Em um edifício, a previsão de consumo "
        "permite antecipar picos de carga, planejar a contratação de demanda e coordenar o uso da "
        "geração fotovoltaica local."
    )
    builder.paragraph(
        "Prever a carga de um único prédio é mais difícil do que prever a de uma cidade. O "
        "consumo depende de poucos equipamentos e de poucas pessoas, e por isso oscila bastante "
        "de uma hora para outra. Este trabalho trata desse problema com os dados da 2025 "
        "Competition on Electric Energy Consumption Forecast Adopting Multi-criteria Performance "
        "Metrics, organizada pelo GECAD, do Instituto Politécnico do Porto (GOMES et al., 2025)."
    )
    builder.heading("1.2 Objetivos", level=2)
    builder.paragraph(
        "O objetivo geral é prever a potência elétrica média de um edifício inteligente uma hora "
        "à frente e comparar modelos por acurácia, tempo de execução e energia computacional. Os "
        "objetivos específicos são:"
    )
    builder.bullets(
        [
            "transformar as medições de 5 minutos em uma série horária consistente;",
            "construir atributos que usem o consumo apenas de horas já encerradas;",
            "comparar oito modelos, do linear ao fundacional, em três cenários de teste;",
            "medir quanto cada modelo melhora a previsão ingênua que repete a última hora;",
            "avaliar se a acurácia adicional compensa o custo computacional.",
        ]
    )


def dataset(builder: ReportBuilder, data: ReportData) -> None:
    """Descrição, tratamento e perfil das bases."""
    builder.heading("2 DADOS")
    builder.heading("2.1 Bases utilizadas", level=2)
    builder.paragraph(
        "A competição publicou medições reais de um edifício inteligente: potência consumida, "
        "tensão, corrente, geração fotovoltaica e temperatura externa. As versões v1.0 e v2.0 têm "
        "leituras a cada 5 minutos. A v4 é horária e traz a previsão de temperatura e o consumo "
        "real de cada dia, sem geração, tensão ou corrente. A Tabela 1 resume as três bases "
        "depois do tratamento."
    )
    builder.table(
        "Características das bases horárias",
        ["Característica", *DATASET_LABELS.values()],
        _dataset_rows(list(data.profiles.values())),
        widths_cm=(5.8, 3.4, 3.4, 3.4),
        note=DATA_SOURCE,
    )
    builder.heading("2.2 Tratamento", level=2)
    first = data.profiles["v1"]
    builder.paragraph(
        f"As {number(first.raw_samples, 0)} leituras da v1.0 foram agrupadas de 12 em 12, pela "
        f"média, e formaram {number(first.hours, 0)} horas. A média horária reduz o efeito de "
        "acionamentos curtos, como o de um compressor que liga por 5 minutos, e coincide com o "
        "horizonte da previsão. Como cada ponto cobre uma hora, a potência média em W equivale "
        "numericamente à energia em Wh."
    )
    builder.paragraph(
        "Os nomes das colunas foram padronizados, pois o símbolo de grau muda entre os arquivos, "
        "e as leituras sem potência ou temperatura são descartadas. Da série de 5 minutos foram "
        "guardados também o último valor de cada hora e a variação dentro dela, que informam se o "
        "consumo terminou a hora subindo ou descendo."
    )
    builder.heading("2.3 Perfil de consumo", level=2)
    _profile_analysis(builder, data)


def _dataset_rows(profiles: List[DatasetProfile]) -> List[List[str]]:
    return [
        ["Horas", *(number(item.hours, 0) for item in profiles)],
        ["Potência média (W)", *(number(item.mean_w, 0) for item in profiles)],
        ["Desvio padrão (W)", *(number(item.std_w, 0) for item in profiles)],
        ["Maior potência horária (W)", *(number(item.max_w, 0) for item in profiles)],
        [
            "Temperatura mínima e máxima (°C)",
            *(f"{number(item.temp_min_c)} e {number(item.temp_max_c)}" for item in profiles),
        ],
    ]


def _profile_analysis(builder: ReportBuilder, data: ReportData) -> None:
    first, second, fourth = (data.profiles[tag] for tag in DATASET_LABELS)
    builder.paragraph(
        "A Figura 1 mostra o consumo médio em cada hora do dia. Nas três bases a madrugada é "
        "estável e a carga sobe no meio da manhã, o que é típico de um prédio com uso diurno."
    )
    builder.figure(
        "Consumo médio por hora do dia em cada base",
        daily_profile(data.profiles, DATASET_LABELS),
        "Linhas do consumo médio por hora do dia nas bases v1.0, v2.0 e v4",
        note=DATA_SOURCE,
    )
    builder.paragraph(
        "O nível, porém, muda entre as bases. O pico do perfil médio passa de "
        f"{number(max(first.hourly_mean_w.values()), 0)} W na v1.0 para "
        f"{number(max(second.hourly_mean_w.values()), 0)} W na v2.0 e "
        f"{number(max(fourth.hourly_mean_w.values()), 0)} W na v4, e o desvio padrão mais que "
        f"dobra entre a primeira e a última, de {number(first.std_w, 0)} W para "
        f"{number(fourth.std_w, 0)} W. Um modelo treinado na v1.0 encontra, portanto, dias mais "
        "intensos que os do treino, e o erro em watts tende a crescer nos testes com as outras "
        "bases."
    )


def methodology(builder: ReportBuilder) -> None:
    """Atributos, modelos, cenários e critérios."""
    builder.heading("3 METODOLOGIA")
    _features(builder)
    _models(builder)
    _scenarios(builder)
    _criteria(builder)


def _features(builder: ReportBuilder) -> None:
    builder.heading("3.1 Atributos de entrada", level=2)
    builder.paragraph(
        "Para prever a hora t, os modelos recebem atributos de quatro grupos, descritos na Tabela "
        "2. Todo atributo derivado do consumo, da tensão ou da corrente termina na hora t−1, de "
        "modo que o valor a prever nunca entra no cálculo. As previsões negativas são substituídas "
        "por zero, porque a potência consumida não pode ser negativa."
    )
    builder.table(
        "Atributos disponíveis para os modelos",
        ["Grupo", "Atributos", "O que informam"],
        [
            ["Hora do dia", "Seno e cosseno da hora", "Que 23 h e 0 h são vizinhas"],
            [
                "Memória do consumo",
                "Potência de 1, 2, 3, 24, 48 e 168 h antes; média de 6 e 24 h; desvio padrão de "
                "24 h",
                "Nível recente e repetição diária e semanal",
            ],
            [
                "Dinâmica da última hora",
                "Último valor de 5 min, variação dentro da hora e diferença entre as duas "
                "últimas horas",
                "Se a carga estava subindo ou descendo",
            ],
            [
                "Medições externas e elétricas",
                "Temperatura, variação em 1 e 24 h e média de 6 h; geração solar; tensão e "
                "corrente da hora anterior",
                "Efeito do clima e estado da instalação",
            ],
        ],
        widths_cm=(3.6, 7.4, 5.0),
        is_text=True,
        note="Cada modelo usa um subconjunto, listado no Apêndice A.",
    )


def _models(builder: ReportBuilder) -> None:
    builder.heading("3.2 Modelos comparados", level=2)
    builder.paragraph(
        "Foram comparados os oito modelos da Tabela 3, que cobrem quatro famílias e uma "
        "combinação delas. Os modelos tabulares usam a biblioteca scikit-learn (PEDREGOSA et al., "
        "2011) e as redes neurais usam PyTorch. Todos rodam em CPU."
    )
    builder.table(
        "Modelos avaliados",
        ["Modelo", "Família", "Como funciona"],
        [[short_name(key), *_MODEL_SUMMARIES[key]] for key in MODEL_KEYS],
        widths_cm=(4.0, 2.6, 9.4),
        is_text=True,
    )
    builder.paragraph(
        "As redes neurais reservam os 15% finais do treino para validação e param quando o erro "
        "deixa de cair. O Ensemble Stacking aprende a combinação com previsões feitas fora da "
        "amostra: o treino é dividido em blocos cronológicos, e cada bloco é previsto por modelos "
        "treinados somente nos blocos anteriores. O aplicativo do projeto oferece ainda a busca "
        "automática de hiperparâmetros dos modelos tabulares, com a mesma divisão cronológica."
    )
    builder.paragraph(
        "O Timestral é um caso à parte. Ele não é treinado com os dados do edifício: recebe as "
        "últimas 168 h de consumo e as covariáveis conhecidas e devolve a mediana e os quantis. "
        "Com eles se forma a faixa P10–P90, que deveria conter o consumo real em 80% das horas."
    )


def _scenarios(builder: ReportBuilder) -> None:
    builder.heading("3.3 Cenários de teste", level=2)
    builder.paragraph(
        "A divisão entre treino e teste é sempre cronológica. Embaralhar as horas misturaria "
        "passado e futuro e daria uma acurácia que não se repete no uso real. A Tabela 4 "
        "apresenta os três cenários."
    )
    builder.table(
        "Cenários de treino e teste",
        ["Cenário", "Treino", "Teste", "O que avalia"],
        [
            [
                "v1.0 (80/20)",
                "Primeiros 80% da v1.0 (7.008 h)",
                "20% finais da v1.0 (1.752 h)",
                "Desempenho no mesmo regime de consumo",
            ],
            [
                "v1 → v2",
                "v1.0 completa (8.760 h)",
                "v2.0 após 168 h de aquecimento (792 h)",
                "Generalização para outro período",
            ],
            [
                "v1+v2 → v4",
                "v1.0 e v2.0 (9.720 h)",
                "Dias 2 e 3 da v4 (48 h)",
                "Dados da fase final da competição",
            ],
        ],
        widths_cm=(2.6, 4.3, 4.6, 4.5),
        is_text=True,
    )
    builder.paragraph(
        "As horas de aquecimento servem só para preencher a memória do consumo e não entram nas "
        "métricas. No terceiro cenário, o Dia 1 cumpre esse papel, e os modelos usam apenas hora, "
        "temperatura e memória de até 24 h, pois a v4 não tem as demais medições."
    )


def _criteria(builder: ReportBuilder) -> None:
    builder.heading("3.4 Critérios de avaliação", level=2)
    builder.paragraph(
        "A acurácia é medida pelas Equações 1 a 3, em que y é o consumo real, ŷ é a previsão, ȳ é "
        "a média do consumo real e n é o número de horas do teste. O RMSE penaliza mais os erros "
        "grandes, e o MAE é o erro médio por hora."
    )
    for content in ACCURACY_METRICS:
        builder.equation(content)
    builder.paragraph(
        "A competição avalia também o tempo de execução e a energia computacional. A energia foi "
        "estimada pelo tempo de CPU multiplicado por uma potência nominal de 15 W, e não medida "
        "com um instrumento. Para reunir os critérios em um só número, este trabalho define a "
        "nota da Equação 4, de 0 a 100."
    )
    builder.equation(SCORE)
    builder.paragraph(
        "A é a acurácia normalizada pelo consumo médio do teste, formada por RMSE (50%), MAE (35%) "
        "e R² (15%). T e E são as notas de tempo e de energia, que diminuem com o logaritmo de "
        "cada custo. Os pesos são uma escolha deste trabalho, já que a descrição da base informa "
        "os critérios, mas não como ponderá-los."
    )
    builder.card(
        "Referência mínima",
        "Os modelos são comparados também com a persistência, que prevê para a próxima hora o "
        "mesmo consumo da última. Um modelo só é útil se errar menos que essa regra sem custo.",
        BLUE,
    )


def feature_summary(entry: Dict[str, Any]) -> str:
    """Descreve os atributos que o modelo usa nos cenários com todas as medições."""
    features = entry["config_used"]["features"]
    lags = ", ".join(str(lag) for lag in features["power_lags"])
    means = " e ".join(str(window) for window in features["rolling_mean_windows"])
    deviations = " e ".join(str(window) for window in features["rolling_std_windows"])
    options = (
        (features["use_cyclical_hour"], "hora do dia"),
        (lags, f"potência de {lags} h antes"),
        (means, f"média de {means} h"),
        (deviations, f"desvio padrão de {deviations} h"),
        (features["use_intraday_slope"], "dinâmica da última hora"),
        (features["use_temperature"], "temperatura"),
        (features["use_generation"], "geração solar"),
        (features["use_electrical_lags"], "tensão e corrente"),
    )
    text = "; ".join(label for enabled, label in options if enabled)
    return text[:1].upper() + text[1:]
