"""Lista de tarefas profissional: hierarquia visual, ordenação, arrastar para reordenar e teclado.

Ordem manual e mudança de pai usam atualizar_item(ordem, pai_id) — as mesmas operações da IA.
"""
from datetime import date

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gdk, GLib, Gtk

from kanban import PRIO, due_info, fade_in, lbl, set_cursor, drag_ghost, parse_date
from ui import confirm

ROW_TARGET = 'PT_TASK_ROW'
SORTS = [('manual', 'Ordem manual'), ('prazo', 'Prazo'), ('prioridade', 'Prioridade'), ('nome', 'Nome'), ('recentes', 'Mais recentes')]
PRIO_RANK = {'urgente': 0, 'alta': 1, 'media': 2, 'baixa': 3}

CSS = b'''
.trow { background: #21232c; border: 1px solid transparent; border-radius: 8px; transition: background-color 120ms ease, border-color 120ms ease, box-shadow 120ms ease; }
.trow:hover { background: #272934; border-color: #31343f; }
.trow.sub { background: transparent; }
.trow.sub:hover { background: #24262f; border-color: #2e313b; }
.trow.active { border-color: #5867d1; background: #262a3a; }
.trow.drop-before { box-shadow: inset 0 3px 0 0 #8f9fe6; }
.trow.drop-after { box-shadow: inset 0 -3px 0 0 #8f9fe6; }
.trow.drop-into { border-color: #8f9fe6; background: #2a2e42; }
.trow.dragging { opacity: 0.4; }
.subtree { border-left: 2px solid #2d303b; margin-left: 30px; padding-left: 10px; }
.ttitle { font-size: 14px; color: #eceef4; }
.ttitle.parent { font-weight: 600; color: #f4f5f9; }
.trow.sub .ttitle { font-size: 13px; color: #d8dae4; }
.ttitle.done { color: #8a8e9d; text-decoration: line-through; }
.handle { color: #555968; }
.trow:hover .handle { color: #9ca0b0; }
.subchip { font-size: 11px; font-weight: 600; color: #b3b6c4; background: #2a2d37; border-radius: 9px; padding: 1px 8px; }
.subchip.complete { color: #9fe0bd; background: #23392f; }
.crumb { font-size: 11px; color: #7f8394; }
.tmeta { margin-top: 1px; }
.duechip { font-size: 11px; border-radius: 9px; padding: 1px 8px; background: #2a2d37; color: #b3b6c4; }
.duechip.overdue { background: #47262a; color: #ffb4ad; }
.duechip.today { background: #463c22; color: #f3cf7a; }
.grouphead { margin: 18px 4px 6px 4px; }
.grouptitle { font-size: 12px; font-weight: 700; color: #aeb2c2; }
.groupcount { font-size: 11px; color: #7f8394; background: #23252e; border-radius: 9px; padding: 0 7px; }
button.donetoggle { color: #8d91a2; padding: 4px 8px; margin: 2px 0 4px 2px; border-radius: 6px; font-size: 12px; }
button.donetoggle:hover { color: #e3e5ef; background: #23252e; }
progressbar.mini trough, progressbar.mini progress { min-height: 4px; min-width: 0; }
progressbar.mini { min-width: 0; }
progressbar.mini.horizontal > trough { min-width: 56px; }
progressbar.mini.horizontal > trough > progress { min-width: 0; }
'''


def sort_key(mode):
    def due(i):
        d = parse_date(i.get('prazo'))
        return (d is None, d or date.max)
    done = lambda i: bool(i.get('concluida'))
    if mode == 'prazo':
        return lambda i: (done(i),) + due(i) + (i.get('ordem', 0), i['titulo'].casefold())
    if mode == 'prioridade':
        return lambda i: (done(i), PRIO_RANK.get(i.get('prioridade'), 9)) + due(i) + (i.get('ordem', 0),)
    if mode == 'nome':
        return lambda i: (done(i), i['titulo'].casefold())
    if mode == 'recentes':
        return lambda i: (done(i), -i['id'])
    return lambda i: (done(i), i.get('ordem', 0), i['titulo'].casefold(), i['id'])


def server_order(items):
    """Mesma ordenação usada pelo servidor para índices de 'ordem'."""
    return sorted(items, key=lambda i: (i.get('ordem', 0), i['titulo'].lower(), i['id']))


class TaskList:
    def __init__(self, app, icon_button):
        self.app = app
        self.icon_button = icon_button
        self.known = None
        self.drag_id = None
        self.drop_row = None
        self.rows = {}

    @property
    def mode(self):
        return self.app.sort_mode

    # ---------- dados ----------
    def siblings(self, parent_id, exclude=None):
        return server_order([i for i in self.app.items.values() if i.get('tipo') == 'atividade' and i.get('pai_id') == parent_id and i['id'] != exclude])

    def move(self, item_id, parent_id, index):
        """Reposiciona localmente e confirma com atualizar_item(ordem, pai_id)."""
        item = self.app.items.get(item_id)
        if not item:
            return
        if parent_id == item_id or (parent_id and self.app.is_descendant(self.app.items.get(parent_id, {}), item_id)):
            self.app.flash('Não é possível mover uma tarefa para dentro dela mesma.'); return
        old_parent = item.get('pai_id')
        sibs = self.siblings(parent_id, item_id)
        index = len(sibs) if index is None else max(0, min(index, len(sibs)))
        sibs.insert(index, item)
        for n, s in enumerate(sibs):
            s['ordem'] = n
        item['pai_id'] = parent_id
        if parent_id:
            self.app.expanded.add(parent_id)
        self.app.render_tasks()
        args = {'id': item_id, 'ordem': index}
        if parent_id != old_parent:
            args['pai_id'] = parent_id

        def done(result):
            self.app.items[result['id']] = {**self.app.items.get(result['id'], {}), **result}
            self.app.schedule_refresh(items_only=True)
            return False

        def fail(message):
            self.app.error(message); self.app.sync(); return False
        self.app.invoke('atualizar_item', args, done, fail)
        self.app.play_sound('drop')

    def step(self, item, delta):
        sibs = self.siblings(item.get('pai_id'), item['id'])
        current = [s['id'] for s in self.siblings(item.get('pai_id'))].index(item['id'])
        target = current + delta
        if 0 <= target <= len(sibs):
            self.ensure_manual(); self.move(item['id'], item.get('pai_id'), target)

    def indent(self, item):
        ordered = self.siblings(item.get('pai_id'))
        idx = [s['id'] for s in ordered].index(item['id'])
        if idx == 0:
            self.app.flash('Para virar subtarefa, é preciso haver uma tarefa acima no mesmo nível.'); return
        self.ensure_manual(); self.move(item['id'], ordered[idx - 1]['id'], None)

    def outdent(self, item):
        parent = self.app.items.get(item.get('pai_id'))
        if not parent or parent.get('tipo') != 'atividade':
            self.app.flash('Esta tarefa já está no primeiro nível.'); return
        grand = parent.get('pai_id')
        index = [s['id'] for s in self.siblings(grand)].index(parent['id']) + 1
        self.ensure_manual(); self.move(item['id'], grand, index)

    def ensure_manual(self):
        if self.app.sort_mode != 'manual':
            self.app.set_sort('manual')
            self.app.flash('Ordenação trocada para “Ordem manual”.')

    # ---------- renderização ----------
    def container_of(self, item):
        """Lista (pasta/grupo) mais próxima acima da tarefa, ou None."""
        cur = self.app.items.get(item.get('pai_id')); seen = set()
        while cur and cur['id'] not in seen:
            if cur.get('tipo') in ('pasta', 'grupo'):
                return cur
            seen.add(cur['id']); cur = self.app.items.get(cur.get('pai_id'))
        return None

    def path(self, container):
        parts = []; cur = container; seen = set()
        while cur and cur['id'] not in seen and len(parts) < 4:
            seen.add(cur['id']); parts.insert(0, cur['titulo']); cur = self.app.items.get(cur.get('pai_id'))
        return parts

    def render(self, container, by_parent, tasks, view, selected):
        self.rows = {}
        ids = {t['id'] for t in tasks}
        fresh = set() if self.known is None else ids - self.known
        self.known = ids
        key = sort_key(self.mode)
        self.slot = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)

        def add(parent, depth, box, roots=None):
            for item in sorted(roots if roots is not None else by_parent.get(parent, []), key=key):
                children = by_parent.get(item['id'], [])
                row = self.row(item, depth, children, view, False)
                box.pack_start(row, False, False, 0)
                if item['id'] in fresh:
                    fade_in(row)
                if children:
                    expanded = item['id'] in self.app.expanded
                    reveal = Gtk.Revealer(); reveal.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN); reveal.set_transition_duration(180)
                    nested = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3); nested.get_style_context().add_class('subtree')
                    nested.set_margin_top(3)
                    reveal.add(nested); box.pack_start(reveal, False, False, 0)
                    add(item['id'], depth + 1, nested)
                    reveal.set_reveal_child(expanded)
                    row.reveal = reveal

        # Agrupa as tarefas de primeiro nível pela lista (pasta) a que pertencem.
        groups = {}
        for item in by_parent.get(None, []):
            c = self.container_of(item)
            if selected is not None and c is not None and c['id'] == selected['id']:
                c = None
            groups.setdefault(c['id'] if c else None, (c, []))[1].append(item)
        ordered = sorted(groups.values(), key=lambda g: (g[0] is not None, [p.casefold() for p in self.path(g[0])] if g[0] else []))
        show_headers = len(ordered) > 1 or (ordered and ordered[0][0] is not None)
        for c, roots in ordered:
            gkey = c['id'] if c else 0
            if show_headers:
                head = Gtk.Box(spacing=8); head.get_style_context().add_class('grouphead')
                title = ' › '.join(self.path(c)) if c else ('Nesta lista' if selected is not None else 'Sem lista')
                head.pack_start(lbl(title, 'grouptitle'), False, False, 0)
                head.pack_start(lbl(str(len(roots)), 'groupcount'), False, False, 0)
                container.pack_start(head, False, False, 0)
            active = [r for r in roots if not r.get('concluida')]
            done = [r for r in roots if r.get('concluida')]
            if view in ('done', 'history') or not active:
                add(None, 0, container, roots)
                continue
            add(None, 0, container, active)
            if done:
                opening = gkey in self.app.open_done
                toggle = Gtk.Button(); toggle.get_style_context().add_class('donetoggle'); toggle.set_relief(Gtk.ReliefStyle.NONE); toggle.set_halign(Gtk.Align.START)
                inner = Gtk.Box(spacing=6)
                chevron = Gtk.Image.new_from_icon_name('pan-down-symbolic' if opening else 'pan-end-symbolic', Gtk.IconSize.MENU)
                inner.pack_start(chevron, False, False, 0); inner.pack_start(Gtk.Label(label=f'{len(done)} concluída' + ('' if len(done) == 1 else 's')), False, False, 0)
                toggle.add(inner)
                reveal = Gtk.Revealer(); reveal.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN); reveal.set_transition_duration(180)
                box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3); reveal.add(box)
                add(None, 0, box, done)
                reveal.set_reveal_child(opening)

                def flip(_b, k=gkey, r=reveal, ch=chevron):
                    now = not r.get_reveal_child(); r.set_reveal_child(now)
                    (self.app.open_done.add if now else self.app.open_done.discard)(k)
                    ch.set_from_icon_name('pan-down-symbolic' if now else 'pan-end-symbolic', Gtk.IconSize.MENU)
                toggle.connect('clicked', flip)
                container.pack_start(toggle, False, False, 0)
                container.pack_start(reveal, False, False, 0)

    def row(self, item, depth, children, view, show_crumb):
        app = self.app
        ev = Gtk.EventBox(); ev.item_id = item['id']; ev.reveal = None; ev.set_can_focus(True)
        ctx = ev.get_style_context(); ctx.add_class('trow')
        if depth:
            ctx.add_class('sub')
        if app.active_task_id == item['id']:
            ctx.add_class('active')
        self.rows[item['id']] = ev
        h = Gtk.Box(spacing=8); h.set_margin_start(6); h.set_margin_end(8)
        ev.add(h)

        if self.mode == 'manual':
            handle = Gtk.EventBox(); handle.set_tooltip_text('Arraste para reordenar')
            img = Gtk.Image.new_from_icon_name('list-drag-handle-symbolic', Gtk.IconSize.MENU); img.get_style_context().add_class('handle')
            handle.add(img); set_cursor(handle, 'grab')
            handle.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, [Gtk.TargetEntry.new(ROW_TARGET, Gtk.TargetFlags.SAME_APP, 3)], Gdk.DragAction.MOVE)
            handle.connect('drag-begin', self.drag_begin, item, ev)
            handle.connect('drag-data-get', lambda _w, _c, sel, _i, _t, i=item['id']: sel.set(sel.get_target(), 8, str(i).encode()))
            handle.connect('drag-end', self.drag_end, ev)
            h.pack_start(handle, False, False, 0)

        if children:
            arrow = Gtk.Button(); arrow.get_style_context().add_class('icon'); arrow.set_relief(Gtk.ReliefStyle.NONE)
            icons = Gtk.Stack(); icons.set_transition_type(Gtk.StackTransitionType.ROTATE_LEFT_RIGHT if hasattr(Gtk.StackTransitionType, 'ROTATE_LEFT_RIGHT') else Gtk.StackTransitionType.CROSSFADE); icons.set_transition_duration(160)
            icons.add_named(Gtk.Image.new_from_icon_name('pan-end-symbolic', Gtk.IconSize.MENU), 'closed'); icons.add_named(Gtk.Image.new_from_icon_name('pan-down-symbolic', Gtk.IconSize.MENU), 'open')
            icons.show_all(); icons.set_visible_child_name('open' if item['id'] in app.expanded else 'closed')
            arrow.add(icons); arrow.set_tooltip_text('Mostrar ou ocultar subtarefas')
            arrow.connect('clicked', lambda _b: self.toggle(ev, icons, item))
            self.slot.add_widget(arrow); h.pack_start(arrow, False, False, 0)
        else:
            spacer = Gtk.Box(); spacer.set_size_request(26, -1); self.slot.add_widget(spacer); h.pack_start(spacer, False, False, 0)

        ck = Gtk.CheckButton(); ck.set_active(bool(item.get('concluida'))); ck.set_sensitive(item['id'] not in app.pending); ck.connect('toggled', app.toggle, item)
        ck.set_valign(Gtk.Align.CENTER); h.pack_start(ck, False, False, 0)
        if item.get('prioridade') in PRIO:
            name, color = PRIO[item['prioridade']]
            dot = Gtk.Label(); dot.set_markup(f'<span foreground="{color}" size="small">●</span>'); dot.set_tooltip_text('Prioridade ' + name.lower()); h.pack_start(dot, False, False, 0)

        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1); texts.set_valign(Gtk.Align.CENTER)
        texts.set_margin_top(9 if depth == 0 else 6); texts.set_margin_bottom(9 if depth == 0 else 6)
        title = lbl(item['titulo'], 'ttitle'); tctx = title.get_style_context()
        if children:
            tctx.add_class('parent')
        if item.get('concluida'):
            tctx.add_class('done')
        texts.pack_start(title, False, False, 0)
        h.pack_start(texts, True, True, 0)

        # Segunda linha: metadados alinhados sob o título (prazo, progresso, etiquetas, sinais).
        meta = Gtk.Box(spacing=10); meta.get_style_context().add_class('tmeta')
        if view in ('done', 'history') and item.get('atualizado_em_utc'):
            d = lbl('Concluída ' + item['atualizado_em_utc'][8:10] + '/' + item['atualizado_em_utc'][5:7], 'duechip'); meta.pack_start(d, False, False, 0)
        else:
            text, cls = due_info(item.get('prazo'), item.get('concluida'))
            if text:
                d = lbl(text, 'duechip' + (' ' + cls if cls else '')); d.set_tooltip_text('Prazo ' + item['prazo']); meta.pack_start(d, False, False, 0)
        if children:
            total = len(children); done_n = sum(1 for c in children if c.get('concluida'))
            prog = Gtk.Box(spacing=6); prog.set_tooltip_text(f'{done_n} de {total} subtarefas concluídas')
            bar = Gtk.ProgressBar(); bar.get_style_context().add_class('mini'); bar.set_fraction(done_n / total); bar.set_size_request(56, -1); bar.set_valign(Gtk.Align.CENTER)
            prog.pack_start(bar, False, False, 0); prog.pack_start(lbl(f'{done_n}/{total}', 'subchip' + (' complete' if done_n == total else '')), False, False, 0)
            meta.pack_start(prog, False, False, 0)
        names = item.get('tags', [])
        if names:
            tags = Gtk.Box(spacing=5)
            for tag in names[:3]:
                tags.pack_start(app.tag_widget(tag), False, False, 0)
            if len(names) > 3:
                more = lbl(f'+{len(names) - 3}', 'groupcount'); more.set_tooltip_text(', '.join(names[3:])); tags.pack_start(more, False, False, 0)
            meta.pack_start(tags, False, False, 0)
        if item.get('lembrete_utc'):
            bell = Gtk.Image.new_from_icon_name('alarm-symbolic', Gtk.IconSize.MENU); bell.set_tooltip_text('Tem lembrete'); bell.set_opacity(0.7); meta.pack_start(bell, False, False, 0)
        if item.get('coluna_id'):
            where = app.project_names.get(item.get('projeto_id'), 'Projeto') if item.get('projeto_id') else 'Kanban pessoal'
            bi = Gtk.Image.new_from_icon_name('view-column-symbolic', Gtk.IconSize.MENU); bi.set_opacity(0.55); bi.set_tooltip_text('No quadro: ' + where); meta.pack_start(bi, False, False, 0)
        if meta.get_children():
            texts.set_spacing(5); texts.pack_start(meta, False, False, 0)

        actions = Gtk.Box(spacing=0); actions.set_opacity(0.0)
        icon_button = self.icon_button
        if not item.get('coluna_id'):
            actions.pack_start(icon_button('view-column-symbolic', lambda *_: app.send_to_kanban(item), 'Enviar ao Kanban pessoal'), False, False, 0)
        actions.pack_start(icon_button('list-add-symbolic', lambda *_: app.editor(None, 'atividade', item), 'Adicionar subtarefa'), False, False, 0)
        actions.pack_start(icon_button('document-edit-symbolic', lambda *_: app.show_detail(item), 'Detalhes'), False, False, 0)
        h.pack_end(actions, False, False, 0)
        ev.actions = actions
        ev.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        ev.connect('enter-notify-event', lambda *_: self.fade(actions, 1.0))
        ev.connect('leave-notify-event', lambda w, e: e.detail != Gdk.NotifyType.INFERIOR and self.fade(actions, 0.0))
        ev.connect('focus-in-event', lambda *_: (self.fade(actions, 1.0), setattr(app, 'active_task_id', item['id']), False)[2])
        ev.connect('focus-out-event', lambda *_: self.fade(actions, 0.0))
        ev.connect('button-press-event', self.press, item)
        ev.connect('key-press-event', self.key, item)

        if self.mode == 'manual':
            ev.drag_dest_set(Gtk.DestDefaults.MOTION | Gtk.DestDefaults.DROP, [Gtk.TargetEntry.new(ROW_TARGET, Gtk.TargetFlags.SAME_APP, 3)], Gdk.DragAction.MOVE)
            ev.connect('drag-motion', self.motion, item)
            ev.connect('drag-leave', lambda w, *_: self.clear_drop())
            ev.connect('drag-data-received', self.received, item)
        return ev

    def fade(self, widget, target):
        if not Gtk.Settings.get_default().get_property('gtk-enable-animations'):
            widget.set_opacity(target); return False
        start = widget.get_opacity(); began = [None]
        widget._fade_gen = getattr(widget, '_fade_gen', 0) + 1; gen = widget._fade_gen

        def tick(w, clock):
            if gen != w._fade_gen:
                return False
            if began[0] is None:
                began[0] = clock.get_frame_time()
            t = min(1.0, (clock.get_frame_time() - began[0]) / 120000)
            w.set_opacity(start + (target - start) * t)
            return t < 1
        widget.add_tick_callback(tick)
        return False

    def toggle(self, ev, icons, item):
        opening = item['id'] not in self.app.expanded
        (self.app.expanded.add if opening else self.app.expanded.discard)(item['id'])
        icons.set_visible_child_name('open' if opening else 'closed')
        if ev.reveal:
            ev.reveal.set_reveal_child(opening)

    # ---------- interação ----------
    def press(self, widget, event, item):
        widget.grab_focus()
        self.app.active_task_id = item['id']
        for rid, r in self.rows.items():
            (r.get_style_context().add_class if rid == item['id'] else r.get_style_context().remove_class)('active')
        if event.button == 3:
            self.menu(event, item); return True
        if event.type == Gdk.EventType._2BUTTON_PRESS:
            self.app.quick_preview(item); return True
        if event.button == 1:
            self.app.show_detail(item)
        return False

    def key(self, _w, event, item):
        alt = event.state & Gdk.ModifierType.MOD1_MASK
        k = event.keyval
        if alt and k == Gdk.KEY_Up:
            self.step(item, -1); return True
        if alt and k == Gdk.KEY_Down:
            self.step(item, +1); return True
        if alt and k == Gdk.KEY_Right:
            self.indent(item); return True
        if alt and k == Gdk.KEY_Left:
            self.outdent(item); return True
        if k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.app.show_detail(item); return True
        if k == Gdk.KEY_Delete:
            self.delete(item); return True
        return False

    def delete(self, item):
        if confirm(self.app, f'Excluir “{item["titulo"]}”?', 'A tarefa e todas as subtarefas serão excluídas permanentemente.', 'Excluir tarefa'):
            def done(_r):
                self.app.items.pop(item['id'], None)
                if self.app.detail_id == item['id']:
                    self.app.close_detail()
                self.app.render_tasks(); self.app.schedule_refresh(items_only=True); return False
            self.app.invoke('excluir_item', {'id': item['id'], 'confirmar': True}, done)

    def menu(self, event, item):
        app = self.app; m = Gtk.Menu()

        def add(text, cb, sensitive=True, parent=m):
            mi = Gtk.MenuItem(label=text); mi.set_sensitive(sensitive); mi.connect('activate', lambda *_: cb()); parent.append(mi); return mi
        add('Abrir detalhes', lambda: app.show_detail(item))
        add('Prévia ampliada', lambda: app.quick_preview(item))
        add('Adicionar subtarefa…', lambda: app.editor(None, 'atividade', item))
        m.append(Gtk.SeparatorMenuItem())
        add('Mover para cima\tAlt+↑', lambda: self.step(item, -1))
        add('Mover para baixo\tAlt+↓', lambda: self.step(item, +1))
        add('Tornar subtarefa da anterior\tAlt+→', lambda: self.indent(item))
        add('Subir um nível\tAlt+←', lambda: self.outdent(item), bool(app.items.get(item.get('pai_id'), {}).get('tipo') == 'atividade'))
        m.append(Gtk.SeparatorMenuItem())
        prio = Gtk.MenuItem(label='Prioridade'); sub = Gtk.Menu(); prio.set_submenu(sub); m.append(prio)
        for key, (name, _c) in list(PRIO.items()) + [(None, ('Sem prioridade', None))]:
            mi = Gtk.CheckMenuItem(label=name); mi.set_draw_as_radio(True); mi.set_active(item.get('prioridade') == key)
            mi.connect('activate', lambda w, k=key: w.get_active() and app.invoke('atualizar_item', {'id': item['id'], 'prioridade': k}, lambda r: app.upsert(r)))
            sub.append(mi)
        if item.get('coluna_id'):
            add('Tirar do quadro', lambda: app.invoke('atualizar_item', {'id': item['id'], 'coluna_id': None}, lambda r: app.upsert(r)))
        else:
            add('Enviar ao Kanban pessoal', lambda: app.send_to_kanban(item))
        m.append(Gtk.SeparatorMenuItem())
        add('Excluir…', lambda: self.delete(item))
        m.show_all(); m.popup_at_pointer(event)

    # ---------- arrastar ----------
    def drag_begin(self, _handle, context, item, row):
        self.drag_id = item['id']
        self._ghost = drag_ghost(item['titulo'], row.get_allocated_width() // 2, 'kcard', item.get('prioridade'))
        Gtk.drag_set_icon_widget(context, self._ghost, 16, 16)
        row.get_style_context().add_class('dragging')

    def drag_end(self, _handle, _context, row):
        row.get_style_context().remove_class('dragging')
        self.drag_id = None; self._ghost = None; self.clear_drop()

    def zone(self, widget, y, item):
        hgt = max(1, widget.get_allocated_height())
        if self.drag_id == item['id'] or self.app.is_descendant(item, self.drag_id or -1):
            return None
        if y < hgt * 0.3:
            return 'before'
        if y > hgt * 0.7:
            return 'after'
        return 'into'

    def clear_drop(self):
        if self.drop_row is not None:
            ctx = self.drop_row.get_style_context()
            for c in ('drop-before', 'drop-after', 'drop-into'):
                ctx.remove_class(c)
        self.drop_row = None

    def motion(self, widget, context, _x, y, time, item):
        z = self.zone(widget, y, item)
        if self.drop_row is not widget:
            self.clear_drop()
        self.drop_row = widget
        ctx = widget.get_style_context()
        for c in ('before', 'after', 'into'):
            (ctx.add_class if c == z else ctx.remove_class)('drop-' + c)
        if z is None:
            Gdk.drag_status(context, 0, time)
        return False

    def received(self, widget, _context, _x, y, selection, _info, _time, item):
        try:
            dragged = int(selection.get_data().decode())
        except (ValueError, AttributeError):
            return
        z = self.zone(widget, y, item)
        self.clear_drop()
        if z is None or dragged == item['id']:
            return
        if z == 'into':
            GLib.idle_add(self.move, dragged, item['id'], None)
            return
        parent = item.get('pai_id')
        order = [s['id'] for s in self.siblings(parent, dragged)]
        index = order.index(item['id']) + (1 if z == 'after' else 0)
        GLib.idle_add(self.move, dragged, parent, index)
