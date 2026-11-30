use chrono::{DateTime, NaiveDate, SecondsFormat, Utc};
use rusqlite::{params, params_from_iter, types::Value as SqlValue, Connection, OptionalExtension};
use serde_json::{json, Value};

type R<T> = Result<T, String>;
fn err(e: impl std::fmt::Display) -> String {
    e.to_string()
}

const PRIORIDADES: [&str; 4] = ["baixa", "media", "alta", "urgente"];
const STATUS: [&str; 5] = ["planejado", "ativo", "pausado", "concluido", "arquivado"];
/// Colunas padrão: (título, cor, conclui).
const COLUNAS_PESSOAL: [(&str, &str, bool); 5] = [
    ("Backlog", "#536c7d", false),
    ("A fazer", "#596b9b", false),
    ("Fazendo", "#886b42", false),
    ("Aguardando", "#6b5e91", false),
    ("Concluído", "#427e73", true),
];
const COLUNAS_PROJETO: [(&str, &str, bool); 5] = [
    ("Backlog", "#536c7d", false),
    ("A fazer", "#596b9b", false),
    ("Em andamento", "#886b42", false),
    ("Em revisão", "#6b5e91", false),
    ("Concluído", "#427e73", true),
];
/// Ferramentas que alteram dados; o servidor emite um evento em tempo real após cada uma.
pub const ESCRITA: [&str; 7] = [
    "reordenar_itens",
    "criar_item",
    "atualizar_item",
    "excluir_item",
    "mover_cartoes",
    "gerenciar_coluna",
    "gerenciar_projeto",
];

fn has_col(db: &Connection, table: &str, col: &str) -> R<bool> {
    db.query_row(
        "SELECT EXISTS(SELECT 1 FROM pragma_table_info(?1) WHERE name=?2)",
        params![table, col],
        |r| r.get(0),
    )
    .map_err(err)
}

pub fn init(db: &Connection) -> R<()> {
    db.execute_batch("PRAGMA foreign_keys=ON; PRAGMA journal_mode=WAL; CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY, tipo TEXT NOT NULL CHECK(tipo IN ('grupo','pasta','atividade')), titulo TEXT NOT NULL, descricao TEXT, prazo TEXT, concluida INTEGER NOT NULL DEFAULT 0, pai_id INTEGER REFERENCES items(id) ON DELETE CASCADE, criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, atualizado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP); CREATE INDEX IF NOT EXISTS idx_items_pai ON items(pai_id); CREATE INDEX IF NOT EXISTS idx_items_prazo ON items(prazo);").map_err(err)?;
    if !has_col(db, "items", "lembrete_utc")? {
        db.execute("ALTER TABLE items ADD COLUMN lembrete_utc TEXT", [])
            .map_err(err)?;
    }
    if !has_col(db, "items", "tags")? {
        db.execute(
            "ALTER TABLE items ADD COLUMN tags TEXT NOT NULL DEFAULT '[]'",
            [],
        )
        .map_err(err)?;
    }
    db.execute_batch("CREATE TABLE IF NOT EXISTS projetos(id INTEGER PRIMARY KEY, nome TEXT NOT NULL, descricao TEXT, cor TEXT, emoji TEXT, status TEXT NOT NULL DEFAULT 'ativo', prazo TEXT, posicao INTEGER NOT NULL DEFAULT 0, criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, atualizado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS colunas(id INTEGER PRIMARY KEY, projeto_id INTEGER REFERENCES projetos(id) ON DELETE CASCADE, titulo TEXT NOT NULL, cor TEXT, limite_wip INTEGER, conclui INTEGER NOT NULL DEFAULT 0, posicao INTEGER NOT NULL DEFAULT 0, criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP); CREATE INDEX IF NOT EXISTS idx_colunas_projeto ON colunas(projeto_id,posicao);").map_err(err)?;
    if !has_col(db, "items", "coluna_id")? {
        db.execute(
            "ALTER TABLE items ADD COLUMN coluna_id INTEGER REFERENCES colunas(id) ON DELETE SET NULL",
            [],
        )
        .map_err(err)?;
    }
    if !has_col(db, "items", "posicao")? {
        db.execute(
            "ALTER TABLE items ADD COLUMN posicao INTEGER NOT NULL DEFAULT 0",
            [],
        )
        .map_err(err)?;
    }
    if !has_col(db, "items", "ordem")? {
        db.execute("ALTER TABLE items ADD COLUMN ordem INTEGER NOT NULL DEFAULT 0", [])
            .map_err(err)?;
    }
    if !has_col(db, "items", "prioridade")? {
        db.execute("ALTER TABLE items ADD COLUMN prioridade TEXT", [])
            .map_err(err)?;
    }
    db.execute(
        "CREATE INDEX IF NOT EXISTS idx_items_coluna ON items(coluna_id,posicao)",
        [],
    )
    .map_err(err)?;
    let personal: i64 = db
        .query_row(
            "SELECT COUNT(*) FROM colunas WHERE projeto_id IS NULL",
            [],
            |r| r.get(0),
        )
        .map_err(err)?;
    if personal == 0 {
        seed_columns(db, None, &COLUNAS_PESSOAL)?;
    }
    Ok(())
}
fn seed_columns(db: &Connection, projeto: Option<i64>, defs: &[(&str, &str, bool)]) -> R<()> {
    for (i, (titulo, cor, conclui)) in defs.iter().enumerate() {
        db.execute(
            "INSERT INTO colunas(projeto_id,titulo,cor,conclui,posicao) VALUES(?1,?2,?3,?4,?5)",
            params![projeto, titulo, cor, conclui, i as i64],
        )
        .map_err(err)?;
    }
    Ok(())
}

// ---------- validação ----------
fn id(a: &Value) -> R<i64> {
    a.get("id")
        .and_then(Value::as_i64)
        .filter(|n| *n > 0)
        .ok_or("id inválido".into())
}
fn title(v: &Value) -> R<&str> {
    v.as_str()
        .map(str::trim)
        .filter(|s| !s.is_empty() && s.chars().count() <= 500)
        .ok_or("título deve conter de 1 a 500 caracteres".into())
}
fn opt_text(v: Option<&Value>, field: &str) -> R<Option<String>> {
    match v {
        None | Some(Value::Null) => Ok(None),
        Some(Value::String(s)) if s.len() <= 20000 => Ok(Some(s.clone())),
        _ => Err(format!("{field} inválida ou longa demais")),
    }
}
fn date(v: Option<&Value>) -> R<Option<String>> {
    let Some(s) = opt_text(v, "prazo")? else {
        return Ok(None);
    };
    let d = NaiveDate::parse_from_str(&s, "%d/%m/%Y")
        .map_err(|_| "prazo inválido: use DD/MM/AAAA".to_string())?;
    if d.format("%d/%m/%Y").to_string() != s {
        return Err("prazo inválido: use DD/MM/AAAA".into());
    }
    Ok(Some(d.format("%Y-%m-%d").to_string()))
}
fn show_date(d: Option<String>) -> Option<String> {
    d.and_then(|d| NaiveDate::parse_from_str(&d, "%Y-%m-%d").ok())
        .map(|d| d.format("%d/%m/%Y").to_string())
}
fn reminder(v: Option<&Value>) -> R<Option<String>> {
    let Some(s) = opt_text(v, "lembrete")? else {
        return Ok(None);
    };
    let dt = DateTime::parse_from_rfc3339(&s)
        .map_err(|_| "lembrete inválido: use data e hora ISO 8601 com fuso".to_string())?;
    Ok(Some(
        dt.with_timezone(&Utc)
            .to_rfc3339_opts(SecondsFormat::Secs, true),
    ))
}
fn tags(v: Option<&Value>) -> R<String> {
    let list = match v {
        None | Some(Value::Null) => vec![],
        Some(Value::Array(a)) if a.len() <= 12 => a.clone(),
        _ => return Err("tags devem ser uma lista com até 12 nomes".into()),
    };
    let mut names: Vec<String> = Vec::new();
    for value in list {
        let name = value
            .as_str()
            .map(str::trim)
            .filter(|x| !x.is_empty() && x.chars().count() <= 32 && !x.contains(','))
            .ok_or("tag inválida (use até 32 caracteres, sem vírgulas)")?;
        if !names.iter().any(|x| x.eq_ignore_ascii_case(name)) {
            names.push(name.to_string());
        }
    }
    serde_json::to_string(&names).map_err(err)
}
fn json_tags(value: String) -> Value {
    serde_json::from_str(&value).unwrap_or_else(|_| json!([]))
}
fn parent(v: Option<&Value>) -> R<Option<i64>> {
    match v {
        None | Some(Value::Null) => Ok(None),
        Some(n) => n
            .as_i64()
            .filter(|x| *x > 0)
            .map(Some)
            .ok_or("pai_id inválido".into()),
    }
}
fn positive(v: Option<&Value>, field: &str) -> R<Option<i64>> {
    match v {
        None | Some(Value::Null) => Ok(None),
        Some(n) => n
            .as_i64()
            .filter(|x| *x > 0)
            .map(Some)
            .ok_or(format!("{field} inválido")),
    }
}
fn index(v: Option<&Value>) -> R<Option<i64>> {
    match v {
        None | Some(Value::Null) => Ok(None),
        Some(n) => n
            .as_i64()
            .filter(|x| *x >= 0)
            .map(Some)
            .ok_or("posicao inválida: use um índice a partir de 0".into()),
    }
}
fn priority(v: Option<&Value>) -> R<Option<String>> {
    match v {
        None | Some(Value::Null) => Ok(None),
        Some(Value::String(s)) if PRIORIDADES.contains(&s.as_str()) => Ok(Some(s.clone())),
        _ => Err("prioridade inválida: use baixa, media, alta ou urgente".into()),
    }
}
fn color(v: Option<&Value>) -> R<Option<String>> {
    match v {
        None | Some(Value::Null) => Ok(None),
        Some(Value::String(s))
            if s.len() == 7
                && s.starts_with('#')
                && s[1..].chars().all(|c| c.is_ascii_hexdigit()) =>
        {
            Ok(Some(s.to_lowercase()))
        }
        _ => Err("cor inválida: use #RRGGBB".into()),
    }
}
fn emoji(v: Option<&Value>) -> R<Option<String>> {
    match v {
        None | Some(Value::Null) => Ok(None),
        Some(Value::String(s)) if s.trim().is_empty() => Ok(None),
        Some(Value::String(s)) if s.chars().count() <= 8 => Ok(Some(s.trim().to_string())),
        _ => Err("emoji inválido".into()),
    }
}
fn wip(v: Option<&Value>) -> R<Option<i64>> {
    match v {
        None | Some(Value::Null) => Ok(None),
        Some(n) => n
            .as_i64()
            .filter(|x| *x >= 1 && *x <= 999)
            .map(Some)
            .ok_or("limite_wip inválido: use de 1 a 999 ou null".into()),
    }
}
fn flag(a: &Value, key: &str) -> R<Option<bool>> {
    match a.get(key) {
        None | Some(Value::Null) => Ok(None),
        Some(Value::Bool(b)) => Ok(Some(*b)),
        _ => Err(format!("{key} inválido")),
    }
}
fn status(v: Option<&Value>) -> R<Option<String>> {
    match v {
        None | Some(Value::Null) => Ok(None),
        Some(Value::String(s)) if STATUS.contains(&s.as_str()) => Ok(Some(s.clone())),
        _ => Err("status inválido: use planejado, ativo, pausado, concluido ou arquivado".into()),
    }
}
/// Remove chaves nulas, listas vazias e zeros de posição para respostas compactas.
fn compact(mut v: Value, keys: &[&str]) -> Value {
    if let Some(o) = v.as_object_mut() {
        for k in keys {
            let empty = match o.get(*k) {
                Some(Value::Null) => true,
                Some(Value::Array(a)) => a.is_empty(),
                _ => false,
            };
            if empty {
                o.remove(*k);
            }
        }
    }
    v
}

// ---------- itens ----------
fn kind(db: &Connection, id: i64) -> R<String> {
    db.query_row("SELECT tipo FROM items WHERE id=?1", [id], |r| r.get(0))
        .optional()
        .map_err(err)?
        .ok_or("item não encontrado".into())
}
fn validate_parent(db: &Connection, t: &str, p: Option<i64>, self_id: Option<i64>) -> R<()> {
    if let Some(p) = p {
        let pt = kind(db, p)?;
        if !matches!(
            (t, pt.as_str()),
            ("pasta", "grupo" | "pasta") | ("atividade", "pasta" | "atividade")
        ) {
            return Err(
                "hierarquia inválida: pasta em grupo/pasta; atividade em pasta/atividade".into(),
            );
        }
        if let Some(id) = self_id {
            let cycle:bool=db.query_row("WITH RECURSIVE descendants(id) AS (SELECT ?1 UNION SELECT items.id FROM items JOIN descendants ON items.pai_id=descendants.id) SELECT EXISTS(SELECT 1 FROM descendants WHERE id=?2)",params![id,p],|r|r.get(0)).map_err(err)?;
            if cycle {
                return Err("não é possível mover item para si ou descendente".into());
            }
        }
    }
    Ok(())
}
const BOARD_KEYS: [&str; 4] = ["coluna_id", "posicao", "projeto_id", "prioridade"];
fn board_fields(mut v: Value) -> Value {
    if v["coluna_id"].is_null() {
        if let Some(o) = v.as_object_mut() {
            o.remove("posicao");
        }
    }
    compact(v, &BOARD_KEYS)
}
fn row(r: &rusqlite::Row<'_>) -> rusqlite::Result<Value> {
    Ok(board_fields(
        json!({"id":r.get::<_,i64>(0)?,"tipo":r.get::<_,String>(1)?,"titulo":r.get::<_,String>(2)?,"descricao":r.get::<_,Option<String>>(3)?,"prazo":show_date(r.get(4)?),"concluida":r.get::<_,bool>(5)?,"pai_id":r.get::<_,Option<i64>>(6)?,"criado_em_utc":r.get::<_,String>(7)?,"atualizado_em_utc":r.get::<_,String>(8)?,"lembrete_utc":r.get::<_,Option<String>>(9)?,"tags":json_tags(r.get::<_,String>(10)?),"coluna_id":r.get::<_,Option<i64>>(11)?,"posicao":r.get::<_,i64>(12)?,"prioridade":r.get::<_,Option<String>>(13)?,"projeto_id":r.get::<_,Option<i64>>(14)?,"ordem":r.get::<_,i64>(15)?}),
    ))
}
const COL: &str = "id,tipo,titulo,descricao,prazo,concluida,pai_id,criado_em,atualizado_em,lembrete_utc,tags,coluna_id,posicao,prioridade,(SELECT projeto_id FROM colunas WHERE colunas.id=items.coluna_id),ordem";
const SUMMARY: &str = "id,tipo,titulo,prazo,concluida,pai_id,lembrete_utc,tags,coluna_id,posicao,prioridade,(SELECT projeto_id FROM colunas WHERE colunas.id=items.coluna_id),ordem";
fn summary_row(r: &rusqlite::Row<'_>) -> rusqlite::Result<Value> {
    Ok(board_fields(
        json!({"id":r.get::<_,i64>(0)?,"tipo":r.get::<_,String>(1)?,"titulo":r.get::<_,String>(2)?,"prazo":show_date(r.get(3)?),"concluida":r.get::<_,bool>(4)?,"pai_id":r.get::<_,Option<i64>>(5)?,"lembrete_utc":r.get::<_,Option<String>>(6)?,"tags":json_tags(r.get::<_,String>(7)?),"coluna_id":r.get::<_,Option<i64>>(8)?,"posicao":r.get::<_,i64>(9)?,"prioridade":r.get::<_,Option<String>>(10)?,"projeto_id":r.get::<_,Option<i64>>(11)?,"ordem":r.get::<_,i64>(12)?}),
    ))
}
fn get(db: &Connection, n: i64) -> R<Value> {
    db.query_row(&format!("SELECT {COL} FROM items WHERE id=?1"), [n], row)
        .optional()
        .map_err(err)?
        .ok_or("item não encontrado".into())
}
fn get_summary(db: &Connection, n: i64) -> R<Value> {
    db.query_row(
        &format!("SELECT {SUMMARY} FROM items WHERE id=?1"),
        [n],
        summary_row,
    )
    .optional()
    .map_err(err)?
    .ok_or("item não encontrado".into())
}

// ---------- ordem manual na lista ----------
/// Irmãos que compartilham a ordenação: mesmo pai e mesma família (contêineres ou atividades).
fn siblings(db: &Connection, pai: Option<i64>, tipo: &str, except: i64) -> R<Vec<i64>> {
    let family = if tipo == "atividade" { "tipo='atividade'" } else { "tipo<>'atividade'" };
    let mut st = db
        .prepare(&format!("SELECT id FROM items WHERE pai_id IS ?1 AND {family} AND id<>?2 ORDER BY ordem, lower(titulo), id"))
        .map_err(err)?;
    let ids = st
        .query_map(params![pai, except], |r| r.get(0))
        .map_err(err)?
        .collect::<Result<Vec<i64>, _>>()
        .map_err(err)?;
    Ok(ids)
}
fn set_order(db: &Connection, ids: &[i64]) -> R<()> {
    let mut st = db
        .prepare_cached("UPDATE items SET ordem=?1 WHERE id=?2 AND ordem<>?1")
        .map_err(err)?;
    for (i, id) in ids.iter().enumerate() {
        st.execute(params![i as i64, id]).map_err(err)?;
    }
    Ok(())
}
/// Insere o item na posição `at` entre os irmãos (fim se None) e renumera.
fn place_in_list(db: &Connection, item: i64, at: Option<i64>) -> R<()> {
    let (pai, tipo): (Option<i64>, String) = db
        .query_row("SELECT pai_id,tipo FROM items WHERE id=?1", [item], |r| {
            Ok((r.get(0)?, r.get(1)?))
        })
        .map_err(err)?;
    let mut ids = siblings(db, pai, &tipo, item)?;
    let at = at
        .map(|i| (i.max(0) as usize).min(ids.len()))
        .unwrap_or(ids.len());
    ids.insert(at, item);
    set_order(db, &ids)
}
fn reorder_items(db: &Connection, a: &Value) -> R<Value> {
    let ids: Vec<i64> = a
        .get("ids")
        .and_then(Value::as_array)
        .filter(|l| !l.is_empty() && l.len() <= 500)
        .ok_or("ids deve ser uma lista de 1 a 500 itens irmãos, na ordem desejada")?
        .iter()
        .map(|v| v.as_i64().filter(|n| *n > 0).ok_or("id inválido"))
        .collect::<Result<_, _>>()?;
    let (pai, tipo): (Option<i64>, String) = db
        .query_row("SELECT pai_id,tipo FROM items WHERE id=?1", [ids[0]], |r| {
            Ok((r.get(0)?, r.get(1)?))
        })
        .optional()
        .map_err(err)?
        .ok_or("item não encontrado")?;
    let family = |t: &str| t == "atividade";
    for id in &ids {
        let (p, t): (Option<i64>, String) = db
            .query_row("SELECT pai_id,tipo FROM items WHERE id=?1", [id], |r| {
                Ok((r.get(0)?, r.get(1)?))
            })
            .optional()
            .map_err(err)?
            .ok_or("item não encontrado")?;
        if p != pai || family(&t) != family(&tipo) {
            return Err("todos os ids devem ser irmãos (mesmo pai_id) e do mesmo grupo: atividades ou contêineres".into());
        }
    }
    // Ids não citados mantêm a ordem relativa, depois dos citados.
    let mut rest = siblings(db, pai, &tipo, 0)?;
    rest.retain(|x| !ids.contains(x));
    let mut all = ids.clone();
    all.extend(rest);
    set_order(db, &all)?;
    let items = all
        .iter()
        .map(|n| get_summary(db, *n))
        .collect::<R<Vec<_>>>()?;
    Ok(json!({"pai_id":pai,"itens":items}))
}

// ---------- quadro (kanban) ----------
/// Retorna Some(projeto_id) do quadro da coluna; None = Kanban pessoal.
fn column_board(db: &Connection, c: i64) -> R<Option<i64>> {
    db.query_row("SELECT projeto_id FROM colunas WHERE id=?1", [c], |r| {
        r.get::<_, Option<i64>>(0)
    })
    .optional()
    .map_err(err)?
    .ok_or("coluna não encontrada".into())
}
fn project_exists(db: &Connection, p: i64) -> R<()> {
    let ok: bool = db
        .query_row(
            "SELECT EXISTS(SELECT 1 FROM projetos WHERE id=?1)",
            [p],
            |r| r.get(0),
        )
        .map_err(err)?;
    if ok {
        Ok(())
    } else {
        Err("projeto não encontrado".into())
    }
}
fn first_column(db: &Connection, board: Option<i64>) -> R<i64> {
    db.query_row(
        "SELECT id FROM colunas WHERE projeto_id IS ?1 ORDER BY conclui, posicao, id LIMIT 1",
        [board],
        |r| r.get(0),
    )
    .optional()
    .map_err(err)?
    .ok_or("o quadro não tem colunas".into())
}
fn board_arg(a: &Value) -> R<Option<i64>> {
    positive(a.get("projeto_id"), "projeto_id")
}
/// Destino no quadro a partir de coluna_id / projeto_id / kanban_pessoal.
/// None = não alterar; Some(None) = remover do quadro; Some(Some(c)) = colocar na coluna c.
fn board_target(db: &Connection, a: &Value) -> R<Option<Option<i64>>> {
    if let Some(v) = a.get("coluna_id") {
        if v.is_null() {
            return Ok(Some(None));
        }
        let c = v
            .as_i64()
            .filter(|n| *n > 0)
            .ok_or("coluna_id inválido")?;
        let board = column_board(db, c)?;
        if let Some(p) = a.get("projeto_id").and_then(Value::as_i64) {
            if board != Some(p) {
                return Err("a coluna não pertence ao projeto informado".into());
            }
        }
        return Ok(Some(Some(c)));
    }
    if let Some(v) = a.get("projeto_id") {
        if v.is_null() {
            return Ok(Some(None));
        }
        let p = v
            .as_i64()
            .filter(|n| *n > 0)
            .ok_or("projeto_id inválido")?;
        project_exists(db, p)?;
        return Ok(Some(Some(first_column(db, Some(p))?)));
    }
    if flag(a, "kanban_pessoal")? == Some(true) {
        return Ok(Some(Some(first_column(db, None)?)));
    }
    Ok(None)
}
fn renumber(db: &Connection, ids: &[i64]) -> R<()> {
    let mut st = db
        .prepare_cached("UPDATE items SET posicao=?1 WHERE id=?2 AND posicao<>?1")
        .map_err(err)?;
    for (i, id) in ids.iter().enumerate() {
        st.execute(params![i as i64, id]).map_err(err)?;
    }
    Ok(())
}
fn column_cards(db: &Connection, c: i64, except: i64) -> R<Vec<i64>> {
    let mut st = db
        .prepare_cached("SELECT id FROM items WHERE coluna_id=?1 AND id<>?2 ORDER BY posicao, id")
        .map_err(err)?;
    let ids = st
        .query_map(params![c, except], |r| r.get(0))
        .map_err(err)?
        .collect::<Result<Vec<i64>, _>>()
        .map_err(err)?;
    Ok(ids)
}
/// Coloca (ou remove) uma atividade numa coluna, na posição indicada (fim se None).
/// Entrar numa coluna de conclusão marca como concluída; ir para outra coluna reabre.
fn place(db: &Connection, item: i64, col: Option<i64>, at: Option<i64>) -> R<()> {
    if kind(db, item)? != "atividade" {
        return Err("somente atividades podem ficar no quadro".into());
    }
    let old: Option<i64> = db
        .query_row("SELECT coluna_id FROM items WHERE id=?1", [item], |r| {
            r.get(0)
        })
        .map_err(err)?;
    match col {
        None => {
            db.execute(
                "UPDATE items SET coluna_id=NULL,posicao=0,atualizado_em=CURRENT_TIMESTAMP WHERE id=?1",
                [item],
            )
            .map_err(err)?;
            if let Some(o) = old {
                renumber(db, &column_cards(db, o, item)?)?;
            }
        }
        Some(c) => {
            let conclui: bool = db
                .query_row("SELECT conclui FROM colunas WHERE id=?1", [c], |r| r.get(0))
                .optional()
                .map_err(err)?
                .ok_or("coluna não encontrada")?;
            let mut ids = column_cards(db, c, item)?;
            let at = at
                .map(|i| (i.max(0) as usize).min(ids.len()))
                .unwrap_or(ids.len());
            ids.insert(at, item);
            if old != Some(c) {
                db.execute(
                    "UPDATE items SET coluna_id=?1,concluida=?2,atualizado_em=CURRENT_TIMESTAMP WHERE id=?3",
                    params![c, conclui, item],
                )
                .map_err(err)?;
            } else {
                db.execute(
                    "UPDATE items SET atualizado_em=CURRENT_TIMESTAMP WHERE id=?1",
                    [item],
                )
                .map_err(err)?;
            }
            renumber(db, &ids)?;
            if let Some(o) = old.filter(|o| *o != c) {
                renumber(db, &column_cards(db, o, item)?)?;
            }
        }
    }
    Ok(())
}
/// Mantém o quadro coerente quando a conclusão muda pela lista/checkbox.
fn sync_done_column(db: &Connection, item: i64, done: bool) -> R<()> {
    let cur: Option<(bool, Option<i64>, i64)> = db
        .query_row(
            "SELECT c.conclui,c.projeto_id,c.posicao FROM items i JOIN colunas c ON c.id=i.coluna_id WHERE i.id=?1",
            [item],
            |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)),
        )
        .optional()
        .map_err(err)?;
    let Some((conclui, board, pos)) = cur else {
        return Ok(());
    };
    if done && !conclui {
        let target: Option<i64> = db
            .query_row(
                "SELECT id FROM colunas WHERE projeto_id IS ?1 AND conclui=1 ORDER BY posicao,id LIMIT 1",
                [board],
                |r| r.get(0),
            )
            .optional()
            .map_err(err)?;
        if let Some(t) = target {
            place(db, item, Some(t), Some(0))?;
        }
    } else if !done && conclui {
        let target: Option<i64> = db
            .query_row(
                "SELECT id FROM colunas WHERE projeto_id IS ?1 AND conclui=0 ORDER BY (posicao<?2) DESC, CASE WHEN posicao<?2 THEN -posicao ELSE posicao END, id LIMIT 1",
                params![board, pos],
                |r| r.get(0),
            )
            .optional()
            .map_err(err)?;
        if let Some(t) = target {
            place(db, item, Some(t), None)?;
        }
    }
    Ok(())
}
fn column_json(r: &rusqlite::Row<'_>) -> rusqlite::Result<Value> {
    Ok(compact(
        json!({"id":r.get::<_,i64>(0)?,"titulo":r.get::<_,String>(1)?,"cor":r.get::<_,Option<String>>(2)?,"limite_wip":r.get::<_,Option<i64>>(3)?,"conclui":r.get::<_,bool>(4)?,"posicao":r.get::<_,i64>(5)?,"total":r.get::<_,i64>(6)?}),
        &["cor", "limite_wip"],
    ))
}
fn columns_of(db: &Connection, board: Option<i64>) -> R<Vec<Value>> {
    let mut st = db
        .prepare_cached("SELECT c.id,c.titulo,c.cor,c.limite_wip,c.conclui,c.posicao,(SELECT COUNT(*) FROM items i WHERE i.coluna_id=c.id) FROM colunas c WHERE c.projeto_id IS ?1 ORDER BY c.posicao,c.id")
        .map_err(err)?;
    let v = st
        .query_map([board], column_json)
        .map_err(err)?
        .collect::<Result<Vec<_>, _>>()
        .map_err(err)?;
    Ok(v)
}
fn reorder_columns(db: &Connection, board: Option<i64>, moved: i64, at: Option<i64>) -> R<()> {
    let mut ids: Vec<i64> = db
        .prepare("SELECT id FROM colunas WHERE projeto_id IS ?1 AND id<>?2 ORDER BY posicao,id")
        .map_err(err)?
        .query_map(params![board, moved], |r| r.get(0))
        .map_err(err)?
        .collect::<Result<Vec<_>, _>>()
        .map_err(err)?;
    let at = at
        .map(|i| (i.max(0) as usize).min(ids.len()))
        .unwrap_or(ids.len());
    ids.insert(at, moved);
    for (i, c) in ids.iter().enumerate() {
        db.execute(
            "UPDATE colunas SET posicao=?1 WHERE id=?2",
            params![i as i64, c],
        )
        .map_err(err)?;
    }
    Ok(())
}
fn card_row(r: &rusqlite::Row<'_>) -> rusqlite::Result<Value> {
    let total: i64 = r.get(9)?;
    let done: i64 = r.get(10)?;
    let mut v = compact(
        json!({"id":r.get::<_,i64>(0)?,"titulo":r.get::<_,String>(1)?,"concluida":r.get::<_,bool>(2)?,"prioridade":r.get::<_,Option<String>>(3)?,"prazo":show_date(r.get(4)?),"tags":json_tags(r.get::<_,String>(5)?),"lembrete_utc":r.get::<_,Option<String>>(6)?,"pai_id":r.get::<_,Option<i64>>(7)?,"posicao":r.get::<_,i64>(8)?}),
        &["prioridade", "prazo", "tags", "lembrete_utc", "pai_id"],
    );
    if total > 0 {
        v["subtarefas"] = json!({"total":total,"concluidas":done});
    }
    Ok(v)
}
fn board(db: &Connection, a: &Value) -> R<Value> {
    let p = board_arg(a)?;
    let projeto = match p {
        Some(p) => project(db, p, true)?,
        None => Value::Null,
    };
    let with_done = flag(a, "incluir_concluidas")?.unwrap_or(true);
    let per = match a.get("limite_por_coluna") {
        None | Some(Value::Null) => 100,
        Some(v) => v
            .as_i64()
            .filter(|n| *n >= 1 && *n <= 500)
            .ok_or("limite_por_coluna inválido")?,
    };
    let mut cols = columns_of(db, p)?;
    let mut st = db
        .prepare_cached("SELECT id,titulo,concluida,prioridade,prazo,tags,lembrete_utc,pai_id,posicao,(SELECT COUNT(*) FROM items s WHERE s.pai_id=items.id AND s.tipo='atividade'),(SELECT COUNT(*) FROM items s WHERE s.pai_id=items.id AND s.tipo='atividade' AND s.concluida=1) FROM items WHERE coluna_id=?1 AND (?2 OR concluida=0) ORDER BY posicao,id LIMIT ?3")
        .map_err(err)?;
    for c in cols.iter_mut() {
        let cid = c["id"].as_i64().unwrap_or(0);
        let cards = st
            .query_map(params![cid, with_done, per], card_row)
            .map_err(err)?
            .collect::<Result<Vec<_>, _>>()
            .map_err(err)?;
        let total = c["total"].as_i64().unwrap_or(0);
        let rest = total - cards.len() as i64;
        c["cartoes"] = Value::Array(cards);
        if rest > 0 {
            c["ocultos"] = json!(rest);
        }
    }
    Ok(json!({"projeto":projeto,"colunas":cols}))
}

// ---------- projetos ----------
const PROJECT_SQL: &str = "SELECT p.id,p.nome,p.descricao,p.cor,p.emoji,p.status,p.prazo,p.criado_em,p.atualizado_em,(SELECT COUNT(*) FROM items i JOIN colunas c ON c.id=i.coluna_id WHERE c.projeto_id=p.id),(SELECT COUNT(*) FROM items i JOIN colunas c ON c.id=i.coluna_id WHERE c.projeto_id=p.id AND i.concluida=1),(SELECT COUNT(*) FROM items i JOIN colunas c ON c.id=i.coluna_id WHERE c.projeto_id=p.id AND i.concluida=0 AND i.prazo IS NOT NULL AND i.prazo<date('now','localtime')),p.posicao FROM projetos p";
fn project_row(r: &rusqlite::Row<'_>, details: bool) -> rusqlite::Result<Value> {
    let total: i64 = r.get(9)?;
    let done: i64 = r.get(10)?;
    let mut v = json!({"id":r.get::<_,i64>(0)?,"nome":r.get::<_,String>(1)?,"cor":r.get::<_,Option<String>>(3)?,"emoji":r.get::<_,Option<String>>(4)?,"status":r.get::<_,String>(5)?,"prazo":show_date(r.get(6)?),"total":total,"concluidos":done,"atrasados":r.get::<_,i64>(11)?,"progresso":if total>0 {(done*100)/total} else {0},"posicao":r.get::<_,i64>(12)?});
    if details {
        v["descricao"] = json!(r.get::<_, Option<String>>(2)?);
        v["criado_em_utc"] = json!(r.get::<_, String>(7)?);
        v["atualizado_em_utc"] = json!(r.get::<_, String>(8)?);
    }
    Ok(compact(v, &["cor", "emoji", "prazo", "descricao"]))
}
fn project(db: &Connection, p: i64, details: bool) -> R<Value> {
    db.query_row(&format!("{PROJECT_SQL} WHERE p.id=?1"), [p], |r| {
        project_row(r, details)
    })
    .optional()
    .map_err(err)?
    .ok_or("projeto não encontrado".into())
}
fn done_name(s: &str) -> bool {
    let s = s.trim().to_lowercase();
    [
        "concluído",
        "concluido",
        "concluídas",
        "concluidas",
        "feito",
        "feitos",
        "done",
        "pronto",
        "finalizado",
        "entregue",
    ]
    .contains(&s.as_str())
}
fn manage_project(db: &Connection, a: &Value) -> R<Value> {
    let acao = a.get("acao").and_then(Value::as_str).unwrap_or("");
    match acao {
        "criar" => {
            let nome = title(a.get("nome").unwrap_or(&Value::Null))?;
            let desc = opt_text(a.get("descricao"), "descrição")?;
            let st = status(a.get("status"))?.unwrap_or_else(|| "ativo".into());
            let pos: i64 = db
                .query_row("SELECT COALESCE(MAX(posicao)+1,0) FROM projetos", [], |r| {
                    r.get(0)
                })
                .map_err(err)?;
            db.execute(
                "INSERT INTO projetos(nome,descricao,cor,emoji,status,prazo,posicao) VALUES(?1,?2,?3,?4,?5,?6,?7)",
                params![nome, desc, color(a.get("cor"))?, emoji(a.get("emoji"))?, st, date(a.get("prazo"))?, pos],
            )
            .map_err(err)?;
            let p = db.last_insert_rowid();
            match a.get("colunas") {
                None | Some(Value::Null) => seed_columns(db, Some(p), &COLUNAS_PROJETO)?,
                Some(Value::Array(list)) if !list.is_empty() && list.len() <= 12 => {
                    for (i, v) in list.iter().enumerate() {
                        let t = title(v)?;
                        db.execute(
                            "INSERT INTO colunas(projeto_id,titulo,conclui,posicao) VALUES(?1,?2,?3,?4)",
                            params![p, t, done_name(t), i as i64],
                        )
                        .map_err(err)?;
                    }
                }
                _ => return Err("colunas deve ser uma lista de 1 a 12 títulos".into()),
            }
            Ok(json!({"projeto":project(db,p,true)?,"colunas":columns_of(db,Some(p))?}))
        }
        "atualizar" => {
            let p = id(a)?;
            project_exists(db, p)?;
            if let Some(v) = a.get("nome") {
                db.execute(
                    "UPDATE projetos SET nome=?1 WHERE id=?2",
                    params![title(v)?, p],
                )
                .map_err(err)?;
            }
            if a.get("descricao").is_some() {
                db.execute(
                    "UPDATE projetos SET descricao=?1 WHERE id=?2",
                    params![opt_text(a.get("descricao"), "descrição")?, p],
                )
                .map_err(err)?;
            }
            if a.get("cor").is_some() {
                db.execute(
                    "UPDATE projetos SET cor=?1 WHERE id=?2",
                    params![color(a.get("cor"))?, p],
                )
                .map_err(err)?;
            }
            if a.get("emoji").is_some() {
                db.execute(
                    "UPDATE projetos SET emoji=?1 WHERE id=?2",
                    params![emoji(a.get("emoji"))?, p],
                )
                .map_err(err)?;
            }
            if a.get("prazo").is_some() {
                db.execute(
                    "UPDATE projetos SET prazo=?1 WHERE id=?2",
                    params![date(a.get("prazo"))?, p],
                )
                .map_err(err)?;
            }
            if let Some(s) = status(a.get("status"))? {
                db.execute(
                    "UPDATE projetos SET status=?1 WHERE id=?2",
                    params![s, p],
                )
                .map_err(err)?;
            }
            if let Some(at) = index(a.get("posicao"))? {
                let mut ids: Vec<i64> = db
                    .prepare("SELECT id FROM projetos WHERE id<>?1 ORDER BY posicao,id")
                    .map_err(err)?
                    .query_map([p], |r| r.get(0))
                    .map_err(err)?
                    .collect::<Result<Vec<_>, _>>()
                    .map_err(err)?;
                ids.insert((at as usize).min(ids.len()), p);
                for (i, x) in ids.iter().enumerate() {
                    db.execute(
                        "UPDATE projetos SET posicao=?1 WHERE id=?2",
                        params![i as i64, x],
                    )
                    .map_err(err)?;
                }
            }
            db.execute(
                "UPDATE projetos SET atualizado_em=CURRENT_TIMESTAMP WHERE id=?1",
                [p],
            )
            .map_err(err)?;
            Ok(json!({"projeto":project(db,p,true)?}))
        }
        "excluir" => {
            let p = id(a)?;
            if a.get("confirmar") != Some(&Value::Bool(true)) {
                return Err("exclusão exige confirmar=true".into());
            }
            let proj = project(db, p, false)?;
            let mut removed = 0;
            if flag(a, "excluir_tarefas")? == Some(true) {
                removed = db
                    .execute(
                        "DELETE FROM items WHERE coluna_id IN (SELECT id FROM colunas WHERE projeto_id=?1)",
                        [p],
                    )
                    .map_err(err)?;
            }
            db.execute("DELETE FROM projetos WHERE id=?1", [p])
                .map_err(err)?;
            Ok(json!({"excluido":proj,"tarefas_excluidas":removed}))
        }
        _ => Err("acao inválida: use criar, atualizar ou excluir".into()),
    }
}

fn manage_column(db: &Connection, a: &Value) -> R<Value> {
    let acao = a.get("acao").and_then(Value::as_str).unwrap_or("");
    let board = match acao {
        "criar" => {
            let p = board_arg(a)?;
            if let Some(p) = p {
                project_exists(db, p)?;
            }
            let t = title(a.get("titulo").unwrap_or(&Value::Null))?;
            let count: i64 = db
                .query_row(
                    "SELECT COUNT(*) FROM colunas WHERE projeto_id IS ?1",
                    [p],
                    |r| r.get(0),
                )
                .map_err(err)?;
            if count >= 20 {
                return Err("limite de 20 colunas por quadro".into());
            }
            db.execute(
                "INSERT INTO colunas(projeto_id,titulo,cor,limite_wip,conclui,posicao) VALUES(?1,?2,?3,?4,?5,?6)",
                params![p, t, color(a.get("cor"))?, wip(a.get("limite_wip"))?, flag(a, "conclui")?.unwrap_or(false), count],
            )
            .map_err(err)?;
            let c = db.last_insert_rowid();
            if let Some(at) = index(a.get("posicao"))? {
                reorder_columns(db, p, c, Some(at))?;
            }
            p
        }
        "atualizar" => {
            let c = id(a)?;
            let p = column_board(db, c)?;
            if let Some(v) = a.get("titulo") {
                db.execute(
                    "UPDATE colunas SET titulo=?1 WHERE id=?2",
                    params![title(v)?, c],
                )
                .map_err(err)?;
            }
            if a.get("cor").is_some() {
                db.execute(
                    "UPDATE colunas SET cor=?1 WHERE id=?2",
                    params![color(a.get("cor"))?, c],
                )
                .map_err(err)?;
            }
            if a.get("limite_wip").is_some() {
                db.execute(
                    "UPDATE colunas SET limite_wip=?1 WHERE id=?2",
                    params![wip(a.get("limite_wip"))?, c],
                )
                .map_err(err)?;
            }
            if let Some(done) = flag(a, "conclui")? {
                db.execute(
                    "UPDATE colunas SET conclui=?1 WHERE id=?2",
                    params![done, c],
                )
                .map_err(err)?;
                db.execute(
                    "UPDATE items SET concluida=?1,atualizado_em=CURRENT_TIMESTAMP WHERE coluna_id=?2 AND concluida<>?1",
                    params![done, c],
                )
                .map_err(err)?;
            }
            if let Some(at) = index(a.get("posicao"))? {
                reorder_columns(db, p, c, Some(at))?;
            }
            p
        }
        "excluir" => {
            let c = id(a)?;
            let p = column_board(db, c)?;
            let count: i64 = db
                .query_row(
                    "SELECT COUNT(*) FROM colunas WHERE projeto_id IS ?1",
                    [p],
                    |r| r.get(0),
                )
                .map_err(err)?;
            if count <= 1 {
                return Err("o quadro precisa de pelo menos uma coluna".into());
            }
            if let Some(dest) = positive(a.get("mover_cartoes_para"), "mover_cartoes_para")? {
                if dest == c || column_board(db, dest)? != p {
                    return Err("mover_cartoes_para deve ser outra coluna do mesmo quadro".into());
                }
                for card in column_cards(db, c, 0)? {
                    place(db, card, Some(dest), None)?;
                }
            } else {
                db.execute(
                    "UPDATE items SET coluna_id=NULL,posicao=0 WHERE coluna_id=?1",
                    [c],
                )
                .map_err(err)?;
            }
            db.execute("DELETE FROM colunas WHERE id=?1", [c])
                .map_err(err)?;
            let ids: Vec<i64> = db
                .prepare("SELECT id FROM colunas WHERE projeto_id IS ?1 ORDER BY posicao,id")
                .map_err(err)?
                .query_map([p], |r| r.get(0))
                .map_err(err)?
                .collect::<Result<Vec<_>, _>>()
                .map_err(err)?;
            for (i, x) in ids.iter().enumerate() {
                db.execute(
                    "UPDATE colunas SET posicao=?1 WHERE id=?2",
                    params![i as i64, x],
                )
                .map_err(err)?;
            }
            p
        }
        "reordenar" => {
            let p = board_arg(a)?;
            let order: Vec<i64> = a
                .get("ordem")
                .and_then(Value::as_array)
                .ok_or("ordem obrigatória: lista com os ids de todas as colunas do quadro")?
                .iter()
                .map(|v| v.as_i64().ok_or("id de coluna inválido"))
                .collect::<Result<_, _>>()?;
            let mut current: Vec<i64> = db
                .prepare("SELECT id FROM colunas WHERE projeto_id IS ?1")
                .map_err(err)?
                .query_map([p], |r| r.get(0))
                .map_err(err)?
                .collect::<Result<Vec<_>, _>>()
                .map_err(err)?;
            let mut sorted = order.clone();
            sorted.sort();
            current.sort();
            if sorted != current {
                return Err("ordem deve conter exatamente todos os ids de colunas do quadro".into());
            }
            for (i, c) in order.iter().enumerate() {
                db.execute(
                    "UPDATE colunas SET posicao=?1 WHERE id=?2",
                    params![i as i64, c],
                )
                .map_err(err)?;
            }
            p
        }
        _ => return Err("acao inválida: use criar, atualizar, excluir ou reordenar".into()),
    };
    Ok(json!({"projeto_id":board,"colunas":columns_of(db,board)?}))
}

fn move_cards(db: &Connection, a: &Value) -> R<Value> {
    let list = a
        .get("movimentos")
        .and_then(Value::as_array)
        .filter(|l| !l.is_empty() && l.len() <= 100)
        .ok_or("movimentos deve ser uma lista de 1 a 100 itens")?;
    let mut out = Vec::new();
    for m in list {
        let n = id(m)?;
        let target = match m.get("coluna_id") {
            None => return Err("cada movimento exige coluna_id (use null para tirar do quadro)".into()),
            Some(Value::Null) => None,
            Some(v) => {
                let c = v.as_i64().filter(|x| *x > 0).ok_or("coluna_id inválido")?;
                column_board(db, c)?;
                Some(c)
            }
        };
        place(db, n, target, index(m.get("posicao"))?)?;
        out.push(n);
    }
    let moved = out
        .iter()
        .map(|n| get_summary(db, *n))
        .collect::<R<Vec<_>>>()?;
    Ok(json!({"movidos":moved}))
}

fn list_projects(db: &Connection, a: &Value) -> R<Value> {
    let st = status(a.get("status"))?;
    let q = opt_text(a.get("busca"), "busca")?;
    let details = flag(a, "detalhes")?.unwrap_or(false);
    let mut sql = format!("{PROJECT_SQL} WHERE 1=1");
    let mut values: Vec<SqlValue> = vec![];
    match st {
        Some(s) => {
            sql.push_str(" AND p.status=?");
            values.push(SqlValue::Text(s));
        }
        None if flag(a, "incluir_arquivados")? != Some(true) => {
            sql.push_str(" AND p.status<>'arquivado'")
        }
        None => {}
    }
    if let Some(q) = q {
        sql.push_str(" AND instr(lower(p.nome || ' ' || coalesce(p.descricao,'')),lower(?))>0");
        values.push(SqlValue::Text(q));
    }
    sql.push_str(" ORDER BY p.posicao,p.id");
    let mut stmt = db.prepare(&sql).map_err(err)?;
    let items = stmt
        .query_map(params_from_iter(values.iter()), |r| project_row(r, details))
        .map_err(err)?
        .collect::<Result<Vec<_>, _>>()
        .map_err(err)?;
    Ok(json!({"projetos":items}))
}

// ---------- despacho ----------
pub fn call(db: &mut Connection, name: &str, a: &Value) -> R<Value> {
    if !a.is_object() {
        return Err("argumentos devem ser um objeto".into());
    }
    let tx = db.transaction().map_err(err)?;
    let result = dispatch(&tx, name, a)?;
    tx.commit().map_err(err)?;
    Ok(result)
}
fn dispatch(db: &Connection, name: &str, a: &Value) -> R<Value> {
    match name {
        "criar_item" => {
            let t = a
                .get("tipo")
                .and_then(Value::as_str)
                .filter(|s| ["grupo", "pasta", "atividade"].contains(s))
                .ok_or("tipo inválido")?;
            let ti = title(a.get("titulo").unwrap_or(&Value::Null))?;
            let p = parent(a.get("pai_id"))?;
            validate_parent(db, t, p, None)?;
            let desc = opt_text(a.get("descricao"), "descrição")?;
            let d = date(a.get("prazo"))?;
            let reminder = reminder(a.get("lembrete_utc"))?;
            let tags = tags(a.get("tags"))?;
            let prio = priority(a.get("prioridade"))?;
            let target = board_target(db, a)?.flatten();
            if t != "atividade"
                && (d.is_some()
                    || reminder.is_some()
                    || tags != "[]"
                    || prio.is_some()
                    || target.is_some())
            {
                return Err(
                    "prazo, lembrete, tags, prioridade e quadro são exclusivos de atividades"
                        .into(),
                );
            }
            db.execute(
                "INSERT INTO items(tipo,titulo,descricao,prazo,pai_id,lembrete_utc,tags,prioridade) VALUES(?1,?2,?3,?4,?5,?6,?7,?8)",
                params![t, ti, desc, d, p, reminder, tags, prio],
            )
            .map_err(err)?;
            let n = db.last_insert_rowid();
            place_in_list(db, n, index(a.get("ordem"))?)?;
            if let Some(c) = target {
                place(db, n, Some(c), index(a.get("posicao"))?)?;
            }
            get(db, n)
        }
        "obter_item" => {
            let n = id(a)?;
            let item = get(db, n)?;
            let (children, next) = list(db, a, Some(n), limit(a)?, cursor(a)?, false, true)?;
            Ok(json!({"item":item,"filhos":children,"proximo_cursor":next}))
        }
        "listar_itens" => {
            let p = parent(a.get("pai_id"))?;
            let details = flag(a, "detalhes")?.unwrap_or(false);
            let lim = limit(a)?;
            let (items, next) = list(db, a, p, lim, cursor(a)?, details, false)?;
            Ok(json!({"itens":items,"limite":lim,"proximo_cursor":next}))
        }
        "atualizar_item" => {
            let n = id(a)?;
            let t = kind(db, n)?;
            let old = get(db, n)?;
            let ti = if let Some(v) = a.get("titulo") {
                title(v)?.to_string()
            } else {
                old["titulo"].as_str().unwrap().to_string()
            };
            let desc = if a.get("descricao").is_some() {
                opt_text(a.get("descricao"), "descrição")?
            } else {
                old["descricao"].as_str().map(str::to_string)
            };
            let d = if a.get("prazo").is_some() {
                date(a.get("prazo"))?
            } else {
                date(old.get("prazo"))?
            };
            let reminder = if a.get("lembrete_utc").is_some() {
                reminder(a.get("lembrete_utc"))?
            } else {
                old["lembrete_utc"].as_str().map(str::to_string)
            };
            let tags = if a.get("tags").is_some() {
                tags(a.get("tags"))?
            } else {
                old["tags"].to_string()
            };
            let prio = if a.get("prioridade").is_some() {
                priority(a.get("prioridade"))?
            } else {
                old.get("prioridade").and_then(Value::as_str).map(str::to_string)
            };
            let p = if a.get("pai_id").is_some() {
                parent(a.get("pai_id"))?
            } else {
                old["pai_id"].as_i64()
            };
            validate_parent(db, &t, p, Some(n))?;
            let done = if let Some(v) = a.get("concluida") {
                v.as_bool().ok_or("concluida inválida")?
            } else {
                old["concluida"].as_bool().unwrap()
            };
            let target = board_target(db, a)?;
            if t != "atividade"
                && (d.is_some()
                    || done
                    || reminder.is_some()
                    || tags != "[]"
                    || prio.is_some()
                    || matches!(target, Some(Some(_))))
            {
                return Err(
                    "prazo, conclusão, prioridade e quadro são exclusivos de atividades".into(),
                );
            }
            db.execute("UPDATE items SET titulo=?1,descricao=?2,prazo=?3,pai_id=?4,concluida=?5,lembrete_utc=?6,tags=?7,prioridade=?8,atualizado_em=CURRENT_TIMESTAMP WHERE id=?9",params![ti,desc,d,p,done,reminder,tags,prio,n]).map_err(err)?;
            let parent_changed = old["pai_id"].as_i64() != p;
            let ordem = index(a.get("ordem"))?;
            if ordem.is_some() || parent_changed {
                place_in_list(db, n, ordem)?;
            }
            let at = index(a.get("posicao"))?;
            if let Some(target) = target {
                if t == "atividade" {
                    place(db, n, target, at)?;
                }
            } else if at.is_some() && old["coluna_id"].is_i64() {
                place(db, n, old["coluna_id"].as_i64(), at)?;
            } else if a.get("concluida").is_some() {
                sync_done_column(db, n, done)?;
            }
            get(db, n)
        }
        "excluir_item" => {
            let n = id(a)?;
            if a.get("confirmar") != Some(&Value::Bool(true)) {
                return Err("exclusão exige confirmar=true".into());
            }
            let item = get(db, n)?;
            let count:i64=db.query_row("WITH RECURSIVE descendants(id) AS (SELECT ?1 UNION ALL SELECT items.id FROM items JOIN descendants ON items.pai_id=descendants.id) SELECT COUNT(*) FROM descendants",[n],|r|r.get(0)).map_err(err)?;
            db.execute("DELETE FROM items WHERE id=?1", [n])
                .map_err(err)?;
            Ok(json!({"excluido":item,"total_excluido_incluindo_descendentes":count}))
        }
        "reordenar_itens" => reorder_items(db, a),
        "obter_quadro" => board(db, a),
        "mover_cartoes" => move_cards(db, a),
        "gerenciar_coluna" => manage_column(db, a),
        "listar_projetos" => list_projects(db, a),
        "gerenciar_projeto" => manage_project(db, a),
        _ => Err("ferramenta desconhecida".into()),
    }
}

fn limit(a: &Value) -> R<i64> {
    a.get("limite")
        .map(|v| {
            v.as_i64()
                .filter(|n| *n >= 1 && *n <= 500)
                .ok_or("limite inválido".to_string())
        })
        .transpose()
        .map(|x| x.unwrap_or(20))
}
fn cursor(a: &Value) -> R<i64> {
    a.get("cursor")
        .map(|v| {
            v.as_i64()
                .filter(|n| *n >= 0)
                .ok_or("cursor inválido".to_string())
        })
        .transpose()
        .map(|x| x.unwrap_or(0))
}
/// `children_only`: obter_item lista apenas filhos diretos sem aplicar filtros adicionais.
fn list(
    db: &Connection,
    a: &Value,
    p: Option<i64>,
    limit: i64,
    cursor: i64,
    details: bool,
    children_only: bool,
) -> R<(Vec<Value>, Option<i64>)> {
    let cols = if details { COL } else { SUMMARY };
    let mut sql = format!("SELECT {cols} FROM items WHERE id > ?");
    let mut values = vec![SqlValue::Integer(cursor)];
    if let Some(p) = p {
        sql.push_str(" AND pai_id = ?");
        values.push(SqlValue::Integer(p));
    }
    if !children_only {
        if let Some(t) = opt_text(a.get("tipo"), "tipo")? {
            if !["grupo", "pasta", "atividade"].contains(&t.as_str()) {
                return Err("tipo inválido".into());
            }
            sql.push_str(" AND tipo = ?");
            values.push(SqlValue::Text(t));
        }
        match a.get("concluida") {
            None => {}
            Some(Value::Bool(b)) => {
                sql.push_str(" AND concluida = ?");
                values.push(SqlValue::Integer(*b as i64));
            }
            _ => return Err("concluida inválida".into()),
        }
        if let Some(q) = opt_text(a.get("busca"), "busca")? {
            sql.push_str(
                " AND instr(lower(titulo || ' ' || coalesce(descricao,'')),lower(?)) > 0",
            );
            values.push(SqlValue::Text(q));
        }
        if let Some(pr) = priority(a.get("prioridade"))? {
            sql.push_str(" AND prioridade = ?");
            values.push(SqlValue::Text(pr));
        }
        if let Some(c) = positive(a.get("coluna_id"), "coluna_id")? {
            sql.push_str(" AND coluna_id = ?");
            values.push(SqlValue::Integer(c));
        }
        if let Some(pj) = positive(a.get("projeto_id"), "projeto_id")? {
            sql.push_str(" AND coluna_id IN (SELECT id FROM colunas WHERE projeto_id = ?)");
            values.push(SqlValue::Integer(pj));
        }
    }
    sql.push_str(" ORDER BY id LIMIT ?");
    values.push(SqlValue::Integer(limit + 1));
    let mut st = db.prepare_cached(&sql).map_err(err)?;
    let mut items = st
        .query_map(params_from_iter(values.iter()), |r| {
            if details {
                row(r)
            } else {
                summary_row(r)
            }
        })
        .map_err(err)?
        .collect::<Result<Vec<_>, _>>()
        .map_err(err)?;
    let next = if items.len() > limit as usize {
        items.pop();
        items.last().and_then(|v| v["id"].as_i64())
    } else {
        None
    };
    Ok((items, next))
}

