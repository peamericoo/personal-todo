"""Abre cada modal do app, salva uma captura e fecha. Uso (X11/XWayland para capturas):
GDK_BACKEND=x11 /usr/bin/python3 tests/modals_ui.py pasta_capturas
"""
import importlib.util, os, subprocess, sys, tempfile, time, urllib.request
sys.path.insert(0, 'desktop')
out = sys.argv[1]
os.environ.update(TODO_SOUND='0', TODO_MCP_TOKEN='test-' + 'm' * 48, TODO_MCP_URL='http://127.0.0.1:19888/mcp', XDG_CONFIG_HOME=tempfile.mkdtemp())
tmp = tempfile.TemporaryDirectory()
server = subprocess.Popen(['target/release/personal-todo'], env=dict(os.environ, PORT='19888', MCP_TOKEN=os.environ['TODO_MCP_TOKEN'], DATABASE_PATH=tmp.name + '/db'), stdout=subprocess.DEVNULL)
for _ in range(100):
    try: urllib.request.urlopen('http://127.0.0.1:19888/health', timeout=1); break
    except Exception: time.sleep(.05)
spec = importlib.util.spec_from_file_location('app', 'desktop/app.py'); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
import ui
from gi.repository import Gdk
Gtk, GLib = m.Gtk, m.GLib
ai = m.Client(os.environ['TODO_MCP_URL'], os.environ['TODO_MCP_TOKEN'])
pasta = ai.call('criar_item', {'tipo': 'pasta', 'titulo': 'Trabalho'})
b = ai.call('obter_quadro', {})
c1 = b['colunas'][1]
t = ai.call('criar_item', {'tipo': 'atividade', 'titulo': 'Preparar apresentação trimestral', 'coluna_id': c1['id'], 'prioridade': 'alta', 'tags': ['reunião', 'Q4'], 'prazo': '15/12/2026', 'descricao': '# Objetivo\nApresentar resultados do **Q4**.\n\n- Receita\n- Churn\n- Próximos passos\n\n```\nnpm run report\n```', 'pai_id': pasta['id']})
proj = ai.call('gerenciar_projeto', {'acao': 'criar', 'nome': 'Lançamento do site', 'emoji': '🚀', 'prazo': '20/12/2026', 'descricao': '# Site novo\nMigrar para o novo layout.'})['projeto']
ai.call('criar_item', {'tipo': 'atividade', 'titulo': 'Wireframes', 'projeto_id': proj['id']})
app = m.App(); app.resize(1400, 860)
names = iter([])
shots = []

def flush():
    while Gtk.events_pending(): Gtk.main_iteration()

def hook(d):
    name = next(names)
    def go():
        flush(); w = d.get_window()
        pix = Gdk.pixbuf_get_from_window(w, 0, 0, w.get_width(), w.get_height())
        pix.savev(os.path.join(out, name + '.png'), 'png', [], []); shots.append(name)
        d.response(Gtk.ResponseType.CANCEL); return False
    GLib.timeout_add(600, go)
ui.ON_SHOW = hook

def run():
    global names
    k = app.kanban; app.select_view('kanban')
    flush(); time.sleep(.5); flush()
    col = k.column(c1['id']) or {'id': c1['id'], 'titulo': c1['titulo'], 'total': 1}
    card = {'id': t['id'], 'titulo': t['titulo'], 'prazo': t['prazo']}
    seq = [
        ('01-nova-coluna', lambda: k.add_column()),
        ('02-wip', lambda: k.wip_dialog(col)),
        ('03-excluir-coluna', lambda: k.delete_column(col)),
        ('04-excluir-cartao', lambda: k.delete_card(card)),
        ('05-subtarefa', lambda: k.add_subtask(card)),
        ('06-novo-projeto', lambda: app.projects.edit_project(None)),
        ('07-editar-projeto', lambda: app.projects.edit_project(dict(proj, total=1))),
        ('08-excluir-projeto', lambda: app.projects.delete_project(dict(proj, total=1))),
        ('09-nova-tarefa', lambda: app.editor(None, 'atividade', app.items.get(pasta['id']))),
        ('10-editar-tarefa', lambda: app.editor(dict(t))),
        ('11-personalizar-lista', lambda: app.icon_dialog(pasta['id'])),
        ('12-conexao', lambda: app.connect_dialog()),
        ('13-excluir-lista', lambda: app.delete_container(app.items[pasta['id']])),
    ]
    names = iter([n for n, _ in seq] + ['14-previa'])
    for _n, fn in seq:
        fn(); flush()
    app.quick_preview(app.items[t['id']])
    GLib.timeout_add(2500, lambda: Gtk.main_quit())
    return False

GLib.timeout_add(1500, run)
GLib.timeout_add(60000, Gtk.main_quit)
try: Gtk.main()
finally:
    if app.live: app.live.stop()
    server.terminate(); server.wait(); tmp.cleanup()
print('capturas:', len(shots), shots)
sys.exit(0 if len(shots) == 14 else 1)
