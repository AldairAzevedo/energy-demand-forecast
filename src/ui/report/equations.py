"""Equações das métricas em OMML, o formato nativo e editável do Word."""

from typing import Tuple

from docx.oxml import parse_xml
from docx.oxml.xmlchemy import BaseOxmlElement

_NAMESPACE = "http://schemas.openxmlformats.org/officeDocument/2006/math"


def _text(value: str) -> str:
    return f'<m:r><m:t xml:space="preserve">{value}</m:t></m:r>'


def _sub(base: str, index: str) -> str:
    return f"<m:sSub><m:e>{_text(base)}</m:e><m:sub>{_text(index)}</m:sub></m:sSub>"


def _fraction(top: str, bottom: str) -> str:
    return f"<m:f><m:num>{top}</m:num><m:den>{bottom}</m:den></m:f>"


def _sum(body: str) -> str:
    return (
        '<m:nary><m:naryPr><m:chr m:val="∑"/><m:limLoc m:val="undOvr"/></m:naryPr>'
        f"<m:sub>{_text('t=1')}</m:sub><m:sup>{_text('n')}</m:sup><m:e>{body}</m:e></m:nary>"
    )


def _squared(body: str) -> str:
    return f"<m:sSup><m:e><m:d><m:e>{body}</m:e></m:d></m:e><m:sup>{_text('2')}</m:sup></m:sSup>"


def _absolute(body: str) -> str:
    return (
        '<m:d><m:dPr><m:begChr m:val="|"/><m:endChr m:val="|"/></m:dPr>' f"<m:e>{body}</m:e></m:d>"
    )


_ERROR = f"{_sub('y', 't')}{_text(' − ')}{_sub('ŷ', 't')}"
_DEVIATION = f"{_sub('y', 't')}{_text(' − ȳ')}"
_MEAN = _fraction(_text("1"), _text("n"))
_HIDDEN_DEGREE = '<m:radPr><m:degHide m:val="1"/></m:radPr><m:deg/>'

_RMSE = (
    f"{_text('RMSE = ')}<m:rad>{_HIDDEN_DEGREE}"
    f"<m:e>{_MEAN}{_sum(_squared(_ERROR))}</m:e></m:rad>"
)
_MAE = f"{_text('MAE = ')}{_MEAN}{_sum(_absolute(_ERROR))}"
_R2 = (
    f"<m:sSup><m:e>{_text('R')}</m:e><m:sup>{_text('2')}</m:sup></m:sSup>{_text(' = 1 − ')}"
    f"{_fraction(_sum(_squared(_ERROR)), _sum(_squared(_DEVIATION)))}"
)
SCORE = _text("Nota = 100 · (0,85 · A + 0,075 · T + 0,075 · E)")
ACCURACY_METRICS: Tuple[str, ...] = (_RMSE, _MAE, _R2)


def to_element(content: str) -> BaseOxmlElement:
    """Converte o conteúdo da equação no elemento XML inserido no parágrafo."""
    return parse_xml(f'<m:oMath xmlns:m="{_NAMESPACE}">{content}</m:oMath>')
