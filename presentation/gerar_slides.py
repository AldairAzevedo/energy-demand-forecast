"""Gerador didático de slides (PPTX + PDF) focado no desafio Zenodo 2025."""

import json
import os
from typing import Any, Dict, List, Tuple

from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt

NAVY = RGBColor(15, 23, 42)
BLUE = RGBColor(37, 99, 235)
DARK = RGBColor(51, 65, 85)
GREEN = RGBColor(5, 150, 105)
WHITE = RGBColor(255, 255, 255)
_NAVY_HEX = "#0F172A"


def _add_header(slide: Any, title_text: str, subtitle_text: str) -> None:
    tb = slide.shapes.add_textbox(Inches(0.8), Inches(0.45), Inches(11.7), Inches(1.15))
    tf = tb.text_frame
    tf.word_wrap = True
    p1 = tf.paragraphs[0]
    p1.text = title_text
    p1.font.size = Pt(24)
    p1.font.bold = True
    p1.font.color.rgb = NAVY

    p2 = tf.add_paragraph()
    p2.text = subtitle_text
    p2.font.size = Pt(13)
    p2.font.color.rgb = BLUE
    p2.space_before = Pt(4)


def _add_bullets(slide: Any, points: List[Tuple[str, str]], top_in: float = 1.8) -> None:
    tb = slide.shapes.add_textbox(Inches(0.8), Inches(top_in), Inches(11.7), Inches(4.9))
    tf = tb.text_frame
    tf.word_wrap = True
    for idx, (title, desc) in enumerate(points):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        r1 = p.add_run()
        r1.text = title
        r1.font.bold = True
        r1.font.size = Pt(14)
        r1.font.color.rgb = NAVY

        r2 = p.add_run()
        r2.text = desc
        r2.font.size = Pt(13.5)
        r2.font.color.rgb = DARK
        p.space_before = Pt(11 if idx > 0 else 0)


def _add_text_slide(
    prs: Presentation,
    title: str,
    subtitle: str,
    points: List[Tuple[str, str]],
) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _add_header(slide, title, subtitle)
    _add_bullets(slide, points)


def _build_cover(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    bg = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(7.5)
    )
    bg.fill.solid()
    bg.fill.fore_color.rgb = NAVY
    bg.line.fill.background()

    tb = slide.shapes.add_textbox(Inches(1.0), Inches(1.7), Inches(11.3), Inches(4.5))
    tf = tb.text_frame
    tf.word_wrap = True

    p0 = tf.paragraphs[0]
    p0.text = "PGENE585 • PPGEE / UFAM • TRANSIÇÃO ENERGÉTICA SUSTENTÁVEL E MERCADOS DE ENERGIA"
    p0.font.size = Pt(13)
    p0.font.bold = True
    p0.font.color.rgb = RGBColor(96, 165, 250)

    p1 = tf.add_paragraph()
    p1.text = "Previsão de Consumo Elétrico em Edifícios Inteligentes"
    p1.font.size = Pt(34)
    p1.font.bold = True
    p1.font.color.rgb = WHITE
    p1.space_before = Pt(14)

    p2 = tf.add_paragraph()
    p2.text = (
        "Da Base Linear ao Ensemble Stacking, LSTM e Temporal Fusion Transformer "
        "(Competição Zenodo 2025)"
    )
    p2.font.size = Pt(17)
    p2.font.color.rgb = RGBColor(203, 213, 225)
    p2.space_before = Pt(12)

    p3 = tf.add_paragraph()
    p3.text = "Aluno: Aldair da Silva Azevedo   |   Prof. Dr.: Kenny Vinente"
    p3.font.size = Pt(14)
    p3.font.color.rgb = RGBColor(148, 163, 184)
    p3.space_before = Pt(30)


def _build_benchmark_slide(prs: Presentation, data: Dict[str, Any]) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _add_header(
        slide,
        "9. Resultados Reais: Comparação Multi-Critério (7 Modelos)",
        f"Cenário ativo: {data.get('scenario_label', 'Zenodo 2025')} | "
        f"Melhor Nota: {data.get('best_model_name', '-')}",
    )

    bench = data.get("models_benchmarking", {})
    rows = [["Modelo", "RMSE (W)", "MAE (W)", "R²", "Nota (0-100)", "Tempo (ms)"]]
    for _, info in bench.items():
        m = info["metrics"]
        rows.append(
            [
                info["name"],
                f"{m['rmse']:.1f}",
                f"{m['mae']:.1f}",
                f"{m['r2']:.4f}",
                f"{m.get('multi_criteria_score', 0.0):.1f}",
                f"{m['runtime_ms']:.1f}",
            ]
        )

    table_shape = slide.shapes.add_table(
        len(rows), 6, Inches(0.6), Inches(1.75), Inches(12.1), Inches(3.7)
    )
    table = table_shape.table
    widths = [3.9, 1.5, 1.5, 1.4, 1.9, 1.9]
    for idx, w in enumerate(widths):
        table.columns[idx].width = Inches(w)

    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            cell = table.cell(r_idx, c_idx)
            p = cell.text_frame.paragraphs[0]
            p.text = val
            p.font.size = Pt(12)
            if r_idx == 0:
                cell.fill.solid()
                cell.fill.fore_color.rgb = NAVY
                p.font.color.rgb = WHITE
                p.font.bold = True
            else:
                p.font.color.rgb = DARK

    _add_bullets(
        slide,
        [
            (
                "Leitura Prática: ",
                "O Ensemble Stacking alcançou o menor erro (RMSE) combinando os modelos base; "
                "o Ridge se destaca na velocidade (~9 ms) e LSTM/TFT trazem análise sequencial.",
            ),
        ],
        top_in=5.75,
    )


def _build_chart_slide(prs: Presentation, img_path: str) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _add_header(
        slide,
        "10. Gráfico Comparativo: Contexto Pré-Corte → Previsão 1h",
        "Linha tracejada vermelha marca o Ponto de Corte (passado conhecido vs. futuro inédito)",
    )
    if os.path.exists(img_path):
        slide.shapes.add_picture(img_path, Inches(0.8), Inches(1.65), width=Inches(11.7))


def _export_matching_pdf(
    pdf_path: str,
    slides_content: List[Tuple[str, str, List[Tuple[str, str]]]],
    data: Dict[str, Any],
    img_path: str,
) -> None:
    """Gera versão PDF espelhada dos slides para download direto na Central de Downloads."""
    with PdfPages(pdf_path) as pdf:
        for title, subtitle, points in slides_content:
            fig = Figure(figsize=(11.69, 6.58))
            ax = fig.add_axes((0.06, 0.08, 0.88, 0.84))
            ax.axis("off")
            ax.text(0.0, 0.95, title, fontsize=16, fontweight="bold", color=_NAVY_HEX, va="top")
            ax.text(0.0, 0.88, subtitle, fontsize=11, color="#2563EB", va="top")
            y_pos = 0.78
            for head, body in points:
                ax.text(
                    0.0, y_pos, f"• {head}{body}", fontsize=10, color="#334155", va="top", wrap=True
                )
                y_pos -= 0.14
            pdf.savefig(fig)

        fig_tbl = Figure(figsize=(11.69, 6.58))
        ax_t = fig_tbl.add_axes((0.05, 0.1, 0.9, 0.8))
        ax_t.axis("off")
        ax_t.text(
            0.0,
            0.96,
            "9. Resultados Reais: Comparação Multi-Critério (7 Modelos)",
            fontsize=16,
            fontweight="bold",
            color=_NAVY_HEX,
            va="top",
        )
        bench = data.get("models_benchmarking", {})
        cell_text = [
            [
                info["name"],
                f"{info['metrics']['rmse']:.1f} W",
                f"{info['metrics']['mae']:.1f} W",
                f"{info['metrics']['r2']:.4f}",
                f"{info['metrics'].get('multi_criteria_score', 0.0):.1f}",
                f"{info['metrics']['runtime_ms']:.1f} ms",
            ]
            for info in bench.values()
        ]
        if cell_text:
            tbl = ax_t.table(
                cellText=cell_text,
                colLabels=["Modelo", "RMSE", "MAE", "R²", "Nota", "Tempo"],
                loc="center",
            )
            tbl.auto_set_font_size(False)
            tbl.set_fontsize(9.5)
            tbl.scale(1.0, 1.7)
        pdf.savefig(fig_tbl)

        if os.path.exists(img_path):
            import matplotlib.image as mpimg

            fig_img = Figure(figsize=(11.69, 6.58))
            ax_i = fig_img.add_axes((0.05, 0.08, 0.9, 0.82))
            ax_i.imshow(mpimg.imread(img_path))
            ax_i.axis("off")
            fig_img.suptitle(
                "10. Gráfico Comparativo: Contexto Pré-Corte -> Previsão 1h",
                fontsize=14,
                fontweight="bold",
                color=_NAVY_HEX,
            )
            pdf.savefig(fig_img)


def build_presentation(base_dir: str) -> str:
    """Constrói apresentação didática (PPTX e PDF) alinhada ao estado atual do projeto."""
    json_path = os.path.join(base_dir, "data", "db", "zenodo_forecast_results.json")
    with open(json_path, "r", encoding="utf-8") as file:
        data: Dict[str, Any] = json.load(file)

    slides_content: List[Tuple[str, str, List[Tuple[str, str]]]] = [
        (
            "1. O Problema na Prática: Por Que Prever Consumo Elétrico?",
            "Aplicação real na transição energética e mercados de energia (PGENE585)",
            [
                (
                    "O Desafio: ",
                    "Um edifício inteligente consome energia de forma variável e gera energia "
                    "solar no telhado. Precisamos prever quanto ele vai consumir na próxima 1h.",
                ),
                (
                    "Para Que Serve: ",
                    "Permite calcular a Demanda Líquida (Consumo - Solar), gerenciar a Curva do "
                    "Pato e decidir quando carregar ou descarregar baterias (BESS).",
                ),
                (
                    "Regra de Ouro (Zero Trapaça): ",
                    "O modelo só pode usar informações do passado e do clima previsto — nunca "
                    "olhar o consumo futuro.",
                ),
            ],
        ),
        (
            "2. Passo 1 & 2: Dados Brutos e Limpeza (5 min → 1 hora)",
            "Transformando medições ruidosas de sensores em uma série horária confiável",
            [
                (
                    "Leituras Originais (v1.0): ",
                    f"{data['total_5min_samples']} amostras medidas a cada 5 minutos "
                    "durante 1 ano.",
                ),
                (
                    "Agregação Horária: ",
                    f"Convertidas em {data['total_hourly_samples']} horas para eliminar ruídos "
                    "instantâneos (ex.: um compressor ligando por 5 min) e alinhar ao mercado 1h.",
                ),
                (
                    "Padronização Multi-Dataset: ",
                    "Corrigimos diferenças de unidades (ºC / ˚C) entre v1.0, v2.0 (40 dias) e "
                    "v4 (3 dias oficiais) com cache em disco.",
                ),
            ],
        ),
        (
            "3. Passo 3: Como Ensinamos o Computador a Ler o Tempo",
            "Engenharia de Atributos Causais: Memória, Relógio Circular e Sensores Físicos",
            [
                (
                    "Memória (Lags): ",
                    "Mostramos o consumo de 1h, 2h, 3h, 24h (ontem) e 168h (semana passada) atrás.",
                ),
                (
                    "Relógio Circular (sin/cos): ",
                    "Em números simples, 23h e 0h parecem distantes; no círculo trigonométrico, o "
                    "modelo entende que 23h é vizinha da meia-noite.",
                ),
                (
                    "Sensores Externos (Covariáveis): ",
                    "Temperatura externa (°C) e geração solar FV (W) medidas no edifício.",
                ),
            ],
        ),
        (
            "4. Passo 4: Os Primeiros Modelos (Por Que Foram Escolhidos?)",
            "Comparando uma linha reta contra árvores de decisão inteligentes",
            [
                (
                    "Ridge Linear (Baseline): ",
                    "Simples e ultrarrápido (~9 ms); ótimo ponto de partida para relações "
                    "lineares.",
                ),
                (
                    "Random Forest: ",
                    "Cria dezenas de árvores independentes que votam juntas, capturando curvas "
                    "não-lineares entre temperatura, hora e carga.",
                ),
                (
                    "HistGradientBoosting: ",
                    "Construímos árvores em sequência onde cada nova corrige erros da anterior "
                    "(R² = 0,935 no split interno de v1).",
                ),
            ],
        ),
        (
            "5. Passo 5 & 6: Testes Sem Trapaça e Diagnóstico por Turno",
            "Onde acertávamos bem e onde ainda precisávamos melhorar",
            [
                (
                    "3 Cenários com Ponto de Corte: ",
                    "Split interno em v1, Cross-Dataset v1 → v2 (40 dias inéditos) e Oficial "
                    "v1+v2 → v4 (apenas hora, temperatura e memória <= 24h).",
                ),
                (
                    "Diagnóstico por Turno: ",
                    "Na madrugada (00h–05h) o acerto passava de 95%, mas nos picos de manhã/"
                    "tarde o erro crescia (v1 → v2: 640–687 W).",
                ),
                (
                    "O Que Faltava: ",
                    "Capturar variações térmicas/intra-hora, otimizar hiperparâmetros, combinar "
                    "modelos (Ensemble) e testar Redes Neurais Temporais (LSTM e TFT).",
                ),
            ],
        ),
        (
            "6. Evolução Fase 1: Novos Sinais Físicos + Auto-Ajuste Fino",
            "Antecipando rampas de carga e calibrando parâmetros automaticamente",
            [
                (
                    "Inércia Térmica (temp_c): ",
                    "Diferença de temperatura em 1h e 24h + média móvel de 6h para prever o peso "
                    "do ar-condicionado (compatível inclusive com v4).",
                ),
                (
                    "Sinal Intra-Hora (5 min de t-1): ",
                    "Mede se o consumo estava subindo ou descendo no fim da hora anterior, "
                    "antecipando viradas bruscas de turno.",
                ),
                (
                    "Auto-Tuning (TimeSeriesSplit): ",
                    "Busca automática dos melhores hiperparâmetros testando em blocos futuros do "
                    "treino sem vazamento.",
                ),
            ],
        ),
        (
            "7. Evolução Fase 2: Extra Trees + Ensemble Stacking",
            "A 'Sabedoria da Multidão': combinando especialistas para errar menos",
            [
                (
                    "Extra Trees: ",
                    "Nova família de árvores aleatórias com maior diversidade contra ruído.",
                ),
                (
                    "Ensemble Stacking Sensível à Hora: ",
                    "Um meta-modelo aprende quanto confiar em cada base conforme o horário "
                    "(madrugada vs. pico), usando previsões out-of-fold.",
                ),
                (
                    "Ganho Comprovado em v1 → v2: ",
                    "Reduziu o RMSE de 630–687 W (modelos individuais) para 580,6 W.",
                ),
            ],
        ),
        (
            "8. Evolução Fase 3: Redes Neurais Temporais (LSTM & TFT)",
            "Modelos profundos que leem a história contínua hora a hora (PyTorch CPU)",
            [
                (
                    "LSTM Temporal: ",
                    "Rede neural recorrente com memória de curto/longo prazo que processa janelas "
                    "sequenciais de até 24h–72h (limitado a 24h em v4).",
                ),
                (
                    "Temporal Fusion Transformer (TFT): ",
                    "Combina seleção automática de variáveis + LSTM + Atenção Multi-Cabeça, "
                    "mostrando quais sensores mais influenciaram a previsão (XAI).",
                ),
                (
                    "Lição Científica: ",
                    "Em ~8.760 horas tabulares, Ensembles de árvores ainda superam redes profundas "
                    "em acurácia e tempo — comparação essencial para a pesquisa.",
                ),
            ],
        ),
    ]

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    _build_cover(prs)
    for title, subtitle, points in slides_content:
        _add_text_slide(prs, title, subtitle, points)
    _build_benchmark_slide(prs, data)

    img_path = os.path.join(base_dir, "results", "zenodo_forecast.png")
    _build_chart_slide(prs, img_path)

    conclusion_points: List[Tuple[str, str]] = [
        (
            "Explicabilidade (XAI) & Impacto Energético: ",
            "O painel exibe pesos do Ensemble, variáveis do TFT e evolução da acurácia rumo à "
            "operação BESS / Demanda Líquida.",
        ),
        (
            "Qualidade de Software: ",
            "Código modular (SOLID), 0 erros no Flake8, Black/isort e 27 testes automatizados "
            "100% aprovados.",
        ),
        ("Aplicação Online: ", "https://energy-demand-forecast-ufam.streamlit.app/"),
        ("Repositório GitHub: ", "https://github.com/AldairAzevedo/energy-demand-forecast"),
    ]
    _add_text_slide(
        prs,
        "11. Conclusões, XAI & Acesso ao Sistema",
        "Projeto completo, auditável e pronto para uso na disciplina PGENE585",
        conclusion_points,
    )

    out_pptx = os.path.join(base_dir, "presentation", "slides_apresentacao.pptx")
    prs.save(out_pptx)

    out_pdf = os.path.join(base_dir, "presentation", "slides_apresentacao.pdf")
    _export_matching_pdf(
        out_pdf,
        slides_content
        + [
            (
                "11. Conclusões, XAI & Acesso ao Sistema",
                "Projeto completo, auditável e pronto para uso na disciplina PGENE585",
                conclusion_points,
            )
        ],
        data,
        img_path,
    )
    return out_pptx


if __name__ == "__main__":
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    print(f"Apresentação atualizada: {build_presentation(root)}")
