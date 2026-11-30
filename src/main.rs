mod store;
use axum::{
    extract::{DefaultBodyLimit, State},
    http::{header, HeaderMap, HeaderValue, StatusCode},
    response::{
        sse::{Event, KeepAlive, Sse},
        IntoResponse, Response,
    },
    routing::{get, post},
    Json, Router,
};
use rusqlite::Connection;
use serde_json::{json, Value};
use std::{
    convert::Infallible,
    env,
    sync::{
        atomic::{AtomicU64, Ordering},
        Arc, Mutex, OnceLock,
    },
    time::Duration,
};
use subtle::ConstantTimeEq;
use tokio::sync::broadcast;
use tokio_stream::{wrappers::BroadcastStream, StreamExt};

const VERSION: &str = env!("CARGO_PKG_VERSION");
const GUIDE: &str = include_str!("../docs/MCP.md");
const INSTRUCTIONS: &str = "Personal To-Do (MCP-first). Leia o guia completo com obter_guia (ou o recurso todo://guia) antes de reorganizar muita coisa. Modelo: grupo > pasta > atividade (atividade pode ter subatividades). \
Kanban: cada cartão é uma atividade colocada numa coluna (coluna_id). Existe um Kanban pessoal (projeto_id ausente/null) e um quadro por projeto. \
Colunas com conclui=true marcam o cartão como concluído ao entrar; marcar concluida=true move o cartão para a coluna de conclusão do quadro. \
Fluxo recomendado: listar_projetos → obter_quadro(projeto_id) → mover_cartoes / criar_item(coluna_id ou projeto_id ou kanban_pessoal=true). \
Use mover_cartoes com vários movimentos numa chamada para reorganizar. posicao é índice a partir de 0 dentro da coluna. \
Na lista, cada item tem ordem (manual) entre irmãos: use reordenar_itens(ids na ordem desejada) ou atualizar_item(ordem). \
Toda alteração aparece em tempo real no aplicativo desktop. Prazos em DD/MM/AAAA.";

#[derive(Clone)]
struct App {
    db: Arc<Mutex<Connection>>,
    token: Arc<String>,
    events: broadcast::Sender<String>,
    rev: Arc<AtomicU64>,
}
fn schema(properties: Value, required: &[&str]) -> Value {
    json!({"type":"object","properties":properties,"required":required,"additionalProperties":false})
}
fn tools() -> &'static Value {
    static TOOLS: OnceLock<Value> = OnceLock::new();
    TOOLS.get_or_init(|| {
        let md = "Texto em Markdown, organizado como README. Ao escrever ou editar, use títulos, listas e blocos de código quando úteis; preserve informação e formatação existentes, sem inventar conteúdo.";
        let tag_desc = "Etiquetas da atividade; lista completa, até 12, cada nome com até 32 caracteres.";
        let ro = json!({"readOnlyHint":true,"destructiveHint":false,"openWorldHint":false});
        let rw = json!({"readOnlyHint":false,"destructiveHint":false,"openWorldHint":false});
        let prio = json!({"type":["string","null"],"enum":["baixa","media","alta","urgente",null]});
        let color = json!({"type":["string","null"],"description":"Cor #RRGGBB"});
        json!([
 {"name":"criar_item","annotations":rw,"description":"Cria grupo, pasta ou atividade. Pasta fica em grupo/pasta; atividade em pasta/atividade ou na raiz. Para criar um cartão de Kanban informe coluna_id, ou projeto_id (entra na primeira coluna do projeto), ou kanban_pessoal=true.","inputSchema":schema(json!({"tipo":{"type":"string","enum":["grupo","pasta","atividade"]},"titulo":{"type":"string"},"pai_id":{"type":["integer","null"]},"descricao":{"type":["string","null"],"description":md},"prazo":{"type":["string","null"],"description":"DD/MM/AAAA"},"lembrete_utc":{"type":["string","null"],"description":"Data e hora ISO 8601 com fuso; armazenado em UTC"},"tags":{"type":["array","null"],"items":{"type":"string"},"description":tag_desc},"prioridade":prio,"coluna_id":{"type":["integer","null"],"description":"Coluna do quadro onde o cartão entra"},"projeto_id":{"type":["integer","null"],"description":"Coloca o cartão no quadro do projeto (primeira coluna se coluna_id ausente)"},"kanban_pessoal":{"type":"boolean","description":"true coloca na primeira coluna do Kanban pessoal"},"posicao":{"type":"integer","minimum":0,"description":"Índice dentro da coluna; padrão: fim"},"ordem":{"type":"integer","minimum":0,"description":"Índice entre irmãos na lista; padrão: fim"}}), &["tipo","titulo"])},
 {"name":"listar_itens","description":"Lista itens em páginas resumidas. Use proximo_cursor na próxima consulta; detalhes=true inclui descrição e datas de registro. Filtros de quadro: coluna_id, projeto_id, prioridade.","annotations":ro,"inputSchema":schema(json!({"pai_id":{"type":"integer"},"tipo":{"type":"string","enum":["grupo","pasta","atividade"]},"concluida":{"type":"boolean"},"busca":{"type":"string"},"prioridade":{"type":"string","enum":["baixa","media","alta","urgente"]},"coluna_id":{"type":"integer"},"projeto_id":{"type":"integer"},"limite":{"type":"integer","minimum":1,"maximum":500},"cursor":{"type":"integer","minimum":0},"detalhes":{"type":"boolean"}}), &[])},
 {"name":"obter_item","description":"Obtém detalhes e uma página resumida de filhos diretos. Descrições podem conter Markdown; mantenha a estrutura ao editá-las. Continue com listar_itens e proximo_cursor.","annotations":ro,"inputSchema":schema(json!({"id":{"type":"integer"},"limite":{"type":"integer","minimum":1,"maximum":500},"cursor":{"type":"integer","minimum":0}}), &["id"])},
 {"name":"atualizar_item","annotations":rw,"description":"Altera título, descrição, prazo, tags, prioridade, conclusão, pai ou lugar no quadro. Use null para remover prazo, descrição, pai, prioridade ou tirar do quadro (coluna_id=null). Concluir move o cartão para a coluna de conclusão. Não permite ciclos.","inputSchema":schema(json!({"id":{"type":"integer"},"titulo":{"type":"string"},"descricao":{"type":["string","null"],"description":md},"prazo":{"type":["string","null"],"description":"DD/MM/AAAA"},"lembrete_utc":{"type":["string","null"],"description":"Data e hora ISO 8601 com fuso; armazenado em UTC"},"tags":{"type":["array","null"],"items":{"type":"string"},"description":tag_desc},"prioridade":prio,"concluida":{"type":"boolean"},"pai_id":{"type":["integer","null"]},"coluna_id":{"type":["integer","null"]},"projeto_id":{"type":["integer","null"]},"kanban_pessoal":{"type":"boolean"},"posicao":{"type":"integer","minimum":0},"ordem":{"type":"integer","minimum":0,"description":"Nova posição entre irmãos (0 = topo). Ao trocar pai_id sem ordem, vai para o fim."}}), &["id"])},
 {"name":"excluir_item","annotations":{"readOnlyHint":false,"destructiveHint":true,"openWorldHint":false},"description":"Exclui item e TODOS os seus descendentes permanentemente. Exige confirmar=true.","inputSchema":schema(json!({"id":{"type":"integer"},"confirmar":{"type":"boolean"}}), &["id","confirmar"])},
 {"name":"reordenar_itens","annotations":rw,"description":"Define a ordem manual de itens irmãos (mesmo pai_id; atividades e contêineres são ordenados separadamente). Informe ids na ordem desejada; irmãos não citados vão depois, mantendo a ordem relativa.","inputSchema":schema(json!({"ids":{"type":"array","items":{"type":"integer"},"minItems":1,"maxItems":500}}), &["ids"])},
 {"name":"obter_guia","annotations":ro,"description":"Retorna o guia de operação desta aplicação (modelo de dados, regras do Kanban, fluxos recomendados e boas práticas de gestão). Leia antes de grandes reorganizações.","inputSchema":schema(json!({}), &[])},
 {"name":"obter_quadro","annotations":ro,"description":"Retorna um quadro Kanban completo em uma chamada: colunas ordenadas com cartões compactos (id, titulo, prioridade, prazo, tags, subtarefas). Sem projeto_id = Kanban pessoal.","inputSchema":schema(json!({"projeto_id":{"type":["integer","null"]},"incluir_concluidas":{"type":"boolean","description":"Padrão true"},"limite_por_coluna":{"type":"integer","minimum":1,"maximum":500,"description":"Padrão 100; 'ocultos' indica o restante"}}), &[])},
 {"name":"mover_cartoes","annotations":rw,"description":"Move um ou mais cartões (atividades) entre colunas e/ou reordena, atomicamente. Cada movimento: id, coluna_id (null tira do quadro) e posicao opcional (índice; padrão fim). Pode trazer qualquer atividade para o quadro.","inputSchema":schema(json!({"movimentos":{"type":"array","minItems":1,"maxItems":100,"items":{"type":"object","properties":{"id":{"type":"integer"},"coluna_id":{"type":["integer","null"]},"posicao":{"type":"integer","minimum":0}},"required":["id","coluna_id"],"additionalProperties":false}}}), &["movimentos"])},
 {"name":"gerenciar_coluna","annotations":rw,"description":"Cria, atualiza, exclui ou reordena colunas de um quadro. criar: titulo (+projeto_id para quadro de projeto; ausente = pessoal). atualizar: id + campos. excluir: id (+mover_cartoes_para; sem isso os cartões saem do quadro mas não são apagados). reordenar: projeto_id + ordem com todos os ids.","inputSchema":schema(json!({"acao":{"type":"string","enum":["criar","atualizar","excluir","reordenar"]},"id":{"type":"integer"},"projeto_id":{"type":["integer","null"]},"titulo":{"type":"string"},"cor":color,"limite_wip":{"type":["integer","null"],"minimum":1,"description":"Limite de cartões em andamento"},"conclui":{"type":"boolean","description":"Cartões nesta coluna ficam concluídos"},"posicao":{"type":"integer","minimum":0},"mover_cartoes_para":{"type":"integer"},"ordem":{"type":"array","items":{"type":"integer"}}}), &["acao"])},
 {"name":"listar_projetos","annotations":ro,"description":"Lista projetos com progresso (total, concluidos, atrasados, progresso %). Arquivados ficam de fora salvo status='arquivado' ou incluir_arquivados=true.","inputSchema":schema(json!({"status":{"type":"string","enum":["planejado","ativo","pausado","concluido","arquivado"]},"busca":{"type":"string"},"incluir_arquivados":{"type":"boolean"},"detalhes":{"type":"boolean","description":"Inclui descrição"}}), &[])},
 {"name":"gerenciar_projeto","annotations":{"readOnlyHint":false,"destructiveHint":true,"openWorldHint":false},"description":"Cria, atualiza ou exclui projetos. criar: nome (+descricao, cor, emoji, status, prazo, colunas opcionais; padrão Backlog/A fazer/Em andamento/Em revisão/Concluído). excluir exige confirmar=true; excluir_tarefas=true também apaga os cartões, senão eles só saem do quadro.","inputSchema":schema(json!({"acao":{"type":"string","enum":["criar","atualizar","excluir"]},"id":{"type":"integer"},"nome":{"type":"string"},"descricao":{"type":["string","null"],"description":md},"cor":color,"emoji":{"type":["string","null"]},"status":{"type":"string","enum":["planejado","ativo","pausado","concluido","arquivado"]},"prazo":{"type":["string","null"],"description":"DD/MM/AAAA"},"posicao":{"type":"integer","minimum":0},"colunas":{"type":"array","items":{"type":"string"},"description":"Somente em criar: títulos das colunas"},"confirmar":{"type":"boolean"},"excluir_tarefas":{"type":"boolean"}}), &["acao"])}
])
    })
}
async fn health() -> &'static str {
    "ok"
}
fn authorize(app: &App, headers: &HeaderMap) -> Option<Response> {
    let expected = format!("Bearer {}", app.token);
    let actual = headers
        .get("authorization")
        .and_then(|v| v.to_str().ok())
        .unwrap_or("");
    if expected.as_bytes().ct_eq(actual.as_bytes()).unwrap_u8() != 1 {
        return Some((StatusCode::UNAUTHORIZED, "Unauthorized").into_response());
    }
    if let Some(origin) = headers.get("origin") {
        if !origin.as_bytes().is_empty() {
            return Some(
                (StatusCode::FORBIDDEN, "Browser origins are not supported").into_response(),
            );
        }
    }
    None
}
/// Fluxo SSE para clientes (desktop) receberem alterações feitas pela IA ou por outro cliente.
async fn events_stream(State(app): State<App>, headers: HeaderMap) -> Response {
    if let Some(denied) = authorize(&app, &headers) {
        return denied;
    }
    let rx = app.events.subscribe();
    let first = tokio_stream::once(Ok::<Event, Infallible>(
        Event::default()
            .event("conectado")
            .data(json!({"rev":app.rev.load(Ordering::SeqCst)}).to_string()),
    ));
    let rest = BroadcastStream::new(rx).map(|m| {
        Ok::<Event, Infallible>(match m {
            Ok(data) => Event::default().event("mudanca").data(data),
            Err(_) => Event::default()
                .event("mudanca")
                .data("{\"ressincronizar\":true}"),
        })
    });
    let mut response = Sse::new(first.chain(rest))
        .keep_alive(KeepAlive::new().interval(Duration::from_secs(15)))
        .into_response();
    let h = response.headers_mut();
    h.insert(header::CACHE_CONTROL, HeaderValue::from_static("no-cache"));
    h.insert("x-accel-buffering", HeaderValue::from_static("no"));
    response
}
async fn mcp(State(app): State<App>, headers: HeaderMap, Json(req): Json<Value>) -> Response {
    if let Some(denied) = authorize(&app, &headers) {
        return denied;
    }
    let Some(id) = req.get("id") else {
        return StatusCode::ACCEPTED.into_response();
    };
    let method = req.get("method").and_then(Value::as_str).unwrap_or("");
    let response = match method {
        "initialize" => {
            let requested = req
                .pointer("/params/protocolVersion")
                .and_then(Value::as_str)
                .unwrap_or("2025-03-26");
            let version = if ["2025-03-26", "2025-06-18", "2025-11-25"].contains(&requested) {
                requested
            } else {
                "2025-06-18"
            };
            json!({"jsonrpc":"2.0","id":id,"result":{"protocolVersion":version,"capabilities":{"tools":{},"resources":{}},"serverInfo":{"name":"personal-todo","version":VERSION},"instructions":INSTRUCTIONS}})
        }
        "ping" => json!({"jsonrpc":"2.0","id":id,"result":{}}),
        "tools/list" => json!({"jsonrpc":"2.0","id":id,"result":{"tools":tools()}}),
        "resources/list" => json!({"jsonrpc":"2.0","id":id,"result":{"resources":[{"uri":"todo://guia","name":"Guia do Personal To-Do","description":"Como a IA deve operar tarefas, Kanban e projetos","mimeType":"text/markdown"}]}}),
        "resources/templates/list" => json!({"jsonrpc":"2.0","id":id,"result":{"resourceTemplates":[]}}),
        "resources/read" => {
            if req.pointer("/params/uri").and_then(Value::as_str) == Some("todo://guia") {
                json!({"jsonrpc":"2.0","id":id,"result":{"contents":[{"uri":"todo://guia","mimeType":"text/markdown","text":GUIDE}]}})
            } else {
                json!({"jsonrpc":"2.0","id":id,"error":{"code":-32002,"message":"Recurso não encontrado"}})
            }
        }
        "tools/call" => {
            let name = req
                .pointer("/params/name")
                .and_then(Value::as_str)
                .unwrap_or("");
            let args = req
                .pointer("/params/arguments")
                .cloned()
                .unwrap_or(json!({}));
            if name == "obter_guia" {
                return Json(json!({"jsonrpc":"2.0","id":id,"result":{"content":[{"type":"text","text":GUIDE}]}})).into_response();
            }
            let db = app.db.clone();
            let tool = name.to_string();
            let result = tokio::task::spawn_blocking(move || {
                db.lock()
                    .map_err(|_| "Banco indisponível".to_string())
                    .and_then(|mut db| store::call(&mut db, &tool, &args))
            })
            .await
            .unwrap_or_else(|_| Err("Falha interna".into()));
            match result {
                Ok(v) => {
                    if store::ESCRITA.contains(&name) {
                        let rev = app.rev.fetch_add(1, Ordering::SeqCst) + 1;
                        let _ = app
                            .events
                            .send(json!({"rev":rev,"ferramenta":name}).to_string());
                    }
                    json!({"jsonrpc":"2.0","id":id,"result":{"content":[{"type":"text","text":v.to_string()}]}})
                }
                Err(e) => {
                    json!({"jsonrpc":"2.0","id":id,"result":{"isError":true,"content":[{"type":"text","text":e}]}})
                }
            }
        }
        _ => json!({"jsonrpc":"2.0","id":id,"error":{"code":-32601,"message":"Method not found"}}),
    };
    Json(response).into_response()
}
#[tokio::main]
async fn main() {
    let token = env::var("MCP_TOKEN").expect("MCP_TOKEN obrigatório");
    assert!(
        token.len() >= 32,
        "MCP_TOKEN deve ter no mínimo 32 caracteres"
    );
    let path = env::var("DATABASE_PATH").unwrap_or_else(|_| "todo.sqlite3".into());
    let db = Connection::open(path).expect("falha ao abrir banco");
    store::init(&db).expect("falha ao iniciar banco");
    let (events, _) = broadcast::channel(256);
    let state = App {
        db: Arc::new(Mutex::new(db)),
        token: Arc::new(token),
        events,
        rev: Arc::new(AtomicU64::new(0)),
    };
    let app = Router::new()
        .route("/health", get(health))
        .route("/mcp", post(mcp))
        .route("/events", get(events_stream))
        .layer(DefaultBodyLimit::max(262144))
        .with_state(state);
    let port = env::var("PORT").unwrap_or_else(|_| "8080".into());
    let listener = tokio::net::TcpListener::bind(format!("0.0.0.0:{port}"))
        .await
        .unwrap();
    axum::serve(listener, app).await.unwrap();
}
