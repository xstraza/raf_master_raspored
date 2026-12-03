"""Pomoć za tekstualnu pretragu."""


def escape_like(text: str) -> str:
    """Znakovi % i _ u pretrazi znače sami sebe."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
