"""Seções de discussão, conclusão e apêndices do relatório."""

from typing import Any, Mapping

from src.core.parameter_schema import MODEL_KEYS
from src.pipelines.report_data import ReportData, ScenarioResult
from src.ui.report.docx_builder import ReportBuilder
from src.ui.report.figures import accuracy_energy, period_bars, short_name, train_test_bars
from src.ui.report.methodology import DATA_SOURCE, feature_summary
from src.ui.report.results import (
    CROSS,
    ENSEMBLE,
    EXTRA,
    INTERNAL,
    OFFICIAL,
    RIDGE,
    SCENARIO_NAMES,
    SCORE_CRITERION,
    TIMESTRAL,
    lowest_mae,
)
from src.ui.report.theme import AMBER, BLUE, GREEN, number, percent

_SCORE, _ENERGY = "multi_criteria_score", "energy_mwh"
_HYPERPARAMETER_NAMES = {
    "alpha": "alfa",
    "n_estimators": "árvores",
    "max_iter": "iterações",
    "max_depth": "profundidade",
    "min_samples_leaf": "mínimo por folha",
    "seq_len": "janela (h)",
    "hidden_size": "unidades",
    "num_layers": "camadas",
    "num_heads": "cabeças de atenção",
    "dropout": "dropout",
    "epochs": "máximo de épocas",
    "learning_rate": "taxa de aprendizado",
    "l2_regularization": "regularização L2",
    "model_id": "versão",
    "context_length": "contexto (h)",
    "meta_alpha": "alfa do combinador",
    "cv_splits": "blocos cronológicos",
}


def discussion(builder: ReportBuilder, data: ReportData) -> None:
    """Interpretação dos erros, dos pesos, da incerteza e do custo."""
    internal = data.scenarios[INTERNAL]
    builder.heading("5 DISCUSSÃO")
    _learning(builder, internal)
    _periods(builder, internal)
    _weights(builder, data)
    _uncertainty(builder, data)
    _cost(builder, internal)
    _limitations(builder)


def _learning(builder: ReportBuilder, internal: ScenarioResult) -> None:
    extra, linear = internal.models[EXTRA], internal.models[RIDGE]
    builder.heading("5.1 Erro de treino e de teste", level=2)
    builder.paragraph(
        "A Figura 5 compara os erros de treino e de teste na v1.0. O Extra Trees erra "
        f"{number(extra['train_metrics']['rmse'])} W no treino e "
        f"{number(extra['metrics']['rmse'])} W no teste, sinal de que memoriza parte dos dados. "
        "Mesmo assim, é o segundo melhor em dados novos. No Ridge os dois erros são próximos, "
        f"{number(linear['train_metrics']['rmse'])} W e {number(linear['metrics']['rmse'])} W, mas "
        "altos em relação aos dos outros modelos, porque uma equação linear não acompanha as "
        "mudanças bruscas. O Ensemble reúne o menor erro de teste e uma distância pequena entre "
        "os dois."
    )
    trained = [item for item in internal.ranking() if item[0] != TIMESTRAL]
    builder.figure(
        "RMSE de treino e de teste no cenário v1.0 (80/20)",
        train_test_bars(trained),
        "Barras do RMSE de treino e de teste dos sete modelos treinados",
        note="O Timestral não aparece porque não é treinado com esses dados.",
    )


def _periods(builder: ReportBuilder, internal: ScenarioResult) -> None:
    night, morning, afternoon, _ = internal.models[ENSEMBLE]["error_diagnostics"][
        "period_breakdown"
    ]
    builder.heading("5.2 Erro por turno do dia", level=2)
    builder.paragraph(
        "O erro não se distribui por igual ao longo do dia, como mostra a Figura 6. De madrugada "
        f"o MAE do Ensemble é de {number(night['mae_w'])} W, e "
        f"{percent(night['hit_rate_200w_pct'] / 100)} das previsões erram no máximo 200 W. De "
        f"manhã o MAE sobe para {number(morning['mae_w'])} W e à tarde para "
        f"{number(afternoon['mae_w'])} W. É nesses turnos que a ocupação e os equipamentos fazem "
        "a carga variar, e é também neles que a previsão tem mais valor para evitar picos."
    )
    builder.figure(
        "MAE por turno no cenário v1.0 (80/20)",
        period_bars([(key, internal.models[key]) for key in (ENSEMBLE, TIMESTRAL, EXTRA)]),
        "Barras do MAE de três modelos na madrugada, manhã, tarde e noite",
    )


def _weights(builder: ReportBuilder, data: ReportData) -> None:
    builder.heading("5.3 O que o Ensemble combina", level=2)
    builder.paragraph(
        "A Tabela 9 mostra a participação de cada modelo na combinação. Extra Trees, Ridge e "
        "HistGradientBoosting somam a maior parte nos três cenários. O Ridge recebe peso alto "
        "apesar do RMSE pior, provavelmente porque erra em horas diferentes das árvores, e essa "
        "diversidade torna a combinação útil. O Random Forest e o TFT ficam sem participação, o "
        "que sugere que repetem informação já trazida pelos outros modelos."
    )
    tables = [item.models[ENSEMBLE]["ensemble_weights"] for item in data.scenarios.values()]
    builder.table(
        "Participação de cada modelo no Ensemble Stacking",
        ["Modelo", *SCENARIO_NAMES.values()],
        [
            [short_name(key), *(percent(weights[key]) for weights in tables)]
            for key in MODEL_KEYS
            if key != ENSEMBLE
        ],
        widths_cm=(5.5, 3.5, 3.5, 3.5),
        note="Coeficientes positivos normalizados. Zero indica coeficiente nulo ou negativo.",
    )


def _uncertainty(builder: ReportBuilder, data: ReportData) -> None:
    coverages = {key: item.band_coverage() for key, item in data.scenarios.items()}
    builder.heading("5.4 Faixa de incerteza do Timestral", level=2)
    builder.paragraph(
        "A faixa P10–P90 acompanha cada previsão com um intervalo provável, informação que os "
        "outros modelos não dão. Em um modelo bem calibrado, 80% das horas ficariam dentro dela. "
        "A Tabela 10 mostra que a cobertura observada fica abaixo disso nos três cenários. Chega "
        f"perto no v1 → v2, com {percent(coverages[CROSS])}, mas no teste interno é de "
        f"{percent(coverages[INTERNAL])}. Nas horas avaliadas, portanto, a faixa é estreita "
        "demais, e precisaria ser recalibrada antes de apoiar uma decisão de contratação."
    )
    builder.table(
        "Cobertura e largura da faixa P10–P90",
        ["Cenário", "Horas avaliadas", "Cobertura", "Largura média (W)"],
        [
            [
                SCENARIO_NAMES[key],
                str(len(item.payload["recent_predictions_sample"])),
                percent(coverages[key]),
                number(_band_width(item), 0),
            ]
            for key, item in data.scenarios.items()
        ],
        widths_cm=(4.6, 3.8, 3.8, 3.8),
        note="Horas das Figuras 2 a 4. Cobertura esperada: 80%.",
    )


def _band_width(result: ScenarioResult) -> float:
    rows = result.payload["recent_predictions_sample"]
    widths = [row["pred_timestral_p90_w"] - row["pred_timestral_p10_w"] for row in rows]
    return sum(widths) / len(widths)


def _cost(builder: ReportBuilder, internal: ScenarioResult) -> None:
    ensemble, extra = internal.metric(ENSEMBLE, _ENERGY), internal.metric(EXTRA, _ENERGY)
    gain = internal.metric(EXTRA, "rmse") - internal.metric(ENSEMBLE, "rmse")
    seconds = 3600.0 * ensemble / 1000.0 / internal.payload["mean_test_power_w"]
    builder.heading("5.5 Acurácia e custo computacional", level=2)
    builder.paragraph(
        "A Figura 7 relaciona o erro com a energia gasta em treino e inferência. O Ensemble está "
        "no extremo de maior custo, porque treina os outros modelos várias vezes para aprender a "
        f"combiná-los: gasta cerca de {number(ensemble / extra, 0)} vezes a energia do Extra Trees "
        f"para reduzir o RMSE em {number(gain)} W."
    )
    builder.figure(
        "RMSE de teste e energia computacional no cenário v1.0 (80/20)",
        accuracy_energy(internal),
        "Pontos dos oito modelos com a energia no eixo horizontal e o RMSE no vertical",
    )
    builder.paragraph(
        "Pela nota que junta os três critérios, o Ridge fica em primeiro lugar nos três cenários. "
        f"Na v1.0 ele tem {number(internal.metric(RIDGE, _SCORE))} pontos, contra "
        f"{number(internal.metric(EXTRA, _SCORE))} do Extra Trees e "
        f"{number(internal.metric(ENSEMBLE, _SCORE))} do Ensemble. Em valor absoluto, porém, "
        f"todos os custos são pequenos: a energia do Ensemble, {number(ensemble / 1000.0)} Wh, "
        f"equivale a cerca de {number(seconds, 0)} segundos do consumo médio do edifício. O custo "
        "pesa mais quando há muitos edifícios ou treinos frequentes."
    )


def _limitations(builder: ReportBuilder) -> None:
    builder.heading("5.6 Limitações", level=2)
    builder.bullets(
        [
            "Nos testes com v1.0 e v2.0, a temperatura da hora prevista é a medida, e não uma "
            "previsão do tempo. Ridge, LSTM e Timestral usam também a geração solar medida nessa "
            "hora. Em operação, esses valores teriam de ser previstos, e o erro poderia aumentar.",
            "As configurações dos modelos foram comparadas em várias execuções com os mesmos "
            "períodos de teste, o que pode tornar os resultados um pouco otimistas.",
            "O teste com a v4 tem 48 h, amostra pequena para separar modelos próximos.",
            "A energia computacional é estimada pelo tempo de CPU, e os dois valores dependem da "
            "máquina usada.",
            "Os dados são de um só edifício, e os resultados não se estendem diretamente a outros.",
        ]
    )


def conclusion(builder: ReportBuilder, data: ReportData) -> None:
    """Síntese, recomendação e acesso ao projeto."""
    internal, cross = data.scenarios[INTERNAL], data.scenarios[CROSS]
    builder.heading("6 CONCLUSÃO")
    builder.paragraph(
        "O trabalho comparou oito modelos de previsão de consumo uma hora à frente, em três "
        "cenários com separação cronológica entre treino e teste. A Tabela 11 reúne o melhor "
        "modelo em cada critério."
    )
    builder.table(
        "Melhor modelo por cenário e critério",
        ["Cenário", "Menor RMSE", "Menor MAE", "Maior nota"],
        [
            [
                SCENARIO_NAMES[key],
                short_name(item.ranking()[0][0]),
                short_name(lowest_mae(item)),
                short_name(item.ranking(SCORE_CRITERION)[0][0]),
            ]
            for key, item in data.scenarios.items()
        ],
        widths_cm=(4.0, 4.0, 4.0, 4.0),
    )
    builder.card(
        "Maior acurácia",
        "Ensemble Stacking. Tem o menor RMSE nos três cenários e reduz o erro da persistência em "
        f"{_gain(internal)} na v1.0 e em {_gain(cross)} na v2.0.",
        BLUE,
    )
    builder.card(
        "Equilíbrio entre acurácia e custo",
        "Extra Trees, para uso diário. Fica em segundo lugar em RMSE nos dois primeiros cenários e "
        "treina em pouco mais de um segundo. O Ridge tem a maior nota e serve como referência "
        "quase sem custo, mas erra mais.",
        GREEN,
    )
    builder.card(
        "Edifício sem histórico longo",
        "Timestral. Funciona sem treino local, só com as horas recentes de consumo, e ficou em "
        "segundo lugar em RMSE na v4. A faixa P10–P90 precisa ser recalibrada antes do uso.",
        AMBER,
    )
    builder.paragraph(
        "Para a gestão de energia, o resultado mais útil é saber onde a previsão é confiável. De "
        "madrugada o erro é pequeno, e nas horas de maior carga ele cresce. Uma decisão de "
        "contratação ou de controle de demanda deve, portanto, reservar uma margem maior para a "
        "manhã e a tarde. Como continuação, sugere-se usar previsões reais de temperatura e de "
        "geração solar, recalibrar a faixa de incerteza e testar os modelos em outros edifícios."
    )
    builder.paragraph(
        "O código, os dados, os resultados e o aplicativo interativo estão disponíveis em:"
    )
    builder.bullets(
        [
            "Código e dados: https://github.com/AldairAzevedo/energy-demand-forecast",
            "Aplicativo: https://energy-demand-forecast-ufam.streamlit.app/",
        ]
    )


def _gain(result: ScenarioResult) -> str:
    return percent(1.0 - result.metric(ENSEMBLE, "rmse") / result.persistence["rmse"], 0)


def appendices(builder: ReportBuilder, data: ReportData) -> None:
    """Configuração dos modelos e previsões hora a hora do cenário final."""
    models = data.scenarios[INTERNAL].models
    builder.heading("APÊNDICE A – CONFIGURAÇÃO DOS MODELOS", new_page=True)
    builder.table(
        "Atributos e hiperparâmetros de cada modelo",
        ["Modelo", "Atributos", "Hiperparâmetros"],
        [
            [
                short_name(key),
                feature_summary(models[key]),
                _hyperparameters(models[key]["config_used"]["hyperparameters"]),
            ]
            for key in MODEL_KEYS
        ],
        widths_cm=(3.4, 7.2, 5.4),
        font_size=8.5,
        is_text=True,
        note="No cenário v1+v2 → v4, só hora, temperatura e memória de até 24 h. O Timestral lê o "
        "consumo das últimas 168 h e, dos atributos listados, usa hora, temperatura e geração "
        "solar. No Ensemble, todos os modelos recebem os atributos da última linha.",
    )
    builder.heading("APÊNDICE B – PREVISÕES HORA A HORA NA V4", new_page=True)
    fields = (
        "real_power_w",
        "pred_ensemble_w",
        "pred_rf_w",
        "pred_timestral_w",
        "pred_timestral_p10_w",
        "pred_timestral_p90_w",
    )
    builder.table(
        "Consumo real e previsto nos Dias 2 e 3 da v4 (W)",
        ["Hora", "Real", "Ensemble", "Random Forest", "Timestral", "P10", "P90"],
        [
            [row["timestamp"].replace("v4 ", ""), *(number(row[field], 0) for field in fields)]
            for row in data.scenarios[OFFICIAL].payload["recent_predictions_sample"]
        ],
        widths_cm=(2.8, 2.0, 2.2, 2.6, 2.2, 2.1, 2.1),
        font_size=7.5,
        note=f"P10 e P90 são os limites da faixa do Timestral. {DATA_SOURCE}",
        keep_together=False,
    )


def _hyperparameters(values: Mapping[str, Any]) -> str:
    parts = []
    for name, label in _HYPERPARAMETER_NAMES.items():
        if name in values:
            value = values[name]
            text = value.split("/")[-1] if isinstance(value, str) else f"{value:g}"
            parts.append(f"{label}: {text.replace('.', ',')}")
    return "; ".join(parts)
