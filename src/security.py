import re

def validate_readonly_sql(sql: str) -> None:
    """Valida se a instrução SQL é estritamente uma consulta SELECT segura."""
    cleaned_sql = sql.strip()     
    if not re.match(r"^SELECT\b", cleaned_sql, re.IGNORECASE):
        raise ValueError("Apenas consultas SELECT são permitidas nesta ferramenta.")  
    if ";" in cleaned_sql.rstrip(";"):
        raise ValueError("Múltiplos comandos SQL não são permitidos.")
