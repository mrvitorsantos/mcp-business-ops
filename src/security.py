import re

_STRING_LITERAL_RE = re.compile(r"'(?:''|[^'])*'")
_BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_LINE_COMMENT_RE = re.compile(r"--[^\n]*")
_FORBIDDEN_KEYWORDS_RE = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|GRANT|REVOKE|COPY|CALL|DO|LOCK|MERGE)\b"
    r"|\bINTO\s+(?:TEMP(?:ORARY)?|UNLOGGED)?\s*\w+"
    r"|\bFOR\s+(?:UPDATE|NO\s+KEY\s+UPDATE|SHARE|KEY\s+SHARE)\b",
    re.IGNORECASE,
)


def _strip_comments_and_strings(sql: str) -> str:
    without_strings = _STRING_LITERAL_RE.sub("''", sql)
    without_block_comments = _BLOCK_COMMENT_RE.sub(" ", without_strings)
    without_line_comments = _LINE_COMMENT_RE.sub(" ", without_block_comments)
    return without_line_comments.strip()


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
