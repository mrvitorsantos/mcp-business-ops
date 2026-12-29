# Business Ops MCP Server (`business-ops-mcp`)

Servidor padronizado via **Model Context Protocol (MCP)** desenvolvido em Python (`FastMCP`) para conectar LLMs (como Claude Desktop, Cursor ou agentes customizados) aos dados operacionais de pequenas e médias empresas (PME) — integrando PostgreSQL (estoque e pedidos) com APIs externas (câmbio USD/BRL).

---

## 🏗️ Arquitetura

```mermaid
flowchart LR
    U[Usuário / Gestor] -->|Linguagem Natural| C[Cliente MCP<br/>Claude Desktop / Cursor]
    C <-->|Protocolo MCP<br/>stdio ou HTTP| S[business-ops-mcp<br/>Python + FastMCP]
    S -->|Validação + Log JSON| L[(stdout / Audit Logs)]
    S -->|SQL Read-Only / Write Controlado| DB[(PostgreSQL 16<br/>products, orders)]
    S -->|HTTPS GET| API[API REST Externa<br/>AwesomeAPI USD-BRL]
```

---

## ✨ Funcionalidades e Ferramentas (MCP Tools & Resources)

| Tipo | Nome / URI | Permissão | Descrição |
| :--- | :--- | :--- | :--- |
| **Resource** | `db://schema` | `read` | Expõe o schema atualizado das tabelas públicas (`products`, `orders`). |
| **Tool** | `run_readonly_sql` | `read` | Executa consultas `SELECT` seguras validadas por regex e com sessão em modo `READ ONLY` no SGBD. |
| **Tool** | `get_low_stock_products` | `read` | Lista produtos com saldo atual abaixo do estoque mínimo de segurança. |
| **Tool** | `adjust_stock` | `write` | Atualiza o estoque de um produto (protegido pela feature flag `ALLOW_WRITE_TOOLS=true`). |
| **Tool** | `get_usd_to_brl_rate` | `external_api` | Consulta a cotação USD/BRL em tempo real via AwesomeAPI (com timeout de 5s). |

---

## 🛡️ Segurança e Auditoria

1. **Defesa em Profundidade em SQL:** 
   - Conexões de leitura configuradas estritamente com `conn.read_only = True` no driver PostgreSQL (`psycopg 3`).
   - Validação sintática em Python que rejeita qualquer instrução diferente de `SELECT` e bloqueia múltiplos comandos separados por ponto e vírgula (prevenção contra SQL Injection).
2. **Controle de Escrita:**
   - Ferramentas de modificação de dados (`adjust_stock`) são desabilitadas por padrão (`ALLOW_WRITE_TOOLS=false`).
3. **Auditoria Estruturada:**
   - Todas as chamadas de ferramentas emitem logs em formato JSON contendo timestamp UTC, ferramenta, permissão, argumentos, status, latência (`duration_ms`) e erros (`stderr` no modo `stdio` para não interferir no protocolo JSON-RPC, e `stdout` nos modos HTTP/SSE).

---

## 🚀 Guia de Início Rápido (Docker Compose)

A forma mais rápida de subir o ambiente completo (PostgreSQL com massa de dados inicial + Servidor MCP) é utilizando o Docker Compose:

1. Clone o repositório e acesse a pasta do projeto.
2. Copie o arquivo de exemplo de ambiente:
   ```bash
   cp .env.example .env
   ```
3. Suba os containers:
   ```bash
   docker compose up --build -d
   ```
4. Verifique os logs do servidor MCP:
   ```bash
   docker compose logs -f mcp
   ```

---

## 💻 Desenvolvimento Local

Se preferir executar o servidor localmente para desenvolvimento:

1. Crie e ative um ambiente virtual Python:
   ```bash
   python3 -m venv venv_linux
   source venv_linux/bin/activate
   ```
2. Instale as dependências (incluindo `pytest` para testes):
   ```bash
   pip install -e ".[dev]"
   ```
3. Suba apenas o banco PostgreSQL via Docker:
   ```bash
   docker compose up db -d
   ```
4. Execute os testes automatizados com `pytest`:
   ```bash
   pytest
   ```

---

## ⚙️ Configuração (.env)

| Variável | Padrão | Descrição |
| :--- | :--- | :--- |
| `DATABASE_URL` | `postgresql://mcp:mcp@localhost:5432/business_ops` | URL de conexão com o PostgreSQL |
| `DB_STATEMENT_TIMEOUT_MS` | `5000` | Timeout máximo (ms) por consulta SQL no PostgreSQL |
| `MAX_SQL_ROWS` | `100` | Limite máximo de linhas retornadas por `run_readonly_sql` |
| `ALLOW_WRITE_TOOLS` | `false` | Habilita ou desabilita ferramentas de escrita (`adjust_stock`) |
| `MCP_TRANSPORT` | `stdio` (código) / `streamable-http` (Docker) | Transporte MCP (`stdio`, `sse`, `streamable-http`) |
| `MCP_HOST` | `0.0.0.0` | Host do servidor MCP |
| `MCP_PORT` | `8000` | Porta do servidor MCP |

---

## 🔌 Integração com Clientes MCP (Claude Desktop / Cursor)

Para conectar o servidor MCP ao **Claude Desktop** via transporte `stdio`, adicione a seguinte configuração no seu arquivo `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "business-ops": {
      "command": "python",
      "args": ["/caminho/para/mcp-business-ops/src/server.py"],
      "env": {
        "DATABASE_URL": "postgresql://mcp:mcp@localhost:5432/business_ops",
        "ALLOW_WRITE_TOOLS": "false",
        "MCP_TRANSPORT": "stdio"
      }
    }
  }
}
```

---

## 📄 Licença

Projeto desenvolvido para fins educacionais e de demonstração de arquitetura baseada em Model Context Protocol (MCP).
