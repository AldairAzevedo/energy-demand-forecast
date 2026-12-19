"""Identidade visual UFAM/PPGEE e formatação numérica brasileira do relatório."""

NAVY = "#0B1F3A"
BLUE = "#1D4ED8"
GREEN = "#059669"
AMBER = "#D97706"
DARK = "#1E293B"
MUTED = "#64748B"
LIGHT_BACKGROUND = "#F8FAFC"
BORDER = "#CBD5E1"
WHITE = "#FFFFFF"

HEADER_TEXT = "#BFDBFE"
COVER_INSTITUTION = "#6EE7B7"
COVER_SECONDARY = "#CBD5E1"
COVER_COURSE = "#93C5FD"
COVER_AUTHOR = "#FDE047"


def number(value: float, decimals: int = 1) -> str:
    """Número com separador de milhar em ponto e decimal em vírgula."""
    rounded = round(float(value), decimals) + 0.0
    text = f"{rounded:,.{decimals}f}"
    return text.translate(str.maketrans({",": ".", ".": ",", "-": "\u2212"}))


def percent(fraction: float, decimals: int = 1) -> str:
    """Fração de 0 a 1 escrita como porcentagem."""
    return f"{number(100.0 * fraction, decimals)}%"
