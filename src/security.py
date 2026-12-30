import re

_TOKEN_RE = re.compile(
    r"'(?:''|[^'])*'"
    r"|\$((?:[A-Za-z_][A-Za-z0-9_]*)?)\$.*?\$\1\$"
    r"|/\*.*?\*/"
    r"|--[^\n]*",
    re.DOTALL,
)
_FORBIDDEN_KEYWORDS_RE = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|GRANT|REVOKE|COPY|CALL|DO|LOCK|MERGE)\b"
    r"|\bINTO\s+(?:TEMP(?:ORARY)?|UNLOGGED)?\s*\w+"
    r"|\bFOR\s+(?:UPDATE|NO\s+KEY\s+UPDATE|SHARE|KEY\s+SHARE)\b",
    re.IGNORECASE,
)


def _strip_comments_and_strings(sql: str) -> str:
    def _replace(match: re.Match[str]) -> str:
        token = match.group(0)
        if token.startswith("'") or token.startswith("$"):
            return "''"
        return " "

    return _TOKEN_RE.sub(_replace, sql).strip()


def validate_readonly_sql(sql: str) -> None:
    """Valida se a instrução SQL é estritamente uma consulta SELECT (ou CTE SELECT) segura."""
    if not isinstance(sql, str):
        raise ValueError("Apenas consultas SELECT são permitidas nesta ferramenta.")

    sanitized = _strip_comments_and_strings(sql)
    if not sanitized or not re.match(r"^(SELECT|WITH)\b", sanitized, re.IGNORECASE):
        raise ValueError("Apenas consultas SELECT são permitidas nesta ferramenta.")

    without_trailing_semicolon = re.sub(r";\s*$", "", sanitized)
    if ";" in without_trailing_semicolon:
        raise ValueError("Múltiplos comandos SQL não são permitidos.")

    if _FORBIDDEN_KEYWORDS_RE.search(without_trailing_semicolon):
        raise ValueError("Apenas consultas SELECT são permitidas nesta ferramenta.")
