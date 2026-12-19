"""Seção de resultados do relatório e conferência dos fatos que o texto afirma."""

from typing import Dict

from src.core.parameter_schema import MODEL_KEYS
from src.pipelines.report_data import ReportData, ScenarioResult
from src.ui.report.docx_builder import ReportBuilder
from src.ui.report.figures import forecast_curve, short_name
from src.ui.report.theme import number, percent

INTERNAL, CROSS, OFFICIAL = "v1_internal_split", "v1_to_v2", "v1_v2_to_v4"
SCENARIO_NAMES = {INTERNAL: "v1.0 (80/20)", CROSS: "v1 → v2", OFFICIAL: "v1+v2 → v4"}
RIDGE, FOREST, EXTRA = "Ridge_Linear", "Random_Forest", "Extra_Trees"
ENSEMBLE, TIMESTRAL = "Ensemble_Stacking", "Timestral_Foundation"
SCORE_CRITERION = "multi_criteria"
_LSTM, _TFT = "LSTM_Temporal", "TFT_Temporal"
_TOP_WEIGHTS = {EXTRA, RIDGE, "Hist_Gradient_Boosting"}


def lowest_mae(result: ScenarioResult) -> str:
    """Modelo com o menor MAE do cenário."""
    return min(MODEL_KEYS, key=lambda key: result.metric(key, "mae"))


def check_narrative(data: ReportData) -> None:
    """Interrompe a geração se novos resultados contradisserem o texto do relatório."""
    facts: Dict[str, bool] = {}
    for key, result in data.scenarios.items():
        facts.update(_common_facts(SCENARIO_NAMES[key], result))
    internal, cross, official = (data.scenarios[key] for key in SCENARIO_NAMES)
    facts["v1.0: Extra Trees em segundo e com o menor MAE"] = (
        internal.ranking()[1][0] == EXTRA == lowest_mae(internal)
    )
    facts["v1 → v2: Extra Trees em segundo e Ensemble com o menor MAE"] = (
        cross.ranking()[1][0] == EXTRA and lowest_mae(cross) == ENSEMBLE
    )
    last_two = {key for key, _ in cross.ranking()[-2:]}
    facts["v1 → v2: redes neurais nas últimas posições"] = last_two == {_LSTM, _TFT}
    facts["v4: Timestral em segundo e Random Forest com o menor MAE"] = (
        official.ranking()[1][0] == TIMESTRAL and lowest_mae(official) == FOREST
    )
    broken = [fact for fact, holds in facts.items() if not holds]
    if broken:
        raise ValueError("Revise o texto do relatório. Deixou de valer: " + "; ".join(broken))


def _common_facts(name: str, result: ScenarioResult) -> Dict[str, bool]:
    worst = max(result.metric(model, "rmse") for model in MODEL_KEYS)
    weights = result.models[ENSEMBLE]["ensemble_weights"]
    largest = set(sorted(weights, key=weights.get, reverse=True)[:3])
    return {
        f"{name}: Ensemble com o menor RMSE": result.ranking()[0][0] == ENSEMBLE,
        f"{name}: Ridge com a maior nota": result.ranking(SCORE_CRITERION)[0][0] == RIDGE,
        f"{name}: todos melhores que a persistência": worst < result.persistence["rmse"],
        f"{name}: faixa P10–P90 com cobertura abaixo de 80%": result.band_coverage() < 0.8,
        f"{name}: Random Forest e TFT sem peso": weights[FOREST] == weights[_TFT] == 0.0,
        f"{name}: maiores pesos do Ensemble": largest == _TOP_WEIGHTS,
    }


def results(builder: ReportBuilder, data: ReportData) -> None:
    """Resultados por cenário e comparação com a persistência."""
    builder.heading("4 RESULTADOS")
    _internal_results(builder, data.scenarios[INTERNAL])
    _cross_results(builder, data.scenarios[CROSS])
    _official_results(builder, data.scenarios[OFFICIAL])
    _persistence(builder, data)


def _internal_results(builder: ReportBuilder, internal: ScenarioResult) -> None:
    builder.heading("4.1 Teste no mesmo período (v1.0)", level=2)
    builder.paragraph(
        "A Tabela 5 ordena os modelos pelo RMSE. O Ensemble Stacking tem o menor RMSE, "
        f"{number(internal.metric(ENSEMBLE, 'rmse'))} W, e explica "
        f"{percent(internal.metric(ENSEMBLE, 'r2'))} da variação do consumo. O Extra Trees vem "
        f"em segundo e tem o menor MAE, {number(internal.metric(EXTRA, 'mae'))} W. Isso indica "
        "que o Ensemble evita melhor os erros grandes, enquanto o Extra Trees acerta um pouco "
        "mais nas horas comuns."
    )
    _metrics_table(builder, internal, INTERNAL)
    spread = internal.ranking()[-1][1]["metrics"]["rmse"] - internal.metric(ENSEMBLE, "rmse")
    builder.paragraph(
        f"A diferença entre o primeiro e o último é de só {number(spread)} W. Até o Ridge, uma "
        f"equação linear, chega a R² de {number(internal.metric(RIDGE, 'r2'), 3)}. Boa parte do "
        "consumo da próxima hora já está contida na hora do dia e no consumo recente. A Figura 2 "
        "mostra a primeira semana do teste."
    )
    _curve(builder, internal, INTERNAL)


def _metrics_table(builder: ReportBuilder, result: ScenarioResult, scenario: str) -> None:
    rows = []
    for position, (key, info) in enumerate(result.ranking(), start=1):
        metrics = info["metrics"]
        rows.append(
            [
                f"{position}º {short_name(key)}",
                number(metrics["rmse"]),
                number(metrics["mae"]),
                number(metrics["r2"], 3),
                number(metrics["multi_criteria_score"]),
                number(metrics["runtime_ms"] / 1000.0, 3),
                number(metrics["energy_mwh"], 2),
            ]
        )
    builder.table(
        f"Desempenho no cenário {SCENARIO_NAMES[scenario]}",
        ["Modelo", "RMSE (W)", "MAE (W)", "R²", "Nota", "Tempo (s)", "Energia (mWh)"],
        rows,
        widths_cm=(4.7, 1.9, 1.9, 1.5, 1.5, 2.1, 2.4),
        font_size=9,
        note="Tempo: soma de treino e inferência. Energia: estimada.",
    )


def _curve(builder: ReportBuilder, result: ScenarioResult, scenario: str) -> None:
    hours = len(result.payload["recent_predictions_sample"])
    builder.figure(
        f"Consumo real e previsão de 1 h à frente, cenário {SCENARIO_NAMES[scenario]}",
        forecast_curve(result),
        f"Curvas do consumo real e das previsões nas {hours} horas após o corte, com a temperatura",
        note="A linha tracejada marca o ponto de corte entre o passado conhecido e o teste.",
    )


def _cross_results(builder: ReportBuilder, cross: ScenarioResult) -> None:
    builder.heading("4.2 Teste em outro período (v1 → v2)", level=2)
    builder.paragraph(
        "No segundo cenário, os modelos treinados na v1.0 preveem 33 dias da v2.0 que nunca viram. "
        "O RMSE sobe para todos, como mostra a Tabela 6, e as distâncias aumentam. O Ensemble, com "
        f"{number(cross.metric(ENSEMBLE, 'rmse'))} W, tem o menor RMSE e o menor MAE, e fica "
        f"{number(cross.metric(EXTRA, 'rmse') - cross.metric(ENSEMBLE, 'rmse'))} W à frente do "
        "Extra Trees. É nesse cenário que a combinação traz o maior ganho sobre o segundo "
        "colocado."
    )
    _metrics_table(builder, cross, CROSS)
    builder.paragraph(
        "As duas redes neurais ficam nas últimas posições, atrás até do Ridge. Com um ano de dados "
        "horários, elas não aprenderam padrões que se mantivessem no novo período. O Timestral, "
        "que não foi treinado com dados do edifício, supera as duas e fica muito perto do Random "
        "Forest. A Figura 3 mostra a primeira semana após o aquecimento, em que os picos de carga "
        "são bem mais altos que os do cenário anterior."
    )
    _curve(builder, cross, CROSS)


def _official_results(builder: ReportBuilder, official: ScenarioResult) -> None:
    builder.heading("4.3 Teste nos dados da fase final (v1+v2 → v4)", level=2)
    builder.paragraph(
        "O terceiro cenário é o mais difícil, porque a v4 tem carga mais alta e menos medições "
        "disponíveis. Na Tabela 7, o Ensemble mantém o menor RMSE, "
        f"{number(official.metric(ENSEMBLE, 'rmse'))} W, seguido pelo Timestral, com "
        f"{number(official.metric(TIMESTRAL, 'rmse'))} W. Pelo MAE a ordem muda: o Random Forest "
        f"tem o menor valor, {number(official.metric(FOREST, 'mae'))} W, contra "
        f"{number(official.metric(ENSEMBLE, 'mae'))} W do Ensemble."
    )
    _metrics_table(builder, official, OFFICIAL)
    builder.paragraph(
        "O teste tem apenas 48 h. Com uma amostra desse tamanho, poucas horas de pico bastam para "
        "trocar posições, e as diferenças entre os modelos devem ser lidas com cautela. A Figura 4 "
        "mostra os dois dias, e o Apêndice B traz os valores de cada hora."
    )
    _curve(builder, official, OFFICIAL)


def _persistence(builder: ReportBuilder, data: ReportData) -> None:
    builder.heading("4.4 Ganho sobre a previsão ingênua", level=2)
    builder.paragraph(
        "A Tabela 8 compara o Ridge e o Ensemble com a persistência. A última coluna divide o RMSE "
        "do Ensemble pelo consumo médio do teste, o que permite comparar cenários com níveis de "
        "carga diferentes."
    )
    rows = []
    for key, result in data.scenarios.items():
        naive, best = result.persistence["rmse"], result.metric(ENSEMBLE, "rmse")
        linear = result.metric(RIDGE, "rmse")
        rows.append(
            [
                SCENARIO_NAMES[key],
                number(naive),
                f"{number(linear)} ({_change(linear, naive)})",
                f"{number(best)} ({_change(best, naive)})",
                percent(best / result.payload["mean_test_power_w"]),
            ]
        )
    builder.table(
        "RMSE da persistência, do Ridge e do Ensemble (W)",
        ["Cenário", "Persistência", "Ridge", "Ensemble", "Ensemble / consumo médio"],
        rows,
        widths_cm=(3.0, 2.8, 3.6, 3.6, 3.0),
        note="Entre parênteses, a variação em relação à persistência.",
    )
    builder.paragraph(
        "Todos os oito modelos superam a persistência nos três cenários. O ganho do Ensemble é "
        "parecido nos dois primeiros e menor no terceiro, em que faltam a geração solar, as "
        "medições elétricas e o sinal de 5 minutos. O erro relativo também cresce de um cenário "
        "para o outro, o que confirma a ordem de dificuldade."
    )


def _change(value: float, reference: float) -> str:
    return percent(value / reference - 1.0, 0)
