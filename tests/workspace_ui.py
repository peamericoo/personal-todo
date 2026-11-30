"""Quadros empilhados, lista hierárquica com reordenação, calendário e Markdown.
Uso: GDK_BACKEND=x11 /usr/bin/python3 tests/workspace_ui.py [pasta_capturas]
"""
import importlib.util, os, subprocess, sys, tempfile, time, urllib.request
sys.path.insert(0, 'desktop')
shots = sys.argv[1] if len(sys.argv) > 1 else None
PORT = '19889'
os.environ.update(TODO_SOUND='0', TODO_MCP_TOKEN='test-' + 'w' * 48, TODO_MCP_URL=f'http://127.0.0.1:{PORT}/mcp', XDG_CONFIG_HOME=tempfile.mkdtemp())
try:
    urllib.request.urlopen(f'http://127.0.0.1:{PORT}/health', timeout=1); sys.exit('porta ocupada')
except OSError:
    pass
tmp = tempfile.TemporaryDirectory()
server = subprocess.Popen(['target/release/personal-todo'], env=dict(os.environ, PORT=PORT, MCP_TOKEN=os.environ['TODO_MCP_TOKEN'], DATABASE_PATH=tmp.name + '/db'), stdout=subprocess.DEVNULL)
for _ in range(100):
    try: urllib.request.urlopen(f'http://127.0.0.1:{PORT}/health', timeout=1); break
    except Exception: time.sleep(.05)
spec = importlib.util.spec_from_file_location('app', 'desktop/app.py'); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
from gi.repository import Gdk
Gtk, GLib = m.Gtk, m.GLib
ai = m.Client(os.environ['TODO_MCP_URL'], os.environ['TODO_MCP_TOKEN'])
DESC = """# Plano de lançamento
Objetivo: publicar o **site novo** até sexta.

## Critérios de aceite
- [x] Layout aprovado
- [ ] Testes de *acessibilidade*
- [ ] Deploy com `railway up`

### Notas
> Validar com o time de marketing antes.

| Etapa | Dono | Status |
|---|---|---|
| Layout | Ana | ok |
| Deploy | Pedro | pendente |

```
npm run build && npm test
```
---
1. Revisar
2. Publicar
"""
pasta = ai.call('criar_item', {'tipo': 'pasta', 'titulo': 'Trabalho'})['id']
parent = ai.call('criar_item', {'tipo': 'atividade', 'titulo': 'Lançar site novo', 'pai_id': pasta, 'prioridade': 'alta', 'prazo': '05/12/2026', 'descricao': DESC, 'tags': ['site']})['id']
subs = [ai.call('criar_item', {'tipo': 'atividade', 'titulo': t, 'pai_id': parent})['id'] for t in ['Aprovar layout', 'Testar acessibilidade', 'Configurar deploy']]
ai.call('atualizar_item', {'id': subs[0], 'concluida': True})
a = ai.call('criar_item', {'tipo': 'atividade', 'titulo': 'Responder fornecedor', 'pai_id': pasta, 'prazo': '01/11/2026', 'prioridade': 'urgente'})['id']
b = ai.call('criar_item', {'tipo': 'atividade', 'titulo': 'Organizar notas da reunião', 'pai_id': pasta})['id']
c = ai.call('criar_item', {'tipo': 'atividade', 'titulo': 'Revisar orçamento', 'pai_id': pasta, 'tags': ['financeiro']})['id']
personal_todo = ai.call('obter_quadro', {})['colunas'][1]['id']
k1 = ai.call('criar_item', {'tipo': 'atividade', 'titulo': 'Cartão pessoal', 'coluna_id': personal_todo, 'prioridade': 'media'})['id']
p1 = ai.call('gerenciar_projeto', {'acao': 'criar', 'nome': 'Site institucional', 'emoji': '🚀', 'cor': '#427e73', 'prazo': '20/12/2026'})
p2 = ai.call('gerenciar_projeto', {'acao': 'criar', 'nome': 'App mobile', 'emoji': '📱', 'cor': '#6b5e91', 'status': 'planejado'})
for t, col in [('Wireframes', 4), ('Header', 2), ('Rodapé', 1)]:
    ai.call('criar_item', {'tipo': 'atividade', 'titulo': t, 'coluna_id': p1['colunas'][col]['id']})
ai.call('criar_item', {'tipo': 'atividade', 'titulo': 'Definir stack', 'coluna_id': p2['colunas'][0]['id'], 'prioridade': 'alta'})
app = m.App(); app.set_keep_above(True); app.move(0, 0); app.resize(1500, 900); app.present()
steps = []; failures = []

def flush(ms=400):
    end = time.time() + ms / 1000
    while time.time() < end:
        Gtk.main_iteration_do(False); time.sleep(0.005)

def snap(name, window=None):
    if not shots: return
    flush(); w = (window or app).get_window()
    pix = Gdk.pixbuf_get_from_window(w, 0, 0, w.get_width(), w.get_height())
    if pix: pix.savev(os.path.join(shots, name + '.png'), 'png', [], [])

def step(delay):
    def deco(fn): steps.append((delay, fn)); return fn
    return deco

class Sel:
    def __init__(s, t, d): s.t, s.d = t, d
    def get_target(s):
        class A:
            def __init__(a, n): a.n = n
            def name(a): return a.n
        return A(s.t)
    def get_data(s): return str(s.d).encode()

@step(1500)
def boards():
    app.select_view('boards')

@step(1800)
def boards_rendered():
    st = app.boards
    assert st.order == ['pessoal', f"p{p1['projeto']['id']}", f"p{p2['projeto']['id']}"], st.order
    for sec in st.sections.values():
        assert sec.board.data is not None
    snap('w1-quadros')
    # Arrastar do Kanban pessoal para o quadro do projeto 1 (coluna "A fazer").
    target_board = st.sections[f"p{p1['projeto']['id']}"].board
    col = target_board.columns()[1]
    frame = next(f for f in target_board.lane.get_children() if getattr(f, 'col_id', None) == col['id'])
    target_board.on_received(frame, None, 20, 10, Sel('PT_KANBAN_CARD', k1), 1, 0, col)

@step(1500)
def cross_board():
    item = ai.call('obter_item', {'id': k1})['item']
    assert item['projeto_id'] == p1['projeto']['id'], item
    sec = app.boards.sections['pessoal']
    assert all(c['id'] != k1 for col in sec.board.columns() for c in col['cartoes'])
    app.boards.toggle(app.boards.sections[f"p{p2['projeto']['id']}"])
    assert f"p{p2['projeto']['id']}" in app.prefs['collapsed_boards']

@step(700)
def collapsed():
    snap('w2-quadros-recolhido')
    app.select_view('tasks'); app.expanded.add(parent)
    app.render_tasks()

@step(1200)
def list_view():
    rows = app.tasklist.rows
    assert parent in rows and subs[1] in rows
    for rid, ev in rows.items():
        texts = next(w for w in ev.get_child().get_children() if isinstance(w, Gtk.Box) and w.get_orientation() == Gtk.Orientation.VERTICAL)
        assert texts.get_allocated_width() > 80, ('título sem espaço', rid, texts.get_allocated_width())
    snap('w3-lista')
    # Reordenar: 'Revisar orçamento' para o topo da pasta.
    order = [s['id'] for s in app.tasklist.siblings(pasta)]
    app.tasklist.move(c, pasta, 0)

@step(1200)
def reordered():
    first = sorted(ai.call('listar_itens', {'pai_id': pasta})['itens'], key=lambda i: i['ordem'])[0]
    assert first['id'] == c, first
    # Alt+→: 'Organizar notas' vira subtarefa da tarefa acima.
    app.tasklist.indent(app.items[b])

@step(1200)
def indented():
    item = ai.call('obter_item', {'id': b})['item']
    assert item['pai_id'] != pasta, item
    app.tasklist.outdent(app.items[b])

@step(1200)
def outdented():
    assert ai.call('obter_item', {'id': b})['item']['pai_id'] == pasta
    # Arrastar: soltar 'Responder fornecedor' no meio de 'Lançar site novo' -> subtarefa.
    flush(); row = app.tasklist.rows[parent]
    assert row.get_allocated_height() > 20, row.get_allocated_height()
    app.tasklist.drag_id = a
    app.tasklist.received(row, None, 10, row.get_allocated_height() // 2, Sel('PT_TASK_ROW', a), 3, 0, app.items[parent])
    app.tasklist.drag_id = None

@step(1200)
def dropped_into():
    assert ai.call('obter_item', {'id': a})['item']['pai_id'] == parent
    app.set_sort('prioridade'); assert app.sort_combo.get_active_id() == 'prioridade'
    app.set_sort('manual')
    app.show_detail(app.items[parent])

@step(1500)
def detail_markdown():
    assert app.preview_button.get_active()
    buf = app.preview.get_buffer(); text = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)
    assert 'Plano de lançamento' in text and '#' not in text.split('\n')[0], text[:80]
    assert '☑' in text and 'Etapa' in text
    snap('w4-detalhe-markdown')
    app.calendar_popup(app.detail_reminder.picker_button, app.detail_reminder, True)

@step(900)
def picker():
    snap('w5-calendario')
    app.quick_preview(app.items[parent])

@step(1500)
def preview_modal():
    dialogs = [w for w in Gtk.Window.list_toplevels() if isinstance(w, Gtk.Dialog) and w.get_visible()]
    assert dialogs
    snap('w6-previa', dialogs[0])
    dialogs[0].response(Gtk.ResponseType.CLOSE)
    print('OK: quadros empilhados, arraste entre projetos, recolher persistente, lista hierárquica, reordenar, indentar/desindentar, soltar como subtarefa, ordenação, Markdown e calendário.', flush=True)
    GLib.timeout_add(300, Gtk.main_quit)

def run(i=0):
    if i >= len(steps): return
    delay, fn = steps[i]
    def go():
        try: fn()
        except Exception:
            import traceback; traceback.print_exc(); failures.append(fn.__name__); Gtk.main_quit(); return False
        run(i + 1); return False
    GLib.timeout_add(delay, go)

run()
GLib.timeout_add(90000, lambda: (failures.append('timeout'), Gtk.main_quit()))
try: Gtk.main()
finally:
    if app.live: app.live.stop()
    server.terminate(); server.wait(); tmp.cleanup()
sys.exit(1 if failures else 0)
