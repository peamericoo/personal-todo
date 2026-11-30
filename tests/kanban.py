"""Kanban, projetos, tempo real (SSE) e migração de banco da versão 0.2.

Uso: python3 tests/kanban.py [binario_novo] [binario_antigo_opcional]
"""
import json, os, subprocess, sys, tempfile, threading, time, urllib.error, urllib.request

binary = sys.argv[1] if len(sys.argv) > 1 else 'target/release/personal-todo'
old_binary = sys.argv[2] if len(sys.argv) > 2 else None
token = 'test-token-' + 'k' * 48
PORT = '19881'
BASE = f'http://127.0.0.1:{PORT}'


def start(exe, env):
    p = subprocess.Popen([exe], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    for _ in range(100):
        try:
            with urllib.request.urlopen(BASE + '/health', timeout=1):
                return p
        except Exception:
            if p.poll() is not None:
                raise RuntimeError(p.stderr.read().decode())
            time.sleep(.05)
    raise RuntimeError('Servidor não iniciou')


def call(name, args, fail=False):
    body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}}).encode()
    r = urllib.request.Request(BASE + '/mcp', body, {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token})
    with urllib.request.urlopen(r, timeout=10) as resp:
        result = json.load(resp)['result']
    assert result.get('isError', False) == fail, (name, args, result)
    text = result['content'][0]['text']
    return text if fail else json.loads(text)


def board(projeto=None):
    args = {} if projeto is None else {'projeto_id': projeto}
    return call('obter_quadro', args)


def col_cards(b, title):
    c = next(c for c in b['colunas'] if c['titulo'] == title)
    return [x['id'] for x in c['cartoes']]


def col_id(b, title):
    return next(c['id'] for c in b['colunas'] if c['titulo'] == title)


with tempfile.TemporaryDirectory() as d:
    env = dict(os.environ, PORT=PORT, MCP_TOKEN=token, DATABASE_PATH=d + '/db.sqlite')
    legacy = None
    if old_binary:
        # Banco criado pela versão antiga, depois aberto pela nova (migração aditiva).
        p = start(old_binary, env)
        try:
            pasta = call('criar_item', {'tipo': 'pasta', 'titulo': 'Antiga'})['id']
            legacy = call('criar_item', {'tipo': 'atividade', 'titulo': 'Legada', 'pai_id': pasta, 'tags': ['x'], 'prazo': '01/01/2030'})['id']
        finally:
            p.terminate(); p.wait()
    p = start(binary, env)
    try:
        if legacy:
            item = call('obter_item', {'id': legacy})['item']
            assert item['titulo'] == 'Legada' and item['tags'] == ['x'] and 'coluna_id' not in item

        # Kanban pessoal semeado com colunas padrão.
        b = board()
        assert b['projeto'] is None
        assert [c['titulo'] for c in b['colunas']] == ['Backlog', 'A fazer', 'Fazendo', 'Aguardando', 'Concluído']
        assert [c['conclui'] for c in b['colunas']] == [False, False, False, False, True]
        todo, doing, done = col_id(b, 'A fazer'), col_id(b, 'Fazendo'), col_id(b, 'Concluído')

        # Tempo real: assina /events e conta mudanças.
        events = []
        def listen():
            r = urllib.request.Request(BASE + '/events', headers={'Authorization': 'Bearer ' + token})
            with urllib.request.urlopen(r, timeout=30) as resp:
                for raw in resp:
                    line = raw.decode().strip()
                    if line.startswith('data:'):
                        events.append(json.loads(line[5:]))
        threading.Thread(target=listen, daemon=True).start()
        time.sleep(.3)
        assert events and 'rev' in events[0]

        # Criação direta no quadro.
        a = call('criar_item', {'tipo': 'atividade', 'titulo': 'A', 'kanban_pessoal': True, 'prioridade': 'alta'})
        assert a['coluna_id'] == col_id(b, 'Backlog') and a['prioridade'] == 'alta' and a['posicao'] == 0
        bb = call('criar_item', {'tipo': 'atividade', 'titulo': 'B', 'coluna_id': todo})['id']
        c = call('criar_item', {'tipo': 'atividade', 'titulo': 'C', 'coluna_id': todo, 'posicao': 0})['id']
        assert col_cards(board(), 'A fazer') == [c, bb]
        call('criar_item', {'tipo': 'pasta', 'titulo': 'X', 'coluna_id': todo}, True)
        call('criar_item', {'tipo': 'atividade', 'titulo': 'X', 'prioridade': 'altíssima'}, True)

        # Movimento em lote, reordenação e conclusão automática.
        moved = call('mover_cartoes', {'movimentos': [{'id': a['id'], 'coluna_id': doing}, {'id': bb, 'coluna_id': todo, 'posicao': 0}]})['movidos']
        assert moved[0]['coluna_id'] == doing
        assert col_cards(board(), 'A fazer') == [bb, c]
        r = call('mover_cartoes', {'movimentos': [{'id': a['id'], 'coluna_id': done}]})['movidos'][0]
        assert r['concluida'] is True
        r = call('mover_cartoes', {'movimentos': [{'id': a['id'], 'coluna_id': doing}]})['movidos'][0]
        assert r['concluida'] is False
        # Checkbox da lista → vai para Concluído; desmarcar volta para a última coluna antes dele.
        assert call('atualizar_item', {'id': c, 'concluida': True})['coluna_id'] == done
        assert call('atualizar_item', {'id': c, 'concluida': False})['coluna_id'] == col_id(b, 'Aguardando')
        # Tarefa existente (fora do quadro) entra pelo atualizar_item.
        loose = call('criar_item', {'tipo': 'atividade', 'titulo': 'Solta'})['id']
        assert call('atualizar_item', {'id': loose, 'kanban_pessoal': True})['coluna_id'] == col_id(b, 'Backlog')
        assert 'coluna_id' not in call('atualizar_item', {'id': loose, 'coluna_id': None})
        # Subtarefas contadas no cartão.
        call('criar_item', {'tipo': 'atividade', 'titulo': 's1', 'pai_id': bb})
        sid = call('criar_item', {'tipo': 'atividade', 'titulo': 's2', 'pai_id': bb})['id']
        call('atualizar_item', {'id': sid, 'concluida': True})
        card = next(x for x in board()['colunas'][1]['cartoes'] if x['id'] == bb)
        assert card['subtarefas'] == {'total': 2, 'concluidas': 1}
        assert len(next(cc for cc in board()['colunas'] if cc['id'] == doing)['cartoes']) == 1
        assert next(cc for cc in call('obter_quadro', {'incluir_concluidas': False})['colunas'] if cc['id'] == done)['cartoes'] == []

        # Colunas: criar, renomear, WIP, reordenar, excluir movendo cartões.
        cols = call('gerenciar_coluna', {'acao': 'criar', 'titulo': 'Ideias', 'posicao': 0, 'cor': '#AABBCC'})['colunas']
        assert cols[0]['titulo'] == 'Ideias' and cols[0]['cor'] == '#aabbcc'
        ideias = cols[0]['id']
        call('gerenciar_coluna', {'acao': 'atualizar', 'id': ideias, 'titulo': 'Ideias 💡', 'limite_wip': 3})
        ids = [x['id'] for x in board()['colunas']]
        call('gerenciar_coluna', {'acao': 'reordenar', 'ordem': ids[1:] + ids[:1]})
        assert board()['colunas'][-1]['titulo'] == 'Ideias 💡' and board()['colunas'][-1]['limite_wip'] == 3
        call('gerenciar_coluna', {'acao': 'reordenar', 'ordem': ids[1:]}, True)
        call('mover_cartoes', {'movimentos': [{'id': bb, 'coluna_id': ideias}]})
        call('gerenciar_coluna', {'acao': 'excluir', 'id': ideias, 'mover_cartoes_para': todo})
        assert bb in col_cards(board(), 'A fazer')
        # Marcar coluna como conclusão conclui seus cartões.
        call('gerenciar_coluna', {'acao': 'atualizar', 'id': todo, 'conclui': True})
        assert call('obter_item', {'id': bb})['item']['concluida'] is True
        call('gerenciar_coluna', {'acao': 'atualizar', 'id': todo, 'conclui': False})

        # Projetos.
        pr = call('gerenciar_projeto', {'acao': 'criar', 'nome': 'Site', 'emoji': '🚀', 'cor': '#427e73', 'prazo': '31/12/2030', 'descricao': '# Site'})
        pid = pr['projeto']['id']
        assert [c['titulo'] for c in pr['colunas']] == ['Backlog', 'A fazer', 'Em andamento', 'Em revisão', 'Concluído']
        t1 = call('criar_item', {'tipo': 'atividade', 'titulo': 'Layout', 'projeto_id': pid})
        assert t1['projeto_id'] == pid
        t2 = call('criar_item', {'tipo': 'atividade', 'titulo': 'Deploy', 'projeto_id': pid, 'prazo': '01/01/2020'})['id']
        pb = board(pid)
        call('mover_cartoes', {'movimentos': [{'id': t1['id'], 'coluna_id': col_id(pb, 'Concluído')}]})
        proj = call('listar_projetos', {})['projetos'][0]
        assert (proj['total'], proj['concluidos'], proj['progresso'], proj['atrasados']) == (2, 1, 50, 1), proj
        assert len(call('listar_itens', {'projeto_id': pid})['itens']) == 2
        # Coluna de outro quadro não pode ser misturada.
        call('criar_item', {'tipo': 'atividade', 'titulo': 'X', 'projeto_id': pid, 'coluna_id': todo}, True)
        custom = call('gerenciar_projeto', {'acao': 'criar', 'nome': 'Custom', 'colunas': ['Entrada', 'Feito']})
        assert [c['conclui'] for c in custom['colunas']] == [False, True]
        call('gerenciar_projeto', {'acao': 'atualizar', 'id': pid, 'status': 'pausado', 'nome': 'Site novo', 'posicao': 1})
        assert call('listar_projetos', {'status': 'pausado'})['projetos'][0]['nome'] == 'Site novo'
        assert call('listar_projetos', {})['projetos'][0]['nome'] == 'Custom'
        call('gerenciar_projeto', {'acao': 'atualizar', 'id': pid, 'status': 'arquivado'})
        assert all(x['id'] != pid for x in call('listar_projetos', {})['projetos'])
        assert any(x['id'] == pid for x in call('listar_projetos', {'incluir_arquivados': True})['projetos'])
        # Excluir projeto mantendo tarefas.
        call('gerenciar_projeto', {'acao': 'excluir', 'id': pid}, True)
        call('gerenciar_projeto', {'acao': 'excluir', 'id': pid, 'confirmar': True})
        assert 'coluna_id' not in call('obter_item', {'id': t2})['item']
        # Excluir projeto apagando tarefas.
        cid = custom['projeto']['id']
        z = call('criar_item', {'tipo': 'atividade', 'titulo': 'Z', 'projeto_id': cid})['id']
        assert call('gerenciar_projeto', {'acao': 'excluir', 'id': cid, 'confirmar': True, 'excluir_tarefas': True})['tarefas_excluidas'] == 1
        call('obter_item', {'id': z}, True)
        # Último quadro não fica sem colunas.
        only = call('gerenciar_projeto', {'acao': 'criar', 'nome': 'Uma', 'colunas': ['Única']})
        call('gerenciar_coluna', {'acao': 'excluir', 'id': only['colunas'][0]['id']}, True)

        # Ordem manual na lista (MCP-first) e guia.
        pa = call('criar_item', {'tipo': 'pasta', 'titulo': 'Ordem'})['id']
        o = [call('criar_item', {'tipo': 'atividade', 'titulo': t, 'pai_id': pa})['id'] for t in 'abc']
        assert [call('obter_item', {'id': i})['item']['ordem'] for i in o] == [0, 1, 2]
        r = call('reordenar_itens', {'ids': [o[2], o[0]]})
        assert [x['id'] for x in r['itens']] == [o[2], o[0], o[1]]
        assert call('atualizar_item', {'id': o[1], 'ordem': 0})['ordem'] == 0
        assert call('obter_item', {'id': o[2]})['item']['ordem'] == 1
        call('reordenar_itens', {'ids': [o[0], pa]}, True)
        first = call('criar_item', {'tipo': 'atividade', 'titulo': 'topo', 'pai_id': pa, 'ordem': 0})
        assert first['ordem'] == 0 and call('obter_item', {'id': o[1]})['item']['ordem'] == 1
        sub = call('atualizar_item', {'id': o[0], 'pai_id': o[1]})
        assert sub['pai_id'] == o[1] and sub['ordem'] == 0
        # Persistência após reinício (colunas não são re-semeadas).
        p.terminate(); p.wait(); p = start(binary, env)
        assert len(board()['colunas']) == 5 and bb in col_cards(board(), 'A fazer')

        time.sleep(.3)
        changes = [e for e in events if 'ferramenta' in e]
        assert len(changes) >= 20 and all(changes[i]['rev'] < changes[i + 1]['rev'] for i in range(len(changes) - 1)), changes
        assert not any(e['ferramenta'] in ('obter_quadro', 'listar_projetos') for e in changes)
        print(f'OK: migração 0.2→0.3, Kanban pessoal padrão, cartões, lote, conclusão automática, colunas, WIP, projetos, progresso, exclusões e {len(changes)} eventos em tempo real.')
    finally:
        p.terminate(); p.wait()
