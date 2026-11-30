"""Teste de interface do Kanban e Projetos (Linux com sessão gráfica).

Uso: /usr/bin/python3 tests/kanban_ui.py [pasta_para_capturas]
Sobe um servidor temporário, abre o App, executa arrastes simulados, edições pelo painel
e alterações feitas "pela IA" (MCP direto) verificando que chegam em tempo real.
"""
import importlib.util, os, subprocess, sys, tempfile, time, urllib.request
sys.path.insert(0, 'desktop')
shots = sys.argv[1] if len(sys.argv) > 1 else None
os.environ['TODO_SOUND'] = '0'
os.environ['TODO_MCP_TOKEN'] = 'test-' + 'u' * 48
os.environ['TODO_MCP_URL'] = 'http://127.0.0.1:19887/mcp'
os.environ['XDG_CONFIG_HOME'] = tempfile.mkdtemp()
try:
    urllib.request.urlopen('http://127.0.0.1:19887/health', timeout=1)
    sys.exit('Porta 19887 já está em uso por outro servidor; encerre-o antes do teste.')
except OSError:
    pass
tmp = tempfile.TemporaryDirectory()
server = subprocess.Popen(['target/release/personal-todo'], env=dict(os.environ, PORT='19887', MCP_TOKEN=os.environ['TODO_MCP_TOKEN'], DATABASE_PATH=tmp.name + '/db'), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
for _ in range(100):
    try:
        urllib.request.urlopen('http://127.0.0.1:19887/health', timeout=1); break
    except Exception:
        time.sleep(.05)

spec = importlib.util.spec_from_file_location('app', 'desktop/app.py'); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
Gtk, GLib = m.Gtk, m.GLib
from gi.repository import Gdk
ai = m.Client(os.environ['TODO_MCP_URL'], os.environ['TODO_MCP_TOKEN'])

# Dados de exemplo, como a IA criaria.
board0 = ai.call('obter_quadro', {})
col = {c['titulo']: c['id'] for c in board0['colunas']}
pasta = ai.call('criar_item', {'tipo': 'pasta', 'titulo': 'Trabalho'})['id']
cards = {}
for title, column, extra in [
    ('Revisar contrato do fornecedor', 'A fazer', {'prioridade': 'urgente', 'prazo': '01/01/2020', 'tags': ['jurídico']}),
    ('Preparar apresentação trimestral', 'A fazer', {'prioridade': 'alta', 'tags': ['reunião', 'Q4']}),
    ('Atualizar documentação da API', 'Fazendo', {'prioridade': 'media'}),
    ('Responder e-mails pendentes', 'Backlog', {}),
    ('Agendar consulta', 'Aguardando', {'prioridade': 'baixa'}),
    ('Configurar backup', 'Concluído', {}),
]:
    cards[title] = ai.call('criar_item', dict({'tipo': 'atividade', 'titulo': title, 'coluna_id': col[column], 'pai_id': pasta}, **extra))['id']
ai.call('criar_item', {'tipo': 'atividade', 'titulo': 'Rascunho', 'pai_id': cards['Preparar apresentação trimestral']})
done_sub = ai.call('criar_item', {'tipo': 'atividade', 'titulo': 'Dados', 'pai_id': cards['Preparar apresentação trimestral']})['id']
ai.call('atualizar_item', {'id': done_sub, 'concluida': True})
loose = ai.call('criar_item', {'tipo': 'atividade', 'titulo': 'Tarefa fora do quadro', 'pai_id': pasta})['id']
proj = ai.call('gerenciar_projeto', {'acao': 'criar', 'nome': 'Lançamento do site', 'emoji': '🚀', 'cor': '#427e73', 'prazo': '20/12/2026', 'descricao': '# Site novo\nMigrar para o novo layout.'})
pid = proj['projeto']['id']; pcol = {c['titulo']: c['id'] for c in proj['colunas']}
for t, c in [('Wireframes', 'Concluído'), ('Implementar header', 'Em andamento'), ('Testes de acessibilidade', 'A fazer'), ('Deploy', 'Backlog')]:
    ai.call('criar_item', {'tipo': 'atividade', 'titulo': t, 'coluna_id': pcol[c]})
ai.call('gerenciar_projeto', {'acao': 'criar', 'nome': 'Estudos de Rust', 'emoji': '🦀', 'cor': '#886b42', 'status': 'pausado'})

app = m.App()
app.resize(1500, 860)
steps = []
failures = []


def snap(name):
    if not shots:
        return
    while Gtk.events_pending():
        Gtk.main_iteration()
    win = app.get_window()
    pix = Gdk.pixbuf_get_from_window(win, 0, 0, win.get_width(), win.get_height())
    if pix:
        pix.savev(os.path.join(shots, name + '.png'), 'png', [], [])


def step(delay):
    def deco(fn):
        steps.append((delay, fn)); return fn
    return deco


class FakeTarget:
    def __init__(self, name): self._n = name
    def name(self): return self._n


class FakeSelection:
    def __init__(self, target, data): self.t, self.d = target, data
    def get_target(self): return FakeTarget(self.t)
    def get_data(self): return str(self.d).encode()


def frame_of(board, cid):
    return next(f for f in board.lane.get_children() if getattr(f, 'col_id', None) == cid)


def server_column(cid, projeto=None):
    b = ai.call('obter_quadro', {} if projeto is None else {'projeto_id': projeto})
    return [c['id'] for c in next(x for x in b['colunas'] if x['id'] == cid)['cartoes']]


@step(1500)
def open_kanban():
    assert app.live_ok, 'tempo real não conectou'
    app.select_view('kanban')


@step(1200)
def kanban_rendered():
    k = app.kanban
    assert app.pages.get_visible_child_name() == 'kanban'
    frames = [f for f in k.lane.get_children() if getattr(f, 'col_id', None)]
    assert [f.col_id for f in frames] == [c['id'] for c in board0['colunas']]
    assert len(frame_of(k, col['A fazer']).card_widgets) == 2, (len(frame_of(k, col['A fazer']).card_widgets), repr(app.search.get_text()), k.show_done, [c['titulo'] for c in k.column(col['A fazer'])['cartoes']])
    snap('1-kanban')
    # Arraste simulado: "Responder e-mails" (Backlog) para o topo de "A fazer".
    f = frame_of(k, col['A fazer'])
    first = f.card_widgets[0]; a = first.get_allocation()
    x, y = f.cards_box.translate_coordinates(f, a.x + 10, a.y + 4)
    k.drag_card_id = cards['Responder e-mails pendentes']
    assert k.card_index(f, x, y) == 0
    k.show_placeholder(f, 0)
    assert k.placeholder.get_parent() is f.cards_box
    snap('2-placeholder')
    k.on_received(f, None, x, y, FakeSelection(m.kanban.CARD_TARGET if hasattr(m, 'kanban') else 'PT_KANBAN_CARD', cards['Responder e-mails pendentes']), 1, 0, k.column(col['A fazer']))
    k.drag_card_id = None


@step(1200)
def drop_persisted():
    ids = server_column(col['A fazer'])
    assert ids[0] == cards['Responder e-mails pendentes'], ids
    # Arrasta para Concluído → concluída no servidor.
    app.kanban.move_card(cards['Atualizar documentação da API'], col['Concluído'], 0)


@step(1000)
def done_column():
    assert ai.call('obter_item', {'id': cards['Atualizar documentação da API']})['item']['concluida'] is True
    # Reordenar colunas arrastando o cabeçalho de "Aguardando" para antes de "Fazendo".
    k = app.kanban; f = frame_of(k, col['Fazendo'])
    k.on_received(f, None, 5, 30, FakeSelection('PT_KANBAN_COLUMN', col['Aguardando']), 2, 0, k.column(col['Fazendo']))


@step(1000)
def columns_reordered():
    titles = [c['titulo'] for c in ai.call('obter_quadro', {})['colunas']]
    assert titles == ['Backlog', 'A fazer', 'Aguardando', 'Fazendo', 'Concluído'], titles
    # A IA move um cartão e cria outro: a tela atualiza sozinha.
    ai.call('mover_cartoes', {'movimentos': [{'id': cards['Agendar consulta'], 'coluna_id': col['Fazendo'], 'posicao': 0}]})
    ai.call('criar_item', {'tipo': 'atividade', 'titulo': 'Criado pela IA', 'kanban_pessoal': True, 'prioridade': 'alta'})
    ai.call('gerenciar_coluna', {'acao': 'criar', 'titulo': 'Ideias', 'cor': '#3f7f8f', 'posicao': 0})


@step(1500)
def live_update():
    k = app.kanban
    titles = [c['titulo'] for c in k.columns()]
    assert titles[0] == 'Ideias', titles
    fazendo = k.column(col['Fazendo'])
    assert fazendo['cartoes'][0]['id'] == cards['Agendar consulta']
    assert any(c['titulo'] == 'Criado pela IA' for c in k.column(col['Backlog'])['cartoes'])
    snap('3-kanban-ao-vivo')
    # Painel de detalhes a partir do cartão.
    card = next(c for c in k.column(col['A fazer'])['cartoes'] if c['id'] == cards['Preparar apresentação trimestral'])
    k.select_card(card)


@step(1500)
def detail_panel():
    assert app.detail_id == cards['Preparar apresentação trimestral']
    assert app.detail_priority.get_active_id() == 'alta'
    assert app.detail_board.get_active_id() == f"c:{col['A fazer']}", app.detail_board.get_active_id()
    snap('4-detalhes')
    app.detail_priority.set_active_id('urgente')
    assert app.detail_board.set_active_id(f'p:{pid}'), 'projeto não listado no seletor'
    app.save_panel()


@step(1500)
def detail_saved():
    item = ai.call('obter_item', {'id': cards['Preparar apresentação trimestral']})['item']
    assert item['prioridade'] == 'urgente' and item['projeto_id'] == pid, item
    # Lista: tarefa fora do quadro pode ir ao Kanban pelo botão.
    app.send_to_kanban(app.items[loose])


@step(1000)
def sent():
    assert ai.call('obter_item', {'id': loose})['item'].get('coluna_id')
    app.select_view('projects')


@step(1200)
def projects_list():
    pv = app.projects
    assert [p['nome'] for p in pv.projects] == ['Lançamento do site', 'Estudos de Rust']
    site = pv.projects[0]
    assert site['total'] == 5 and site['concluidos'] == 1, site
    snap('5-projetos')
    pv.open_project(site)


@step(1500)
def project_board():
    pv = app.projects
    assert pv.showing_board() and app.heading.get_text().endswith('Lançamento do site')
    assert len([f for f in pv.board.lane.get_children() if getattr(f, 'col_id', None)]) == 5
    snap('6-quadro-projeto')
    # A IA conclui um cartão do projeto; cabeçalho de progresso atualiza ao vivo.
    target = next(c for c in pv.board.columns() if c['titulo'] == 'Em andamento')['cartoes'][0]['id']
    ai.call('atualizar_item', {'id': target, 'concluida': True})


@step(1500)
def project_live():
    pv = app.projects
    assert pv.current['concluidos'] == 2, pv.current
    assert '40%' in pv.board_stats.get_text(), pv.board_stats.get_text()
    # A IA exclui o projeto aberto → volta para a lista.
    ai.call('gerenciar_projeto', {'acao': 'excluir', 'id': pid, 'confirmar': True})


@step(1500)
def project_deleted():
    pv = app.projects
    assert not pv.showing_board()
    assert [p['nome'] for p in pv.projects] == ['Estudos de Rust'], pv.projects
    app.search.set_text('rust')
    app.select_view('tasks')


@step(800)
def back_to_tasks():
    assert app.pages.get_visible_child_name() == 'tasks'
    app.search.set_text('')
    snap('7-lista')
    print(f'OK: Kanban renderizado, arraste com marcador, soltar persistido, coluna de conclusão, reordenar colunas, atualização ao vivo vinda da IA, painel com prioridade/quadro, envio ao Kanban, projetos com progresso ao vivo e exclusão remota.', flush=True)
    Gtk.main_quit()


def run(index=0):
    if index >= len(steps):
        return False
    delay, fn = steps[index]

    def go():
        try:
            fn()
        except Exception:
            import traceback; traceback.print_exc(); failures.append(fn.__name__); Gtk.main_quit(); return False
        run(index + 1)
        return False
    GLib.timeout_add(delay, go)


run()
GLib.timeout_add(60000, lambda: (failures.append('timeout'), Gtk.main_quit()))
try:
    Gtk.main()
finally:
    if app.live:
        app.live.stop()
    server.terminate(); server.wait(); tmp.cleanup()
sys.exit(1 if failures else 0)
