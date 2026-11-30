"""Seletor de data e hora (prazo e lembrete) em popover, com atalhos e calendário marcado."""
from datetime import date, datetime, timedelta

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk

WEEKDAYS = ['Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado', 'Domingo']
MONTHS = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']

CSS = b'''
popover.picker { background: #1f2129; border: 1px solid #343744; border-radius: 12px; padding: 0; }
.picker-title { font-size: 15px; font-weight: 700; color: #f2f3f8; }
.picker-sub { font-size: 12px; color: #9ea2b2; }
button.chip-btn { background: #272a34; color: #dfe1ea; border: 1px solid #353845; border-radius: 14px; padding: 4px 11px; font-size: 12px; transition: background-color 120ms ease, border-color 120ms ease; }
button.chip-btn:hover { background: #313442; border-color: #4b4f62; }
button.chip-btn.active { background: #5867d1; border-color: #5867d1; color: #ffffff; }
calendar { background: #1f2129; color: #e3e5ee; border: 0; padding: 4px; }
calendar.header { background: transparent; border: 0; color: #f1f2f7; font-weight: 700; }
calendar.button { color: #b8bccb; background: transparent; border: 0; }
calendar.button:hover { color: #ffffff; }
calendar.highlight { color: #8f9fe6; font-size: 11px; font-weight: 700; }
calendar:indeterminate { color: #565a68; }
calendar:selected { background: #5867d1; color: #ffffff; border-radius: 6px; }
calendar:hover { background: #2c2f3b; border-radius: 6px; }
.time-spin { font-weight: 700; font-feature-settings: 'tnum'; }
.time-spin entry { padding: 6px 8px; }
popover.picker spinbutton { background: #262832; border: 1px solid #353844; border-radius: 7px; color: #eef0f6; box-shadow: none; }
popover.picker spinbutton entry { background: transparent; border: 0; color: #eef0f6; box-shadow: none; }
popover.picker spinbutton button { background: transparent; color: #aeb2c2; border: 0; border-left: 1px solid #353844; box-shadow: none; border-radius: 0; }
popover.picker spinbutton button:hover { background: #30333f; color: #ffffff; }
.picker-sep { background: #2c2f39; min-height: 1px; }
'''


def friendly(d, with_time=False, t=None):
    if d is None:
        return 'Sem data', 'Escolha um dia no calendário ou um atalho.'
    delta = (d - date.today()).days
    rel = 'hoje' if delta == 0 else 'amanhã' if delta == 1 else 'ontem' if delta == -1 else (f'em {delta} dias' if delta > 0 else f'há {-delta} dias')
    title = f'{WEEKDAYS[d.weekday()]}, {d.day} de {MONTHS[d.month - 1]}' + ('' if d.year == date.today().year else f' de {d.year}')
    if with_time and t:
        title += f' às {t[0]:02d}:{t[1]:02d}'
    return title, rel[0].upper() + rel[1:] + ('  ·  atrasado' if delta < 0 and not with_time else '')


def next_weekday(weekday):
    today = date.today()
    days = (weekday - today.weekday()) % 7 or 7
    return today + timedelta(days=days)


def open_picker(app, button, entry, with_time):
    pop = Gtk.Popover.new(button)
    pop.get_style_context().add_class('picker')
    pop.set_position(Gtk.PositionType.BOTTOM)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    box.set_margin_top(16); box.set_margin_bottom(14); box.set_margin_start(16); box.set_margin_end(16)
    pop.add(box)

    fmt = '%d/%m/%Y %H:%M' if with_time else '%d/%m/%Y'
    try:
        current = datetime.strptime(entry.get_text().strip(), fmt)
    except ValueError:
        current = None
    state = {'date': current.date() if current else None, 'time': (current.hour, current.minute) if current else (9, 0)}

    title = Gtk.Label(); title.set_xalign(0); title.get_style_context().add_class('picker-title')
    sub = Gtk.Label(); sub.set_xalign(0); sub.get_style_context().add_class('picker-sub')
    box.pack_start(title, False, False, 0); box.pack_start(sub, False, False, 0)

    def refresh_header():
        t, s = friendly(state['date'], with_time, state['time'])
        title.set_text(t); sub.set_text(s)

    chips = Gtk.FlowBox(); chips.set_selection_mode(Gtk.SelectionMode.NONE); chips.set_max_children_per_line(4); chips.set_column_spacing(6); chips.set_row_spacing(6)
    box.pack_start(chips, False, False, 0)
    cal = Gtk.Calendar(); cal.set_property('show-week-numbers', False)
    box.pack_start(cal, False, False, 0)

    def mark_month(*_):
        cal.clear_marks()
        year, month, _day = cal.get_date()
        for item in app.items.values():
            prazo = item.get('prazo')
            if item.get('tipo') == 'atividade' and prazo and not item.get('concluida'):
                try:
                    d = datetime.strptime(prazo, '%d/%m/%Y')
                except ValueError:
                    continue
                if d.year == year and d.month == month + 1:
                    cal.mark_day(d.day)

    def select(d):
        state['date'] = d
        if d:
            cal.select_month(d.month - 1, d.year); cal.select_day(d.day)
        refresh_header()

    hour = Gtk.SpinButton.new_with_range(0, 23, 1); minute = Gtk.SpinButton.new_with_range(0, 59, 5)
    for spin in (hour, minute):
        spin.set_wrap(True); spin.set_width_chars(3); spin.set_numeric(True); spin.get_style_context().add_class('time-spin')
        spin.connect('output', lambda s: (s.set_text(f'{int(s.get_value()):02d}'), True)[1])

    def set_time(h, m):
        state['time'] = (h, m); hour.set_value(h); minute.set_value(m); refresh_header()

    def chip(label, callback):
        b = Gtk.Button(label=label); b.get_style_context().add_class('chip-btn'); b.connect('clicked', lambda *_: callback()); chips.add(b)

    today = date.today()
    if with_time:
        def in_one_hour():
            n = datetime.now() + timedelta(hours=1)
            select(n.date()); set_time(n.hour, (n.minute // 5) * 5)
        chip('Em 1 hora', in_one_hour)
        chip('Hoje 18:00', lambda: (select(today), set_time(18, 0)))
        chip('Amanhã 09:00', lambda: (select(today + timedelta(days=1)), set_time(9, 0)))
        chip('Segunda 09:00', lambda: (select(next_weekday(0)), set_time(9, 0)))
    else:
        chip('Hoje', lambda: select(today))
        chip('Amanhã', lambda: select(today + timedelta(days=1)))
        chip('Sexta', lambda: select(next_weekday(4)))
        chip('Próx. semana', lambda: select(next_weekday(0)))
        chip('+1 mês', lambda: select(today + timedelta(days=30)))

    if with_time:
        sep = Gtk.Box(); sep.get_style_context().add_class('picker-sep'); box.pack_start(sep, False, False, 0)
        row = Gtk.Box(spacing=10)
        label = Gtk.Label(label='Horário'); label.get_style_context().add_class('picker-sub')
        row.pack_start(label, False, False, 0)
        row.pack_start(hour, False, False, 0)
        colon = Gtk.Label(label=':'); colon.get_style_context().add_class('time-spin'); row.pack_start(colon, False, False, 0)
        row.pack_start(minute, False, False, 0)
        quick = Gtk.Box(spacing=6)
        for h in (9, 13, 18):
            b = Gtk.Button(label=f'{h:02d}:00'); b.get_style_context().add_class('chip-btn'); b.connect('clicked', lambda _b, hh=h: set_time(hh, 0)); quick.pack_start(b, False, False, 0)
        quick.set_valign(Gtk.Align.CENTER)
        row.pack_end(quick, False, False, 0)
        box.pack_start(row, False, False, 0)
        hour.connect('value-changed', lambda s: (state.__setitem__('time', (s.get_value_as_int(), state['time'][1])), refresh_header()))
        minute.connect('value-changed', lambda s: (state.__setitem__('time', (state['time'][0], s.get_value_as_int())), refresh_header()))

    actions = Gtk.Box(spacing=8)
    clear = Gtk.Button(label='Sem lembrete' if with_time else 'Sem prazo'); clear.get_style_context().add_class('btn'); clear.get_style_context().add_class('btn-danger')
    apply_b = Gtk.Button(label='Aplicar'); apply_b.get_style_context().add_class('btn'); apply_b.get_style_context().add_class('btn-primary')
    actions.pack_start(clear, False, False, 0); actions.pack_end(apply_b, False, False, 0)
    box.pack_start(actions, False, False, 0)

    def apply(*_):
        d = state['date']
        if d is None:
            entry.set_text('')
        else:
            value = d.strftime('%d/%m/%Y')
            if with_time:
                value += f' {state["time"][0]:02d}:{state["time"][1]:02d}'
            entry.set_text(value)
        pop.popdown()

    def day_selected(c):
        y, mth, dd = c.get_date()
        if not dd:
            return
        state['date'] = date(y, mth + 1, dd); refresh_header()
    clear.connect('clicked', lambda *_: (state.__setitem__('date', None), apply()))
    apply_b.connect('clicked', apply)
    cal.connect('month-changed', mark_month)
    cal.connect('day-selected', day_selected)
    cal.connect('day-selected-double-click', apply)

    if state['date']:
        select(state['date'])
    else:
        cal.select_month(today.month - 1, today.year); cal.select_day(0)
    set_time(*state['time'])
    mark_month(); refresh_header()
    pop.show_all(); pop.popup()
    return pop
