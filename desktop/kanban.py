"""Kanban pessoal e Projetos do Personal To-Do (GTK 3).

Toda ação chama as mesmas ferramentas MCP que a IA usa (obter_quadro, mover_cartoes,
gerenciar_coluna, listar_projetos, gerenciar_projeto, criar_item, atualizar_item).
"""
import re
from datetime import date, datetime
from html import escape

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gdk, GLib, Gtk

from ui import Modal, ask_text, buffer_text, confirm, entry, option_list, text_area

CARD_TARGET = 'PT_KANBAN_CARD'
COLUMN_TARGET = 'PT_KANBAN_COLUMN'
PRIORITIES = [('urgente', 'Urgente', '#e5675c'), ('alta', 'Alta', '#d08a4a'), ('media', 'Média', '#c4b05a'), ('baixa', 'Baixa', '#6f8fa8')]
PRIO = {k: (name, color) for k, name, color in PRIORITIES}
PALETTE = [('Azul', '#596b9b'), ('Roxo', '#6b5e91'), ('Verde', '#427e73'), ('Âmbar', '#886b42'), ('Rosa', '#8c596b'), ('Cinza', '#536c7d'), ('Vermelho', '#9b4d4d'), ('Ciano', '#3f7f8f')]
STATUS = [('planejado', 'Planejado', '#536c7d'), ('ativo', 'Ativo', '#427e73'), ('pausado', 'Pausado', '#886b42'), ('concluido', 'Concluído', '#596b9b'), ('arquivado', 'Arquivado', '#44475a')]
STATUS_MAP = {k: (name, color) for k, name, color in STATUS}
HEX = re.compile(r'^#[0-9a-fA-F]{6}$')

CSS = b'''
.kboard { background: #17191f; }
.ktoolbar { margin-bottom: 14px; }
.kcolumn { background: #1c1e26; border: 1px solid #2a2d37; border-radius: 10px; transition: border-color 140ms ease, opacity 140ms ease; }
.kcolumn.kdrop-left { border-left: 3px solid #8f9fe6; }
.kcolumn.kdrop-right { border-right: 3px solid #8f9fe6; }
.kcolumn.kdragging { opacity: 0.45; }
.kcolhead { padding: 10px 10px 4px 12px; }
.kcoltitle { font-weight: 700; color: #eceef5; font-size: 13px; }
.kcount { color: #b3b6c4; font-size: 11px; font-weight: 600; background: #2a2d37; border-radius: 10px; padding: 1px 8px; min-width: 10px; }
.kcount.over { color: #ffcfc9; background: #6a2f33; }
.kcard { background: #262832; border: 1px solid #343744; border-radius: 8px; transition: background-color 140ms ease, border-color 140ms ease, box-shadow 140ms ease; }
.kcard:hover { background: #2c2f3a; border-color: #4a4e60; box-shadow: 0 2px 6px rgba(0,0,0,0.25); }
.kcard.prio-urgente { border-left: 3px solid #e5675c; }
.kcard.prio-alta { border-left: 3px solid #d08a4a; }
.kcard.prio-media { border-left: 3px solid #c4b05a; }
.kcard.prio-baixa { border-left: 3px solid #6f8fa8; }
.kcard.kselected { border-color: #8f9fe6; }
.ktitle { color: #eeeff4; font-size: 13px; }
.kcard.done .ktitle { color: #8f93a1; text-decoration: line-through; }
.kmeta { color: #a6a9b6; font-size: 11px; }
.kmeta.overdue { color: #ff9f97; }
.kmeta.today { color: #f3cf7a; }
.kplaceholder { background: rgba(143,159,230,0.10); border: 1px dashed #8f9fe6; border-radius: 7px; }
.kempty { color: #6f7383; font-size: 12px; margin: 14px 4px; }
button.kaddbtn { background: transparent; color: #8d91a2; border-radius: 7px; padding: 8px 10px; transition: background-color 120ms ease, color 120ms ease; }
button.kaddbtn:hover { background: #262833; color: #e3e5ef; }
entry.kadd { background: #262832; border: 1px solid #8f9fe6; border-radius: 7px; padding: 8px 10px; color: #eff0f6; }
button.kaddcol { background: transparent; border: 1px dashed #353844; border-radius: 10px; color: #9195a6; padding: 12px 16px; transition: background-color 140ms ease, color 140ms ease, border-color 140ms ease; }
button.kaddcol:hover { background: #1f2129; color: #e3e5ef; border-color: #4a4e60; }
.prio-chip { font-size: 10px; font-weight: 700; }
.projcard { background: #22242d; border: 1px solid #323541; border-radius: 10px; padding: 0; transition: background-color 140ms ease, border-color 140ms ease, box-shadow 140ms ease; }
.projcard:hover { background: #272934; border-color: #4a4e60; box-shadow: 0 3px 10px rgba(0,0,0,0.3); }
.projbody { padding: 0; }
.tagmini { border-radius: 4px; padding: 2px 7px; font-size: 10px; color: #ffffff; }
.projname { font-weight: 700; font-size: 15px; color: #f1f2f7; }
.chip { border-radius: 9px; padding: 2px 9px; font-size: 11px; color: #ffffff; }
progressbar trough { background: #30333c; min-height: 6px; border-radius: 3px; border: 0; }
progressbar progress { background: #aebcf5; min-height: 6px; border-radius: 3px; border: 0; }
.projheader { margin-bottom: 12px; }
.stack-section { background: #1a1c23; border: 1px solid #2a2d37; border-radius: 12px; }
.stack-head { padding: 0; border-radius: 12px; transition: background-color 120ms ease; }
.stack-head:hover { background: #20222b; }
.stack-name { font-size: 16px; font-weight: 700; color: #f2f3f8; }
.stack-stats { font-size: 12px; color: #9ea2b2; }
.stack-stripe { border-radius: 3px; min-width: 4px; }
.stack-body { padding: 0; }
.toast { background: #2b2f45; color: #e8ebff; border: 1px solid #45508f; border-radius: 9px; padding: 9px 14px; font-size: 13px; }
.tagpill { background: #262933; border: 1px solid #323542; border-radius: 10px; padding: 1px 8px 1px 6px; }
.tagpill label { font-size: 11px; color: #c9ccd8; }
.live-on { color: #7fd1a8; font-size: 11px; }
.live-off { color: #8d909e; font-size: 11px; }
.swatch { border-radius: 50%; min-width: 18px; min-height: 18px; padding: 0; border: 2px solid transparent; }
.swatch.active { border-color: #ffffff; }
.prio-dot { font-size: 10px; }
'''


def safe_color(value, fallback='#536c7d'):
    return value if isinstance(value, str) and HEX.match(value) else fallback


def lbl(text='', cls=None, wrap=False, xalign=0):
    w = Gtk.Label(label=text)
    w.set_xalign(xalign)
    if wrap:
        w.set_line_wrap(True)
        w.set_line_wrap_mode(2)  # WORD_CHAR
    else:
        w.set_ellipsize(3)
    if cls:
        for c in cls.split():
            w.get_style_context().add_class(c)
    return w


def dot(color, size='large'):
    w = Gtk.Label()
    w.set_markup(f'<span foreground="{safe_color(color)}" size="{size}">●</span>')
    return w


def chip(text, color):
    w = lbl(text, 'chip')
    provider = Gtk.CssProvider()
    provider.load_from_data(('.chip { background: ' + safe_color(color) + '; }').encode())
    w.get_style_context().add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
    w.set_valign(Gtk.Align.CENTER); w.set_halign(Gtk.Align.START)
    return w


def set_cursor(widget, name):
    def realize(w):
        window = w.get_window()
        if window:
            window.set_cursor(Gdk.Cursor.new_from_name(w.get_display(), name))
    widget.connect('realize', realize)


def fade_in(widget, duration=180000):
    """Fade curto para elementos novos; respeita a preferência de animações do sistema."""
    if not Gtk.Settings.get_default().get_property('gtk-enable-animations'):
        return
    widget.set_opacity(0)
    start = [None]

    def tick(w, clock):
        now = clock.get_frame_time()
        if start[0] is None:
            start[0] = now
        t = min(1.0, (now - start[0]) / duration)
        w.set_opacity(1 - (1 - t) ** 3)
        return t < 1
    widget.add_tick_callback(tick)


def animate_fraction(bar, target, duration=420000):
    target = max(0.0, min(1.0, target))
    start = bar.get_fraction()
    if abs(start - target) < 0.001 or not Gtk.Settings.get_default().get_property('gtk-enable-animations'):
        bar.set_fraction(target); return
    bar._anim = getattr(bar, '_anim', 0) + 1; gen = bar._anim; began = [None]

    def tick(w, clock):
        if gen != w._anim:
            return False
        if began[0] is None:
            began[0] = clock.get_frame_time()
        t = min(1.0, (clock.get_frame_time() - began[0]) / duration)
        w.set_fraction(start + (target - start) * (1 - (1 - t) ** 3))
        return t < 1
    bar.add_tick_callback(tick)


def parse_date(text):
    try:
        return datetime.strptime(text, '%d/%m/%Y').date()
    except (TypeError, ValueError):
        return None


def due_info(prazo, done=False):
    """Retorna (texto, classe) para um prazo DD/MM/AAAA."""
    d = parse_date(prazo)
    if not d:
        return None, None
    delta = (d - date.today()).days
    text = 'Hoje' if delta == 0 else 'Amanhã' if delta == 1 else 'Ontem' if delta == -1 else d.strftime('%d/%m' if d.year == date.today().year else '%d/%m/%y')
    cls = None if done else 'overdue' if delta < 0 else 'today' if delta <= 1 else None
    return text, cls


def icon(name, size=Gtk.IconSize.MENU):
    return Gtk.Image.new_from_icon_name(name, size)


def flat_button(icon_name, tooltip, callback, label_text=None):
    b = Gtk.Button()
    b.get_style_context().add_class('icon')
    if label_text:
        box = Gtk.Box(spacing=6)
        box.pack_start(icon(icon_name), False, False, 0)
        box.pack_start(Gtk.Label(label=label_text), False, False, 0)
        b.add(box)
    else:
        b.set_image(icon(icon_name))
    b.set_tooltip_text(tooltip)
    b.connect('clicked', callback)
    return b


def drag_ghost(title, width, css_class, prio=None):
    """Widget exibido sob o cursor durante o arraste (não exige pycairo)."""
    ghost = Gtk.EventBox()
    ctx = ghost.get_style_context(); ctx.add_class(css_class)
    if prio in PRIO:
        ctx.add_class('prio-' + prio)
    inner = Gtk.Box(); inner.set_border_width(10 if css_class == 'kcolumn' else 0)
    text = lbl(title, 'ktitle' if css_class == 'kcard' else 'kcoltitle', wrap=css_class == 'kcard')
    text.set_max_width_chars(30)
    inner.pack_start(text, True, True, 0)
    ghost.add(inner)
    ghost.set_size_request(max(120, width), -1)
    ghost.set_opacity(0.92)
    ghost.show_all()
    return ghost


class KanbanBoard(Gtk.Box):
    """Quadro Kanban. projeto_id=None é o Kanban pessoal."""

    def __init__(self, app, projeto_id=None, on_loaded=None, on_missing=None, compact=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.app, self.projeto_id = app, projeto_id
        self.compact = compact
        self.on_loaded, self.on_missing = on_loaded, on_missing
        self.data = None
        self.dragging = False
        self.pending_reload = False
        self.drag_card_id = None
        self.drag_column_id = None
        self.drop_index = None
        self.placeholder = None
        self.load_generation = 0
        self.show_done = True
        self.selected_card = None
        self.known_cards = None
        self.get_style_context().add_class('kboard')

        bar = Gtk.Box(spacing=6); bar.get_style_context().add_class('ktoolbar')
        self.summary = lbl('', 'subtle')
        if projeto_id is None:
            bar.pack_start(flat_button('go-previous-symbolic', 'Voltar para Quadros', lambda *_: self.app.select_view('boards'), 'Quadros'), False, False, 0)
        self.done_toggle = Gtk.CheckButton(label='Mostrar concluídas')
        self.done_toggle.set_active(True)
        self.done_toggle.connect('toggled', self.toggle_done)
        bar.pack_end(self.done_toggle, False, False, 0)
        bar.pack_end(flat_button('list-add-symbolic', 'Nova coluna', lambda *_: self.add_column(), 'Coluna'), False, False, 0)
        if not compact:
            self.pack_start(bar, False, False, 0)

        self.scroller = Gtk.ScrolledWindow()
        self.scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        self.scroller.set_vexpand(not compact)
        if compact:
            self.scroller.set_size_request(-1, 400)
        self.lane = Gtk.Box(spacing=12 if compact else 14)
        self.lane.set_margin_bottom(10)
        self.scroller.add(self.lane)
        self.pack_start(self.scroller, True, True, 0)
        self.loading_label = lbl('Carregando quadro…', 'subtle')
        self.lane.pack_start(self.loading_label, False, False, 0)

    # ---------- dados ----------
    def args(self, extra=None):
        a = {} if self.projeto_id is None else {'projeto_id': self.projeto_id}
        if extra:
            a.update(extra)
        return a

    def load(self):
        if self.dragging:
            self.pending_reload = True
            return
        self.load_generation += 1
        generation = self.load_generation

        def done(data):
            if generation == self.load_generation:
                self.apply(data)
            return False

        def fail(message):
            if generation != self.load_generation:
                return False
            if 'projeto não encontrado' in message and self.on_missing:
                self.on_missing()
            else:
                self.app.error(message)
            return False
        self.app.invoke('obter_quadro', self.args({'limite_por_coluna': 500}), done, fail)

    def apply(self, data):
        self.data = data
        self.app.board_columns[self.projeto_id] = data['colunas']
        if data.get('projeto'):
            self.app.project_names[data['projeto']['id']] = data['projeto']['nome']
        if self.dragging:
            self.pending_reload = True
            return
        self.render()
        if self.on_loaded:
            self.on_loaded(data)

    def columns(self):
        return self.data['colunas'] if self.data else []

    def column(self, cid):
        return next((c for c in self.columns() if c['id'] == cid), None)

    def toggle_done(self, button):
        self.show_done = button.get_active()
        self.render()

    def visible_cards(self, col):
        query = self.app.search.get_text().strip().casefold()
        cards = col.get('cartoes', [])
        if not self.show_done:
            cards = [c for c in cards if not c.get('concluida')]
        if query:
            cards = [c for c in cards if query in c['titulo'].casefold() or any(query in t.casefold() for t in c.get('tags', []))]
        return cards

    # ---------- renderização ----------
    def render(self):
        if self.data is None:
            return
        focus = self.app.get_focus()
        typing = None
        if isinstance(focus, Gtk.Entry) and getattr(focus, 'kanban_column', None):
            typing = (focus.kanban_column, focus.get_text(), focus.get_position())
        hvalue = self.scroller.get_hadjustment().get_value()
        scrolls = {}
        for child in self.lane.get_children():
            if getattr(child, 'col_id', None) and getattr(child, 'card_scroll', None):
                scrolls[child.col_id] = child.card_scroll.get_vadjustment().get_value()
            self.lane.remove(child)
        self.placeholder = None
        cols = self.columns()
        total = sum(c['total'] for c in cols)
        done = sum(sum(1 for card in c.get('cartoes', []) if card.get('concluida')) for c in cols)
        self.summary.set_text(f'{total} ' + ('cartão' if total == 1 else 'cartões') + f' · {len(cols)} colunas' + (f' · {done} concluído' + ('' if done == 1 else 's') if done else ''))
        current_ids = {card['id'] for c in cols for card in c.get('cartoes', [])}
        fresh = set() if self.known_cards is None else current_ids - self.known_cards
        self.known_cards = current_ids
        restore = None
        for col in cols:
            frame = self.column_widget(col)
            for w in frame.card_widgets:
                if w.card_id in fresh:
                    fade_in(w)
            self.lane.pack_start(frame, False, False, 0)
            if typing and typing[0] == col['id']:
                restore = frame.add_entry
        add = Gtk.Button()
        add.get_style_context().add_class('kaddcol')
        inner = Gtk.Box(spacing=8); inner.pack_start(icon('list-add-symbolic'), False, False, 0); inner.pack_start(Gtk.Label(label='Nova coluna'), False, False, 0)
        add.add(inner); add.set_valign(Gtk.Align.START); add.set_size_request(200, -1)
        add.connect('clicked', lambda *_: self.add_column())
        self.lane.pack_start(add, False, False, 0)
        self.lane.show_all()

        def restore_scroll():
            self.scroller.get_hadjustment().set_value(hvalue)
            for child in self.lane.get_children():
                v = scrolls.get(getattr(child, 'col_id', None))
                if v is not None:
                    child.card_scroll.get_vadjustment().set_value(v)
            return False
        GLib.idle_add(restore_scroll)
        if restore is not None:
            restore.get_parent().set_visible_child_name('entry')
            restore.set_text(typing[1]); restore.grab_focus(); restore.set_position(typing[2])

    def column_widget(self, col):
        frame = Gtk.EventBox()
        frame.col_id = col['id']
        frame.get_style_context().add_class('kcolumn')
        frame.set_size_request(256 if self.compact else 280, -1)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        frame.add(box)

        head = Gtk.EventBox()
        head.set_tooltip_text('Arraste para reordenar a coluna')
        set_cursor(head, 'grab')
        hb = Gtk.Box(spacing=7); hb.get_style_context().add_class('kcolhead')
        head.add(hb)
        hb.pack_start(dot(col.get('cor')), False, False, 0)
        hb.pack_start(lbl(col['titulo'], 'kcoltitle'), True, True, 0)
        if col.get('conclui'):
            mark = icon('emblem-ok-symbolic'); mark.set_tooltip_text('Coluna de conclusão: cartões aqui ficam concluídos'); hb.pack_start(mark, False, False, 0)
        limit = col.get('limite_wip')
        count = lbl(f"{col['total']}/{limit}" if limit else str(col['total']), 'kcount')
        if limit and col['total'] > limit:
            count.get_style_context().add_class('over'); count.set_tooltip_text('Limite de trabalho em andamento excedido')
        count.set_valign(Gtk.Align.CENTER)
        hb.pack_start(count, False, False, 0)
        menu = Gtk.Button(); menu.get_style_context().add_class('icon'); menu.set_image(icon('view-more-symbolic')); menu.set_tooltip_text('Opções da coluna')
        menu.connect('clicked', lambda b, c=col: self.column_menu(b, c))
        hb.pack_start(menu, False, False, 0)
        box.pack_start(head, False, False, 0)

        head.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, [Gtk.TargetEntry.new(COLUMN_TARGET, Gtk.TargetFlags.SAME_APP, 2)], Gdk.DragAction.MOVE)
        head.connect('drag-begin', self.column_drag_begin, frame, col)
        head.connect('drag-data-get', lambda _w, _c, sel, _i, _t, cid=col['id']: sel.set(sel.get_target(), 8, str(cid).encode()))
        head.connect('drag-end', self.column_drag_end, frame)

        cards_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        cards_box.set_border_width(8)
        frame.cards_box = cards_box
        frame.card_widgets = []
        visible = self.visible_cards(col)
        for card in visible:
            w = self.card_widget(card, col)
            frame.card_widgets.append(w)
            cards_box.pack_start(w, False, False, 0)
        if not visible:
            hidden = len(col.get('cartoes', []))
            cards_box.pack_start(lbl('Solte cartões aqui' if not hidden else f'{hidden} oculto(s) pelo filtro', 'kempty', xalign=0.5), False, False, 0)
        scroll = Gtk.ScrolledWindow(); scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_vexpand(True); scroll.add(cards_box)
        frame.card_scroll = scroll
        box.pack_start(scroll, True, True, 0)
        if col.get('ocultos'):
            box.pack_start(lbl(f"+{col['ocultos']} cartões não exibidos", 'kempty', xalign=0.5), False, False, 0)

        stack = Gtk.Stack(); stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE); stack.set_transition_duration(120)
        stack.set_margin_start(8); stack.set_margin_end(8); stack.set_margin_bottom(8)
        open_add = Gtk.Button(); open_add.get_style_context().add_class('kaddbtn')
        inner = Gtk.Box(spacing=8); inner.pack_start(icon('list-add-symbolic'), False, False, 0); inner.pack_start(Gtk.Label(label='Adicionar cartão'), False, False, 0)
        open_add.add(inner)
        add = Gtk.Entry(); add.set_placeholder_text('Título do cartão — Enter para criar'); add.get_style_context().add_class('kadd')
        add.kanban_column = col['id']
        add.connect('activate', self.quick_add, col)
        add.connect('key-press-event', self.add_key, stack)
        add.connect('focus-out-event', lambda e, _ev, st=stack: (not e.get_text().strip() and st.set_visible_child_name('button')) and False)
        stack.add_named(open_add, 'button'); stack.add_named(add, 'entry')
        open_add.connect('clicked', lambda *_: (stack.set_visible_child_name('entry'), add.grab_focus()))
        frame.add_entry = add; frame.add_stack = stack
        box.pack_start(stack, False, False, 0)

        frame.drag_dest_set(Gtk.DestDefaults.MOTION | Gtk.DestDefaults.DROP, [Gtk.TargetEntry.new(CARD_TARGET, Gtk.TargetFlags.SAME_APP, 1), Gtk.TargetEntry.new(COLUMN_TARGET, Gtk.TargetFlags.SAME_APP, 2)], Gdk.DragAction.MOVE)
        frame.connect('drag-motion', self.on_motion, col)
        frame.connect('drag-leave', self.on_leave)
        frame.connect('drag-data-received', self.on_received, col)
        return frame

    def card_widget(self, card, col):
        ev = Gtk.EventBox()
        ev.card_id = card['id']
        ev.set_can_focus(True)
        ctx = ev.get_style_context(); ctx.add_class('kcard')
        if card.get('prioridade') in PRIO:
            ctx.add_class('prio-' + card['prioridade'])
        if card.get('concluida'):
            ctx.add_class('done')
        if self.selected_card == card['id']:
            ctx.add_class('kselected')
        v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        v.set_margin_top(10); v.set_margin_bottom(11); v.set_margin_start(12); v.set_margin_end(12)
        ev.add(v)
        set_cursor(ev, 'pointer')
        if card.get('prioridade') in PRIO:
            name, color = PRIO[card['prioridade']]
            p = Gtk.Label(); p.set_xalign(0); p.set_markup(f'<span foreground="{color}">● {escape(name.upper())}</span>'); p.get_style_context().add_class('prio-chip')
            v.pack_start(p, False, False, 0)
        title = lbl(card['titulo'], 'ktitle', wrap=True)
        title.set_max_width_chars(30)
        v.pack_start(title, False, False, 0)
        meta = Gtk.Box(spacing=8)
        has_meta = False
        text, cls = due_info(card.get('prazo'), card.get('concluida'))
        if text:
            due = Gtk.Box(spacing=3)
            due.pack_start(icon('x-office-calendar-symbolic'), False, False, 0)
            due.pack_start(lbl(text, 'kmeta' + (' ' + cls if cls else '')), False, False, 0)
            due.set_tooltip_text('Prazo: ' + card['prazo'])
            meta.pack_start(due, False, False, 0); has_meta = True
        sub = card.get('subtarefas')
        if sub:
            s = Gtk.Box(spacing=3)
            s.pack_start(icon('checkbox-checked-symbolic'), False, False, 0)
            s.pack_start(lbl(f"{sub['concluidas']}/{sub['total']}", 'kmeta'), False, False, 0)
            s.set_tooltip_text('Subtarefas concluídas')
            meta.pack_start(s, False, False, 0); has_meta = True
        if card.get('lembrete_utc'):
            bell = icon('alarm-symbolic'); bell.set_tooltip_text('Tem lembrete'); meta.pack_start(bell, False, False, 0); has_meta = True
        if has_meta:
            v.pack_start(meta, False, False, 0)
        if card.get('tags'):
            tags = Gtk.Box(spacing=5)
            for tag in card['tags'][:3]:
                t = self.app.tag_widget(tag); t.set_halign(Gtk.Align.START); tags.pack_start(t, False, False, 0)
            if len(card['tags']) > 3:
                tags.pack_start(lbl(f"+{len(card['tags']) - 3}", 'kmeta'), False, False, 0)
            v.pack_start(tags, False, False, 0)

        ev.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, [Gtk.TargetEntry.new(CARD_TARGET, Gtk.TargetFlags.SAME_APP, 1)], Gdk.DragAction.MOVE)
        ev.connect('button-press-event', self.card_press, card, col)
        ev.connect('button-release-event', self.card_release, card)
        ev.connect('key-press-event', self.card_key, card)
        ev.connect('drag-begin', self.card_drag_begin, card)
        ev.connect('drag-data-get', lambda _w, _c, sel, _i, _t, cid=card['id']: sel.set(sel.get_target(), 8, str(cid).encode()))
        ev.connect('drag-end', self.card_drag_end)
        return ev

    # ---------- cartões: clique, menu e teclado ----------
    def card_press(self, widget, event, card, col):
        self._press = (event.x, event.y)
        self._dragged = False
        if event.button == 3:
            self.card_menu(event, card, col)
            return True
        if event.type == Gdk.EventType._2BUTTON_PRESS:
            self.app.quick_preview(self.as_item(card))
            return True
        return False

    def card_release(self, widget, event, card):
        if event.button == 1 and not getattr(self, '_dragged', False):
            widget.grab_focus()
            self.select_card(card)
        return False

    def card_key(self, widget, event, card):
        if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.select_card(card); return True
        if event.keyval == Gdk.KEY_Delete:
            self.delete_card(card); return True
        return False

    def as_item(self, card):
        item = dict(self.app.items.get(card['id'], {}))
        item.update({'id': card['id'], 'titulo': card['titulo'], 'prazo': card.get('prazo'), 'tipo': 'atividade'})
        return item

    def select_card(self, card):
        self.selected_card = card['id']
        for frame in self.lane.get_children():
            for w in getattr(frame, 'card_widgets', []):
                ctx = w.get_style_context()
                (ctx.add_class if w.card_id == card['id'] else ctx.remove_class)('kselected')
        self.app.show_detail(self.as_item(card))

    def card_menu(self, event, card, col):
        menu = Gtk.Menu()

        def item(text, callback, sensitive=True):
            mi = Gtk.MenuItem(label=text); mi.set_sensitive(sensitive); mi.connect('activate', lambda *_: callback()); menu.append(mi); return mi
        item('Abrir detalhes', lambda: self.select_card(card))
        item('Prévia ampliada', lambda: self.app.quick_preview(self.as_item(card)))
        move = Gtk.MenuItem(label='Mover para'); sub = Gtk.Menu(); move.set_submenu(sub); menu.append(move)
        for c in self.columns():
            mi = Gtk.MenuItem(label=c['titulo']); mi.set_sensitive(c['id'] != col['id'])
            mi.connect('activate', lambda _m, cid=c['id']: self.move_card(card['id'], cid, None))
            sub.append(mi)
        prio = Gtk.MenuItem(label='Prioridade'); psub = Gtk.Menu(); prio.set_submenu(psub); menu.append(prio)
        for key, name, _color in PRIORITIES + [(None, 'Sem prioridade', None)]:
            mi = Gtk.CheckMenuItem(label=name); mi.set_draw_as_radio(True); mi.set_active(card.get('prioridade') == key)
            mi.connect('activate', lambda m, k=key: m.get_active() and self.update_card(card['id'], {'prioridade': k}))
            psub.append(mi)
        menu.append(Gtk.SeparatorMenuItem())
        item('Reabrir' if card.get('concluida') else 'Marcar como concluída', lambda: self.update_card(card['id'], {'concluida': not card.get('concluida')}))
        item('Adicionar subtarefa…', lambda: self.add_subtask(card))
        menu.append(Gtk.SeparatorMenuItem())
        item('Tirar do quadro', lambda: self.move_card(card['id'], None, None))
        item('Excluir tarefa…', lambda: self.delete_card(card))
        menu.show_all(); menu.popup_at_pointer(event)

    def add_subtask(self, card):
        title = ask_text(self.app, 'Nova subtarefa', 'Título', subtitle=f'Dentro de “{card["titulo"]}”.', action='Criar subtarefa')
        if title:
            self.app.invoke('criar_item', {'tipo': 'atividade', 'titulo': title, 'pai_id': card['id']}, lambda _r: self.after_change())

    def update_card(self, card_id, args):
        payload = dict(args); payload['id'] = card_id
        self.app.invoke('atualizar_item', payload, lambda r: self.after_change(r), self.fail_reload)

    def delete_card(self, card):
        if confirm(self.app, 'Excluir tarefa?', f'“{card["titulo"]}” e suas subtarefas serão excluídas permanentemente.'):
            self.app.invoke('excluir_item', {'id': card['id'], 'confirmar': True}, lambda _r: self.after_change(removed=card['id']), self.fail_reload)

    def after_change(self, item=None, removed=None):
        if item and isinstance(item, dict) and 'id' in item:
            self.app.items[item['id']] = {**self.app.items.get(item['id'], {}), **item}
        if removed:
            self.app.items.pop(removed, None)
            if self.app.detail_id == removed:
                self.app.close_detail()
        self.load()
        self.app.schedule_refresh(items_only=True)
        return False

    def fail_reload(self, message):
        self.app.error(message)
        self.load()
        return False

    def add_key(self, entry_widget, event, stack):
        if event.keyval == Gdk.KEY_Escape:
            entry_widget.set_text(''); stack.set_visible_child_name('button'); return True
        return False

    def quick_add(self, entry, col):
        title = entry.get_text().strip()
        if not title:
            return
        entry.set_sensitive(False)

        def done(item):
            entry.set_sensitive(True); entry.set_text(''); entry.grab_focus()
            self.after_change(item)
            return False

        def fail(message):
            entry.set_sensitive(True); self.app.error(message); return False
        self.app.invoke('criar_item', {'tipo': 'atividade', 'titulo': title, 'coluna_id': col['id']}, done, fail)

    # ---------- colunas ----------
    def add_column(self, at=None):
        title = ask_text(self.app, 'Nova coluna', 'Nome da coluna', subtitle='Ela aparece no quadro na hora, para você e para a IA.', action='Criar coluna', placeholder='Ex.: Em teste')
        if not title:
            return
        args = self.args({'acao': 'criar', 'titulo': title})
        if at is not None:
            args['posicao'] = at
        self.app.invoke('gerenciar_coluna', args, lambda _r: self.load(), self.fail_reload)

    def update_column(self, col, args):
        payload = {'acao': 'atualizar', 'id': col['id']}; payload.update(args)
        self.app.invoke('gerenciar_coluna', payload, lambda _r: self.after_change(), self.fail_reload)

    def column_menu(self, button, col):
        menu = Gtk.Menu()
        cols = self.columns(); index = next(i for i, c in enumerate(cols) if c['id'] == col['id'])

        def item(text, callback, sensitive=True, parent=menu):
            mi = Gtk.MenuItem(label=text); mi.set_sensitive(sensitive); mi.connect('activate', lambda *_: callback()); parent.append(mi); return mi
        item('Renomear…', lambda: self.rename_column(col))
        color = Gtk.MenuItem(label='Cor'); csub = Gtk.Menu(); color.set_submenu(csub); menu.append(color)
        for name, value in PALETTE:
            mi = Gtk.MenuItem(); row = Gtk.Box(spacing=8); row.pack_start(dot(value), False, False, 0); row.pack_start(Gtk.Label(label=name), False, False, 0); mi.add(row)
            mi.connect('activate', lambda _m, v=value: self.update_column(col, {'cor': v})); csub.append(mi)
        item('Limite de cartões (WIP)…', lambda: self.wip_dialog(col))
        done = Gtk.CheckMenuItem(label='Coluna de conclusão'); done.set_active(bool(col.get('conclui')))
        done.connect('toggled', lambda m: self.update_column(col, {'conclui': m.get_active()})); menu.append(done)
        menu.append(Gtk.SeparatorMenuItem())
        item('Mover para a esquerda', lambda: self.reorder_column(col['id'], index - 1), index > 0)
        item('Mover para a direita', lambda: self.reorder_column(col['id'], index + 1), index < len(cols) - 1)
        item('Nova coluna à direita…', lambda: self.add_column(index + 1))
        menu.append(Gtk.SeparatorMenuItem())
        item('Excluir coluna…', lambda: self.delete_column(col), len(cols) > 1)
        menu.show_all(); menu.popup_at_widget(button, Gdk.Gravity.SOUTH_EAST, Gdk.Gravity.NORTH_EAST, None)

    def rename_column(self, col):
        title = ask_text(self.app, 'Renomear coluna', 'Nome da coluna', col['titulo'], action='Renomear')
        if title and title != col['titulo']:
            self.update_column(col, {'titulo': title})

    def wip_dialog(self, col):
        d = Modal(self.app, 'Limite de cartões', f'Coluna “{col["titulo"]}”. O contador fica vermelho quando o limite é ultrapassado; nada é bloqueado.', width=440)
        spin = Gtk.SpinButton.new_with_range(0, 999, 1); spin.set_value(col.get('limite_wip') or 0); spin.set_activates_default(True); spin.set_halign(Gtk.Align.START); spin.set_width_chars(6)
        d.field('Máximo de cartões (WIP)', spin, '0 desativa o limite.')
        d.add_action('Cancelar', Gtk.ResponseType.CANCEL); d.add_action('Salvar limite', Gtk.ResponseType.OK, 'primary')
        answer = d.run_modal(spin); value = spin.get_value_as_int(); d.destroy()
        if answer == Gtk.ResponseType.OK:
            self.update_column(col, {'limite_wip': value or None})

    def delete_column(self, col):
        others = [c for c in self.columns() if c['id'] != col['id']]
        total = col['total']
        d = Modal(self.app, f'Excluir a coluna “{col["titulo"]}”?', ('Ela tem ' + (f'{total} cartão. ' if total == 1 else f'{total} cartões. ') + 'As tarefas nunca são apagadas por aqui; escolha para onde vão.') if total else 'A coluna está vazia.', width=480, icon_name='dialog-warning-symbolic')
        getter = lambda: None
        if total:
            options = [(str(c['id']), f'Mover para “{c["titulo"]}”', 'Cartões vão para o fim desta coluna' + (' e ficam concluídos.' if c.get('conclui') else '.')) for c in others]
            options.append(('none', 'Tirar do quadro', 'As tarefas continuam na lista, sem coluna.'))
            box, getter = option_list(options, options[0][0])
            scroll = Gtk.ScrolledWindow(); scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC); scroll.set_propagate_natural_height(True); scroll.set_max_content_height(320); scroll.add(box)
            d.field('Destino dos cartões', scroll)
        else:
            d.body.set_margin_top(4); d.body.set_margin_bottom(14)
        d.add_action('Cancelar', Gtk.ResponseType.CANCEL); d.add_action('Excluir coluna', Gtk.ResponseType.OK, 'danger-solid')
        answer = d.run_modal(); target = getter(); d.destroy()
        if answer != Gtk.ResponseType.OK:
            return
        args = {'acao': 'excluir', 'id': col['id']}
        if total and target and target != 'none':
            args['mover_cartoes_para'] = int(target)
        self.app.invoke('gerenciar_coluna', args, lambda _r: self.after_change(), self.fail_reload)

    def reorder_column(self, col_id, new_index):
        ids = [c['id'] for c in self.columns() if c['id'] != col_id]
        new_index = max(0, min(new_index, len(ids)))
        ids.insert(new_index, col_id)
        by_id = {c['id']: c for c in self.columns()}
        self.data['colunas'] = [by_id[i] for i in ids]
        self.render()
        self.app.invoke('gerenciar_coluna', self.args({'acao': 'reordenar', 'ordem': ids}), lambda _r: self.load(), self.fail_reload)

    # ---------- arrastar e soltar ----------
    def card_drag_begin(self, widget, context, card):
        self.dragging = True; self._dragged = True
        self.drag_card_id = card['id']
        x, y = getattr(self, '_press', (12, 12))
        self._ghost = drag_ghost(card['titulo'], widget.get_allocated_width(), 'kcard', card.get('prioridade'))
        Gtk.drag_set_icon_widget(context, self._ghost, int(x), int(y))
        widget.set_opacity(0.35)

    def card_drag_end(self, widget, _context):
        widget.set_opacity(1)
        self.finish_drag()

    def column_drag_begin(self, head, context, frame, col):
        self.dragging = True
        self.drag_column_id = col['id']
        self._ghost = drag_ghost(col['titulo'], frame.get_allocated_width(), 'kcolumn')
        Gtk.drag_set_icon_widget(context, self._ghost, 40, 20)
        frame.get_style_context().add_class('kdragging')

    def column_drag_end(self, _head, _context, frame):
        frame.get_style_context().remove_class('kdragging')
        self.finish_drag()

    def finish_drag(self):
        self._ghost = None
        other = getattr(self.app, 'active_drop_board', None)
        if other is not None and other is not self:
            other.clear_indicators()
        self.app.active_drop_board = None
        self.dragging = False
        self.drag_card_id = None
        self.drag_column_id = None
        self.clear_indicators()
        if self.pending_reload:
            self.pending_reload = False
            self.load()

    def clear_indicators(self):
        if self.placeholder is not None:
            parent = self.placeholder.get_parent()
            if parent:
                parent.remove(self.placeholder)
            self.placeholder = None
        for frame in self.lane.get_children():
            ctx = frame.get_style_context()
            ctx.remove_class('kdrop-left'); ctx.remove_class('kdrop-right')

    def target_name(self, widget, context):
        atom = widget.drag_dest_find_target(context, None)
        return atom.name() if atom else None

    def autoscroll(self, frame, x, y):
        sx, _sy = frame.translate_coordinates(self.scroller, x, y)
        width = self.scroller.get_allocated_width()
        adj = self.scroller.get_hadjustment()
        if sx < 70:
            adj.set_value(adj.get_value() - 18)
        elif sx > width - 70:
            adj.set_value(adj.get_value() + 18)
        scroll = frame.card_scroll
        _cx, cy = frame.translate_coordinates(scroll, x, y)
        vadj = scroll.get_vadjustment(); height = scroll.get_allocated_height()
        if 0 <= cy < 50:
            vadj.set_value(vadj.get_value() - 14)
        elif height - 50 < cy <= height:
            vadj.set_value(vadj.get_value() + 14)

    def card_index(self, frame, x, y):
        """Índice visível (sem o cartão arrastado) para o ponto y."""
        _bx, by = frame.translate_coordinates(frame.cards_box, x, y)
        ph = self.placeholder if self.placeholder is not None and self.placeholder.get_parent() is frame.cards_box else None
        shift = 0
        index = 0
        for child in frame.cards_box.get_children():
            if child is ph:
                shift = ph.get_allocated_height() + frame.cards_box.get_spacing()
                continue
            if getattr(child, 'card_id', None) is None or child.card_id == self.drag_card_id:
                continue
            a = child.get_allocation()
            if a.y - shift + a.height / 2 < by:
                index += 1
            else:
                break
        return index

    def show_placeholder(self, frame, index):
        cards = [w for w in frame.card_widgets if w.card_id != self.drag_card_id]
        if self.placeholder is not None and self.placeholder.get_parent() is frame.cards_box and getattr(self.placeholder, 'index', None) == index:
            return
        self.clear_indicators()
        other = getattr(self.app, 'active_drop_board', None)
        if other is not None and other is not self:
            other.clear_indicators()
        self.app.active_drop_board = self
        ph = Gtk.Box(); ph.get_style_context().add_class('kplaceholder'); ph.index = index
        height = 46
        if self.drag_card_id is not None:
            for f in self.lane.get_children():
                for w in getattr(f, 'card_widgets', []):
                    if w.card_id == self.drag_card_id:
                        height = max(40, w.get_allocated_height())
        ph.set_size_request(-1, height)
        children = frame.cards_box.get_children()
        position = children.index(cards[index]) if index < len(cards) else len(children)
        frame.cards_box.pack_start(ph, False, False, 0)
        frame.cards_box.reorder_child(ph, position)
        ph.show()
        self.placeholder = ph

    def on_motion(self, frame, context, x, y, _time, col):
        target = self.target_name(frame, context)
        self.autoscroll(frame, x, y)
        if target == CARD_TARGET:
            index = self.card_index(frame, x, y)
            self.drop_index = index
            self.show_placeholder(frame, index)
        elif target == COLUMN_TARGET:
            self.clear_indicators()
            if self.drag_column_id != col['id']:
                left = x < frame.get_allocated_width() / 2
                frame.get_style_context().add_class('kdrop-left' if left else 'kdrop-right')
        return False

    def on_leave(self, frame, _context, _time):
        ctx = frame.get_style_context(); ctx.remove_class('kdrop-left'); ctx.remove_class('kdrop-right')
        return False

    def on_received(self, frame, context, x, y, selection, _info, _time, col):
        target = selection.get_target().name()
        try:
            dragged = int(selection.get_data().decode())
        except (ValueError, AttributeError):
            return
        if target == COLUMN_TARGET:
            if dragged != col['id']:
                ids = [c['id'] for c in self.columns() if c['id'] != dragged]
                at = ids.index(col['id']) + (0 if x < frame.get_allocated_width() / 2 else 1)
                GLib.idle_add(self.reorder_column, dragged, at)
            return
        visible_index = self.card_index(frame, x, y)
        self.clear_indicators()
        visible = [c['id'] for c in self.visible_cards(col) if c['id'] != dragged]
        full = [c['id'] for c in col.get('cartoes', []) if c['id'] != dragged]
        if visible_index < len(visible):
            server_index = full.index(visible[visible_index])
        elif visible:
            server_index = full.index(visible[-1]) + 1
        else:
            server_index = len(full)
        GLib.idle_add(self.move_card, dragged, col['id'], server_index)

    def move_card(self, card_id, col_id, index):
        """Atualização otimista local + mover_cartoes no servidor."""
        card = None; source = None
        for c in self.columns():
            for k in c.get('cartoes', []):
                if k['id'] == card_id:
                    card, source = k, c
        if card is not None and source is not None:
            if col_id == source['id'] and index is not None and [k['id'] for k in source['cartoes']].index(card_id) == index:
                return False  # soltou no mesmo lugar
            was_done_column = bool(source.get('conclui'))
            source['cartoes'] = [k for k in source['cartoes'] if k['id'] != card_id]
            source['total'] -= 1
            dest = self.column(col_id) if col_id else None
            if dest is not None:
                if dest['id'] != source['id']:
                    card['concluida'] = bool(dest.get('conclui'))
                pos = len(dest['cartoes']) if index is None else max(0, min(index, len(dest['cartoes'])))
                dest['cartoes'].insert(pos, card)
                dest['total'] += 1
                limit = dest.get('limite_wip')
                if limit and dest['total'] > limit and dest['id'] != source['id']:
                    self.app.flash(f'Limite de {limit} cartões em “{dest["titulo"]}” excedido.')
            self.render()
        movement = {'id': card_id, 'coluna_id': col_id}
        if index is not None:
            movement['posicao'] = index

        def done(result):
            for item in result.get('movidos', []):
                self.app.items[item['id']] = {**self.app.items.get(item['id'], {}), **item}
            self.load()
            self.app.schedule_refresh(items_only=card is not None)
            return False
        self.app.invoke('mover_cartoes', {'movimentos': [movement]}, done, self.fail_reload)
        target = self.column(col_id) if col_id else None
        if card is not None and target is not None and target.get('conclui') and not was_done_column:
            cards_left = sum(1 for c in self.columns() for k in c.get('cartoes', []) if not k.get('concluida'))
            self.app.play_sound('milestone' if self.projeto_id and cards_left == 0 else 'complete')
        elif target is not None or card is None:
            self.app.play_sound('drop')
        return False


class ProjectsView(Gtk.Box):
    """Aba Projetos: grade de projetos com progresso e quadro de cada projeto."""

    def __init__(self, app):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.app = app
        self.projects = []
        self.current = None
        self.board = None
        self.filter = 'ativos'
        self.stack = Gtk.Stack(); self.stack.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT_RIGHT); self.stack.set_transition_duration(180)
        self.pack_start(self.stack, True, True, 0)

        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        bar = Gtk.Box(spacing=8); bar.get_style_context().add_class('ktoolbar')
        self.summary = lbl('', 'subtle'); bar.pack_start(self.summary, True, True, 0)
        self.filter_combo = Gtk.ComboBoxText()
        for key, text in [('ativos', 'Em andamento'), ('todos', 'Todos'), ('arquivado', 'Arquivados')]:
            self.filter_combo.append(key, text)
        self.filter_combo.set_active_id('ativos'); self.filter_combo.connect('changed', self.change_filter)
        bar.pack_end(self.filter_combo, False, False, 0)
        bar.pack_end(flat_button('list-add-symbolic', 'Novo projeto', lambda *_: self.edit_project(None), 'Novo projeto'), False, False, 0)
        page.pack_start(bar, False, False, 0)
        scroll = Gtk.ScrolledWindow(); scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC); scroll.set_vexpand(True)
        self.flow = Gtk.FlowBox(); self.flow.set_selection_mode(Gtk.SelectionMode.NONE); self.flow.set_homogeneous(True)
        self.flow.set_min_children_per_line(1); self.flow.set_max_children_per_line(4); self.flow.set_row_spacing(12); self.flow.set_column_spacing(12); self.flow.set_valign(Gtk.Align.START)
        scroll.add(self.flow); page.pack_start(scroll, True, True, 0)
        self.stack.add_named(page, 'list')

        self.board_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        header = Gtk.Box(spacing=10); header.get_style_context().add_class('projheader')
        header.pack_start(flat_button('go-previous-symbolic', 'Voltar para projetos', lambda *_: self.show_list(), 'Projetos'), False, False, 0)
        self.board_status = Gtk.Box(); header.pack_start(self.board_status, False, False, 0)
        self.board_progress = Gtk.ProgressBar(); self.board_progress.set_valign(Gtk.Align.CENTER); self.board_progress.set_size_request(160, -1)
        header.pack_start(self.board_progress, False, False, 0)
        self.board_stats = lbl('', 'subtle'); header.pack_start(self.board_stats, True, True, 0)
        header.pack_end(flat_button('document-edit-symbolic', 'Editar projeto', lambda *_: self.current and self.edit_project(self.current), 'Editar'), False, False, 0)
        self.board_page.pack_start(header, False, False, 0)
        self.board_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL); self.board_page.pack_start(self.board_holder, True, True, 0)
        self.stack.add_named(self.board_page, 'board')

    def showing_board(self):
        return self.stack.get_visible_child_name() == 'board' and self.board is not None

    def heading(self):
        if self.showing_board() and self.current:
            return ((self.current.get('emoji') or '') + '  ' + self.current['nome']).strip()
        return 'Projetos'

    def change_filter(self, combo):
        self.filter = combo.get_active_id(); self.load()

    def refresh(self):
        if self.showing_board():
            self.board.load()
        self.load()

    def load(self):
        args = {'detalhes': True}
        if self.filter == 'todos':
            args['incluir_arquivados'] = True
        elif self.filter == 'arquivado':
            args['status'] = 'arquivado'

        def done(data):
            self.projects = data['projetos']
            for p in self.projects:
                self.app.project_names[p['id']] = p['nome']
            self.app.projects_cache = self.projects if self.filter == 'ativos' else self.app.projects_cache
            if self.current:
                self.current = next((p for p in self.projects if p['id'] == self.current['id']), self.current)
            self.render()
            return False
        self.app.invoke('listar_projetos', args, done)

    def render(self):
        for child in self.flow.get_children():
            self.flow.remove(child)
        query = self.app.search.get_text().strip().casefold()
        items = [p for p in self.projects if not query or query in p['nome'].casefold() or query in (p.get('descricao') or '').casefold()]
        total = len(items)
        self.summary.set_text('')
        for p in items:
            self.flow.add(self.project_card(p))
        if not items:
            empty = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10); empty.set_margin_top(40)
            empty.pack_start(lbl('Nenhum projeto aqui ainda.', 'subtle', xalign=0.5), False, False, 0)
            b = Gtk.Button(label='Criar primeiro projeto'); b.get_style_context().add_class('selected'); b.set_halign(Gtk.Align.CENTER)
            b.connect('clicked', lambda *_: self.edit_project(None)); empty.pack_start(b, False, False, 0)
            self.flow.add(empty)
        self.flow.show_all()
        if self.app.view == 'projects':
            self.app.heading.set_text(self.heading())

    def project_card(self, p):
        ev = Gtk.EventBox(); ev.get_style_context().add_class('projcard'); ev.set_size_request(250, 150)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL); ev.add(outer)
        stripe = Gtk.Box(); stripe.set_size_request(-1, 5)
        provider = Gtk.CssProvider(); provider.load_from_data(('box { background: ' + safe_color(p.get('cor'), '#596b9b') + '; border-radius: 10px 10px 0 0; }').encode())
        stripe.get_style_context().add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        outer.pack_start(stripe, False, False, 0)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10); body.get_style_context().add_class('projbody')
        body.set_margin_top(14); body.set_margin_bottom(16); body.set_margin_start(18); body.set_margin_end(18)
        outer.pack_start(body, True, True, 0)
        set_cursor(ev, 'pointer')
        top = Gtk.Box(spacing=8)
        top.pack_start(lbl(((p.get('emoji') or '') + '  ' + p['nome']).strip(), 'projname'), True, True, 0)
        name, color = STATUS_MAP.get(p['status'], (p['status'], '#536c7d'))
        top.pack_end(chip(name, color), False, False, 0)
        body.pack_start(top, False, False, 0)
        desc = (p.get('descricao') or '').strip().splitlines()
        first = next((re.sub(r'^[#>*\-\s]+', '', line) for line in desc if line.strip()), '')
        d = lbl(first or 'Sem descrição', 'subtle'); d.set_max_width_chars(36); body.pack_start(d, False, False, 0)
        bar = Gtk.ProgressBar(); bar.set_fraction(0); body.pack_start(bar, False, False, 0)
        GLib.idle_add(lambda b=bar, f=p.get('progresso', 0) / 100: (animate_fraction(b, f), False)[1])
        stats = Gtk.Box(spacing=10)
        stats.pack_start(lbl(f"{p['progresso']}% · {p['concluidos']}/{p['total']} cartões", 'subtle'), False, False, 0)
        if p.get('atrasados'):
            stats.pack_start(lbl(f"{p['atrasados']} atrasado(s)", 'kmeta overdue'), False, False, 0)
        text, cls = due_info(p.get('prazo'))
        if text:
            stats.pack_end(lbl('Prazo ' + text, 'kmeta' + (' ' + cls if cls else '')), False, False, 0)
        body.pack_start(stats, False, False, 0)
        ev.connect('button-press-event', self.card_press, p)
        ev.set_tooltip_text('Clique para abrir o quadro; botão direito para opções')
        return ev

    def card_press(self, _widget, event, p):
        if event.button == 3:
            menu = Gtk.Menu()
            for text, cb in [('Abrir quadro', lambda: self.open_project(p)), ('Editar…', lambda: self.edit_project(p))]:
                mi = Gtk.MenuItem(label=text); mi.connect('activate', lambda _m, c=cb: c()); menu.append(mi)
            st = Gtk.MenuItem(label='Status'); sub = Gtk.Menu(); st.set_submenu(sub); menu.append(st)
            for key, name, _c in STATUS:
                mi = Gtk.CheckMenuItem(label=name); mi.set_draw_as_radio(True); mi.set_active(p['status'] == key)
                mi.connect('activate', lambda m, k=key: m.get_active() and self.save({'acao': 'atualizar', 'id': p['id'], 'status': k}))
                sub.append(mi)
            menu.append(Gtk.SeparatorMenuItem())
            mi = Gtk.MenuItem(label='Excluir projeto…'); mi.connect('activate', lambda *_: self.delete_project(p)); menu.append(mi)
            menu.show_all(); menu.popup_at_pointer(event)
            return True
        if event.button == 1:
            self.open_project(p)
            return True
        return False

    def open_project(self, p):
        self.current = p
        for child in self.board_holder.get_children():
            self.board_holder.remove(child)
        self.board = KanbanBoard(self.app, p['id'], on_loaded=self.board_loaded, on_missing=self.project_missing)
        self.board_holder.pack_start(self.board, True, True, 0)
        self.board_page.show_all()
        self.update_header(p)
        self.stack.set_visible_child_name('board')
        if self.app.view == 'projects':
            self.app.heading.set_text(self.heading())
        self.board.load()

    def project_missing(self):
        self.app.flash('O projeto foi excluído.')
        self.show_list()

    def board_loaded(self, data):
        if data.get('projeto'):
            self.current = {**(self.current or {}), **data['projeto']}
            self.update_header(self.current)
            if self.app.view == 'projects':
                self.app.heading.set_text(self.heading())

    def update_header(self, p):
        for child in self.board_status.get_children():
            self.board_status.remove(child)
        name, color = STATUS_MAP.get(p.get('status'), ('', '#536c7d'))
        if name:
            self.board_status.pack_start(chip(name, color), False, False, 0)
        animate_fraction(self.board_progress, (p.get('progresso') or 0) / 100)
        parts = [f"{p.get('progresso', 0)}% concluído", f"{p.get('concluidos', 0)}/{p.get('total', 0)} cartões"]
        if p.get('atrasados'):
            parts.append(f"{p['atrasados']} atrasado(s)")
        if p.get('prazo'):
            parts.append('prazo ' + p['prazo'])
        self.board_stats.set_text(' · '.join(parts))
        self.board_status.show_all()

    def show_list(self):
        self.stack.set_visible_child_name('list')
        self.current = None
        self.board = None
        for child in self.board_holder.get_children():
            self.board_holder.remove(child)
        if self.app.view == 'projects':
            self.app.heading.set_text('Projetos')
        self.load()

    def save(self, args, after=None):
        def done(result):
            if after:
                after(result)
            self.refresh()
            return False
        self.app.invoke('gerenciar_projeto', args, done)

    def delete_project(self, p):
        n = p.get('total', 0)
        also = Gtk.CheckButton(label='Excluir também a tarefa do projeto' if n == 1 else f'Excluir também as {n} tarefas do projeto')
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL); box.get_style_context().add_class('option-card'); box.pack_start(also, False, False, 0)
        if not confirm(self.app, f'Excluir o projeto “{p["nome"]}”?', 'O quadro e as colunas serão removidos. Sem a opção abaixo, as tarefas continuam existindo, fora do quadro.', 'Excluir projeto', extra=box if p.get('total') else None):
            return
        remove = also.get_active()

        def after(_r):
            if self.current and self.current['id'] == p['id']:
                self.show_list()
            self.app.schedule_refresh(items_only=True)
        self.save({'acao': 'excluir', 'id': p['id'], 'confirmar': True, 'excluir_tarefas': remove}, after)

    def edit_project(self, p):
        editing = p is not None
        p = p or {}
        d = Modal(self.app, 'Editar projeto' if editing else 'Novo projeto', 'Ajuste nome, aparência, status e prazo.' if editing else 'Cada projeto ganha um quadro Kanban próprio, com colunas Backlog, A fazer, Em andamento, Em revisão e Concluído.', width=620)
        # Nome + emoji
        row = Gtk.Box(spacing=10)
        emoji = entry(p.get('emoji') or '', '🚀'); emoji.set_width_chars(3); emoji.set_max_width_chars(4); emoji.set_alignment(0.5)
        emoji.set_tooltip_text('Emoji do projeto')
        pick = Gtk.Button(); pick.get_style_context().add_class('btn'); pick.set_image(icon('face-smile-symbolic')); pick.set_tooltip_text('Escolher emoji')
        pick.connect('clicked', lambda *_: (emoji.grab_focus(), emoji.emit('insert-emoji')))
        name = entry(p.get('nome', ''), 'Ex.: Lançamento do site')
        row.pack_start(emoji, False, False, 0); row.pack_start(pick, False, False, 0); row.pack_start(name, True, True, 0)
        d.field('Nome do projeto', row)
        # Cor
        colors = Gtk.Box(spacing=10); chosen = {'cor': safe_color(p.get('cor'), PALETTE[0][1])}; swatches = []

        def choose(_b, value):
            chosen['cor'] = value
            for sw, v in swatches:
                (sw.get_style_context().add_class if v == value else sw.get_style_context().remove_class)('active')
        for title, value in PALETTE:
            sw = Gtk.Button(); sw.get_style_context().add_class('swatch'); sw.set_tooltip_text(title); sw.set_size_request(28, 28)
            provider = Gtk.CssProvider(); provider.load_from_data(('.swatch { background: ' + value + '; }').encode())
            sw.get_style_context().add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
            sw.connect('clicked', choose, value); colors.pack_start(sw, False, False, 0); swatches.append((sw, value))
        choose(None, chosen['cor'])
        d.field('Cor', colors)
        # Status + prazo lado a lado
        pair = Gtk.Box(spacing=16); pair.set_homogeneous(True)
        status = Gtk.ComboBoxText()
        for key, text, _c in STATUS:
            status.append(key, text)
        status.set_active_id(p.get('status', 'ativo'))
        due = entry(p.get('prazo') or '', 'DD/MM/AAAA')
        d.field('Status', status, parent=pair)
        d.field('Prazo', self.app.date_row(due, False), parent=pair)
        d.body.pack_start(pair, False, False, 0)
        # Descrição
        view, scroll = text_area(p.get('descricao') or '', 170)
        d.field('Descrição', scroll, 'Markdown: títulos, listas e links. A IA lê este texto para entender o projeto.', expand=True)
        error = lbl('', 'kmeta overdue'); error.set_no_show_all(True); d.body.pack_start(error, False, False, 0)
        if editing:
            d.add_action('Excluir projeto', Gtk.ResponseType.REJECT, 'danger', left=True)
        d.add_action('Cancelar', Gtk.ResponseType.CANCEL)
        ok = d.add_action('Salvar' if editing else 'Criar projeto', Gtk.ResponseType.OK, 'primary')
        ok.set_sensitive(bool(name.get_text().strip()))
        name.connect('changed', lambda w: ok.set_sensitive(bool(w.get_text().strip())))
        while True:
            answer = d.run_modal(name)
            if answer == Gtk.ResponseType.REJECT:
                d.destroy(); self.delete_project(p); return
            if answer != Gtk.ResponseType.OK:
                d.destroy(); return
            title = name.get_text().strip(); prazo = due.get_text().strip()
            if prazo and not parse_date(prazo):
                error.set_text('Prazo inválido: use DD/MM/AAAA.'); error.show(); due.grab_focus(); continue
            break
        args = {'acao': 'atualizar' if editing else 'criar', 'nome': title, 'emoji': emoji.get_text().strip() or None, 'cor': chosen['cor'], 'status': status.get_active_id(), 'prazo': prazo or None, 'descricao': buffer_text(view).strip() or None}
        if editing:
            args['id'] = p['id']
        d.destroy()

        def after(result):
            if not editing and result.get('projeto'):
                self.open_project(result['projeto'])
            elif editing and self.current and self.current['id'] == p['id']:
                self.current.update(result.get('projeto', {}))
                self.update_header(self.current)
                self.app.heading.set_text(self.heading())
        self.save(args, after)


class StackedBoards(Gtk.Box):
    """Todos os quadros (pessoal + projetos) empilhados na mesma página, sem paginação."""

    def __init__(self, app):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.app = app
        self.sections = {}
        self.order = []
        self.filter = 'ativos'
        bar = Gtk.Box(spacing=8); bar.get_style_context().add_class('ktoolbar')
        self.summary = lbl('', 'subtle')
        self.filter_combo = Gtk.ComboBoxText()
        for key, text in [('ativos', 'Projetos em andamento'), ('todos', 'Todos os projetos')]:
            self.filter_combo.append(key, text)
        self.filter_combo.set_active_id('ativos'); self.filter_combo.connect('changed', lambda c: (setattr(self, 'filter', c.get_active_id()), self.load()))
        bar.pack_end(self.filter_combo, False, False, 0)
        self.fold = Gtk.Button(); self.fold.get_style_context().add_class('icon')
        self.fold_box = Gtk.Box(spacing=6); self.fold_icon = icon('pan-end-symbolic'); self.fold_label = Gtk.Label(label='Recolher tudo')
        self.fold_box.pack_start(self.fold_icon, False, False, 0); self.fold_box.pack_start(self.fold_label, False, False, 0); self.fold.add(self.fold_box)
        self.fold.connect('clicked', lambda *_: self.set_all(not self.any_open()))
        bar.pack_start(flat_button('list-add-symbolic', 'Novo projeto', lambda *_: self.app.projects.edit_project(None), 'Novo projeto'), False, False, 0)
        bar.pack_end(self.fold, False, False, 0)
        self.pack_start(bar, False, False, 0)
        self.scroll = Gtk.ScrolledWindow(); self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC); self.scroll.set_vexpand(True)
        self.column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16); self.column.set_margin_bottom(24)
        self.scroll.add(self.column)
        self.pack_start(self.scroll, True, True, 0)

    def collapsed(self):
        return set(self.app.prefs.get('collapsed_boards', []))

    def save_collapsed(self, key, closed):
        current = self.collapsed()
        (current.add if closed else current.discard)(key)
        self.app.prefs['collapsed_boards'] = sorted(current); self.app.save_prefs()

    def load(self):
        args = {'detalhes': False}
        if self.filter == 'todos':
            args['incluir_arquivados'] = True

        def done(data):
            projects = data['projetos']
            for p in projects:
                self.app.project_names[p['id']] = p['nome']
            self.build([None] + projects)
            return False
        self.app.invoke('listar_projetos', args, done)

    def refresh(self):
        self.load()

    def key(self, p):
        return 'pessoal' if p is None else f"p{p['id']}"

    def build(self, entries):
        keys = [self.key(p) for p in entries]
        if keys != self.order:
            for child in self.column.get_children():
                self.column.remove(child)
            old = self.sections; self.sections = {}
            for p in entries:
                k = self.key(p)
                section = old.get(k) or self.section(p)
                self.sections[k] = section
                self.column.pack_start(section, False, False, 0)
            self.order = keys
            self.column.show_all()
        for p in entries:
            sec = self.sections[self.key(p)]
            self.update_header(sec, p)
            if sec.reveal.get_reveal_child():
                sec.board.load()
            else:
                sec.stale = True
        self.update_fold()

    def section(self, p):
        pid = None if p is None else p['id']
        sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL); sec.get_style_context().add_class('stack-section')
        head = Gtk.EventBox(); head.get_style_context().add_class('stack-head'); set_cursor(head, 'pointer')
        hb = Gtk.Box(spacing=12); hb.set_margin_top(12); hb.set_margin_bottom(12); hb.set_margin_start(14); hb.set_margin_end(14)
        head.add(hb)
        chevron = Gtk.Stack(); chevron.set_transition_type(Gtk.StackTransitionType.CROSSFADE); chevron.set_transition_duration(150)
        chevron.add_named(icon('pan-end-symbolic'), 'closed'); chevron.add_named(icon('pan-down-symbolic'), 'open')
        hb.pack_start(chevron, False, False, 0)
        stripe = Gtk.Box(); stripe.get_style_context().add_class('stack-stripe'); stripe.set_size_request(4, 22); stripe.set_valign(Gtk.Align.CENTER)
        hb.pack_start(stripe, False, False, 0)
        name = lbl('', 'stack-name'); hb.pack_start(name, False, False, 0)
        status_box = Gtk.Box(); status_box.set_valign(Gtk.Align.CENTER); hb.pack_start(status_box, False, False, 0)
        progress = Gtk.ProgressBar(); progress.set_size_request(140, -1); progress.set_valign(Gtk.Align.CENTER)
        hb.pack_start(progress, False, False, 4)
        stats = lbl('', 'stack-stats'); hb.pack_start(stats, True, True, 0)
        if pid is not None:
            hb.pack_end(flat_button('document-edit-symbolic', 'Editar projeto', lambda *_: self.app.projects.edit_project(sec.project)), False, False, 0)
            hb.pack_end(flat_button('view-fullscreen-symbolic', 'Abrir em tela cheia', lambda *_: self.open_full(sec.project)), False, False, 0)
        else:
            hb.pack_end(flat_button('view-fullscreen-symbolic', 'Abrir o Kanban pessoal', lambda *_: self.app.select_view('kanban')), False, False, 0)
        sec.pack_start(head, False, False, 0)
        reveal = Gtk.Revealer(); reveal.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN); reveal.set_transition_duration(220)
        board = KanbanBoard(self.app, pid, compact=True, on_loaded=lambda data, s=sec: self.board_loaded(s, data), on_missing=self.load)
        board.set_margin_start(12); board.set_margin_end(12); board.set_margin_bottom(12)
        reveal.add(board)
        sec.pack_start(reveal, False, False, 0)
        sec.reveal, sec.board, sec.chevron, sec.name, sec.stripe, sec.status_box, sec.progress, sec.stats = reveal, board, chevron, name, stripe, status_box, progress, stats
        sec.project = p; sec.stale = True; sec.key = self.key(p)
        open_ = sec.key not in self.collapsed()
        chevron.show_all(); reveal.set_reveal_child(open_); chevron.set_visible_child_name('open' if open_ else 'closed')
        head.connect('button-press-event', lambda _w, e, s=sec: e.button == 1 and self.toggle(s))
        return sec

    def toggle(self, sec, force=None):
        opening = (not sec.reveal.get_reveal_child()) if force is None else force
        sec.reveal.set_reveal_child(opening)
        sec.chevron.set_visible_child_name('open' if opening else 'closed')
        self.save_collapsed(sec.key, not opening)
        if opening and sec.stale:
            sec.board.load()
        if hasattr(self, 'fold_label'):
            self.update_fold()
        return True

    def any_open(self):
        return any(sec.reveal.get_reveal_child() for sec in self.sections.values())

    def update_fold(self):
        opened = self.any_open()
        self.fold_label.set_text('Recolher tudo' if opened else 'Expandir tudo')
        self.fold_icon.set_from_icon_name('pan-up-symbolic' if opened else 'pan-down-symbolic', Gtk.IconSize.MENU)
        self.fold.set_tooltip_text('Recolher todos os quadros' if opened else 'Expandir todos os quadros')

    def set_all(self, opening):
        for sec in self.sections.values():
            self.toggle(sec, opening)
        self.update_fold()

    def open_full(self, p):
        self.app.select_view('projects')
        self.app.projects.open_project(p)

    def update_header(self, sec, p):
        sec.project = p
        if p is None:
            sec.name.set_text('Kanban pessoal'); color = '#8f9fe6'
        else:
            sec.name.set_text(((p.get('emoji') or '') + '  ' + p['nome']).strip()); color = safe_color(p.get('cor'), '#596b9b')
        provider = Gtk.CssProvider(); provider.load_from_data(('.stack-stripe { background: ' + color + '; }').encode())
        sec.stripe.get_style_context().add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)
        for child in sec.status_box.get_children():
            sec.status_box.remove(child)
        if p is not None:
            name, c = STATUS_MAP.get(p.get('status'), ('', '#536c7d'))
            if name:
                sec.status_box.pack_start(chip(name, c), False, False, 0)
            animate_fraction(sec.progress, (p.get('progresso') or 0) / 100)
            parts = [f"{p.get('progresso', 0)}%", f"{p.get('concluidos', 0)}/{p.get('total', 0)} cartões"]
            if p.get('atrasados'):
                parts.append(f"{p['atrasados']} atrasado(s)")
            if p.get('prazo'):
                text, _cls = due_info(p['prazo'])
                parts.append('prazo ' + (text or p['prazo']))
            sec.stats.set_text(' · '.join(parts))
        sec.status_box.show_all()

    def board_loaded(self, sec, data):
        sec.stale = False
        cols = data['colunas']
        total = sum(c['total'] for c in cols)
        done = sum(c['total'] for c in cols if c.get('conclui'))
        if sec.project is None:
            animate_fraction(sec.progress, done / total if total else 0)
            sec.stats.set_text(f'{total} ' + ('cartão' if total == 1 else 'cartões') + f' · {len(cols)} colunas' + (f' · {done} concluído' + ('' if done == 1 else 's') if done else ''))
        elif data.get('projeto'):
            self.update_header(sec, data['projeto'])
