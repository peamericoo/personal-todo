# Implantação no Railway (MCP-Personal-Bundle)

Registro da configuração do serviço em produção. **Nenhum segredo neste arquivo.**

| Item | Valor |
|---|---|
| Projeto | `MCP-Personal-Bundle` (ambiente `production`) |
| Serviço | `personal-todo` |
| Domínio público | `https://personal-todo-production.up.railway.app` (`/mcp`, `/events`, `/health`) |
| Domínio privado | `personal-todo.railway.internal` |
| Build | `Dockerfile` da raiz (Rust → `debian:bookworm-slim`) |
| Origem do deploy | `railway up` a partir deste diretório (serviço sem repositório vinculado) |
| Volume | `todo-data`, montado em `/data` (500 MB) |
| Banco | SQLite em `DATABASE_PATH=/data/todo.sqlite3` (definido no Dockerfile) |
| Variáveis | `MCP_TOKEN` (segredo, ≥ 32 caracteres); `PORT` é injetada pelo Railway |

Os outros serviços do mesmo projeto (`mcp-glpi`, `mcp-solution-portal-http`, `mcp-solution-wiki`, `mcp-context7`, `mcp-svelte`, `mcp-gsap`, `mcp-aicanvas`, `mcp-rea`) não são afetados por este repositório.

## Deploy

```sh
railway link --project MCP-Personal-Bundle --environment production --service personal-todo
railway up --service personal-todo --detach
railway logs --service personal-todo
curl -fsS https://personal-todo-production.up.railway.app/health
```

## Migração 0.2 → 0.3

Somente aditiva e automática na inicialização: cria as tabelas `projetos` e `colunas`, adiciona `coluna_id`, `posicao` e `prioridade` em `items` e semeia o Kanban pessoal. Dados existentes não são alterados. Antes do deploy, faça uma cópia do banco:

```sh
railway ssh --service personal-todo -- sh -c 'cd /data && tar czf - todo.sqlite3*' > backup-todo-$(date +%F).tgz
```

## Tempo real

`GET /events` (mesmo `Authorization: Bearer`) é um fluxo SSE. Cada ferramenta de escrita MCP emite `event: mudanca` com `{"rev":N,"ferramenta":"..."}`; o servidor envia keep-alive a cada 15 s. O desktop assina esse fluxo e recarrega o que estiver na tela. Uma conexão aberta mantém o serviço acordado.
