"""Componentes visuais compartilhados: modal padrão, campos e confirmações."""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gdk, Gtk

# Gancho de teste: chamado com o modal antes de exibi-lo (capturas e respostas automáticas).
ON_SHOW = None

CSS = b'''
@define-color placeholder_text_color #7c8091;
dialog.modal, dialog.modal > box, dialog.modal .dialog-vbox { background: #1d1f27; color: #e9eaf1; }
.modal-head { padding: 0; }
.modal-title { font-size: 19px; font-weight: 700; color: #f4f5f9; }
.modal-sub { color: #9da1b0; font-size: 13px; }
.modal-footer { background: #1a1c23; border-top: 1px solid #2a2d37; }
.field-label { color: #b9bccb; font-size: 12px; font-weight: 600; }
.field-hint { color: #7d8191; font-size: 11px; }
.modal entry { background: #262832; border: 1px solid #353844; border-radius: 6px; padding: 9px 11px; color: #eff0f6; }
.modal entry:focus { border-color: #8f9fe6; background: #2a2c37; }
.modal textview, .modal textview text { background: #262832; color: #eceef5; }
.modal .textframe { border: 1px solid #353844; border-radius: 6px; background: #262832; }
.modal combobox button { background: #262832; border: 1px solid #353844; border-radius: 6px; padding: 6px 10px; color: #eceef5; }
.modal spinbutton { background: #262832; border: 1px solid #353844; border-radius: 6px; }
.modal radiobutton, .modal checkbutton { color: #dfe1ea; padding: 4px 0; }
.option-card { background: #23252f; border: 1px solid #323541; border-radius: 8px; padding: 10px 12px; }
.option-card:hover { border-color: #4a4e60; }
button.btn { background: #2b2e39; color: #e6e8f0; border: 1px solid #383b48; border-radius: 7px; padding: 8px 18px; font-weight: 600; transition: background-color 120ms ease, border-color 120ms ease; }
button.btn:hover { background: #343745; border-color: #4a4e60; }
button.btn-primary { background: #5867d1; border-color: #5867d1; color: #ffffff; }
button.btn-primary:hover { background: #6676e0; border-color: #6676e0; }
button.btn-primary:disabled { background: #3a3f63; border-color: #3a3f63; color: #a9aecb; }
button.btn-danger { background: transparent; border-color: #7a3a3a; color: #ff9f97; }
button.btn-danger:hover { background: #4a2629; border-color: #a04545; }
button.btn-danger-solid { background: #a8443f; border-color: #a8443f; color: #ffffff; }
button.btn-danger-solid:hover { background: #bb4f49; border-color: #bb4f49; }
.danger-icon { color: #ff9f97; }
.preview-body { background: #1d1f27; }
entry selection, spinbutton selection, textview text selection, label selection { background-color: #5867d1; color: #ffffff; }
.modal combobox button { min-height: 22px; }
'''


class Modal(Gtk.Dialog):
    """Diálogo com cabeçalho, corpo espaçoso e rodapé de ações.

    Use field() para campos rotulados, add_action() para botões e run_modal() para exibir.
    """

    def __init__(self, parent, title, subtitle=None, width=480, icon_name=None):
        super().__init__(transient_for=parent, modal=True)
        self.set_title(title)
        self.set_default_size(width, -1)
        self.set_size_request(min(width, 380), -1)
        self.set_position(Gtk.WindowPosition.CENTER_ON_PARENT)
        self.set_skip_taskbar_hint(True)
        self.get_style_context().add_class('modal')
        self._primary = None
        area = self.get_content_area()
        area.set_spacing(0)
        area.set_border_width(0)
        action_area = self.get_action_area()
        action_area.set_no_show_all(True)
        action_area.hide()

        head = Gtk.Box(spacing=14)
        head.set_margin_top(24); head.set_margin_start(26); head.set_margin_end(26); head.set_margin_bottom(4)
        if icon_name:
            image = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.DIALOG)
            image.set_valign(Gtk.Align.START)
            if 'delete' in icon_name or 'warning' in icon_name:
                image.get_style_context().add_class('danger-icon')
            head.pack_start(image, False, False, 0)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        t = Gtk.Label(label=title); t.set_xalign(0); t.set_line_wrap(True); t.get_style_context().add_class('modal-title')
        texts.pack_start(t, False, False, 0)
        if subtitle:
            s = Gtk.Label(label=subtitle); s.set_xalign(0); s.set_line_wrap(True); s.set_max_width_chars(60); s.get_style_context().add_class('modal-sub')
            texts.pack_start(s, False, False, 0)
        head.pack_start(texts, True, True, 0)
        area.pack_start(head, False, False, 0)

        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        self.body.set_margin_top(18); self.body.set_margin_start(26); self.body.set_margin_end(26); self.body.set_margin_bottom(22)
        area.pack_start(self.body, True, True, 0)

        footer_bg = Gtk.EventBox(); footer_bg.get_style_context().add_class('modal-footer')
        self.footer = Gtk.Box(spacing=10)
        self.footer.set_margin_top(14); self.footer.set_margin_bottom(14); self.footer.set_margin_start(26); self.footer.set_margin_end(26)
        self.left_actions = Gtk.Box(spacing=10); self.right_actions = Gtk.Box(spacing=10)
        self.footer.pack_start(self.left_actions, False, False, 0)
        self.footer.pack_end(self.right_actions, False, False, 0)
        footer_bg.add(self.footer)
        area.pack_end(footer_bg, False, False, 0)
        self.connect('key-press-event', self._key)

    def _key(self, _w, event):
        if event.keyval == Gdk.KEY_Escape:
            self.response(Gtk.ResponseType.CANCEL); return True
        return False

    def add_action(self, text, response, kind='normal', left=False):
        b = Gtk.Button(label=text)
        ctx = b.get_style_context(); ctx.add_class('btn')
        if kind == 'primary':
            ctx.add_class('btn-primary'); self._primary = b
            b.set_can_default(True)
        elif kind == 'danger':
            ctx.add_class('btn-danger')
        elif kind == 'danger-solid':
            ctx.add_class('btn-danger-solid'); self._primary = b
            b.set_can_default(True)
        b.connect('clicked', lambda *_: self.response(response))
        (self.left_actions if left else self.right_actions).pack_start(b, False, False, 0)
        return b

    def field(self, label, widget, hint=None, expand=False, parent=None):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        if label:
            l = Gtk.Label(label=label); l.set_xalign(0); l.get_style_context().add_class('field-label')
            box.pack_start(l, False, False, 0)
        box.pack_start(widget, expand, expand, 0)
        if hint:
            h = Gtk.Label(label=hint); h.set_xalign(0); h.set_line_wrap(True); h.get_style_context().add_class('field-hint')
            box.pack_start(h, False, False, 0)
        if parent is not None:
            parent.pack_start(box, True, True, 0)
        else:
            self.body.pack_start(box, expand, expand, 0)
        return box

    def run_modal(self, focus=None):
        self.show_all()
        if self._primary is not None:
            self._primary.grab_default()
        if focus is not None:
            focus.grab_focus()
        if ON_SHOW:
            ON_SHOW(self)
        return self.run()


def entry(text='', placeholder='', activates=True):
    e = Gtk.Entry(); e.set_text(text or ''); e.set_placeholder_text(placeholder); e.set_activates_default(activates)
    return e


def text_area(text='', height=150):
    view = Gtk.TextView(); view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
    view.set_left_margin(12); view.set_right_margin(12); view.set_top_margin(10); view.set_bottom_margin(10)
    view.get_buffer().set_text(text or '')
    scroll = Gtk.ScrolledWindow(); scroll.set_min_content_height(height); scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroll.add(view); scroll.get_style_context().add_class('textframe')
    return view, scroll


def buffer_text(view):
    b = view.get_buffer()
    return b.get_text(b.get_start_iter(), b.get_end_iter(), True)


def ask_text(parent, title, caption, initial='', subtitle=None, action='Salvar', placeholder=''):
    d = Modal(parent, title, subtitle, width=440)
    e = entry(initial, placeholder)
    d.field(caption, e)
    d.add_action('Cancelar', Gtk.ResponseType.CANCEL)
    ok = d.add_action(action, Gtk.ResponseType.OK, 'primary')
    ok.set_sensitive(bool(initial.strip()))
    e.connect('changed', lambda w: ok.set_sensitive(bool(w.get_text().strip())))
    answer = d.run_modal(e); value = e.get_text().strip(); d.destroy()
    return value if answer == Gtk.ResponseType.OK and value else None


def confirm(parent, text, detail, ok='Excluir', extra=None):
    """Confirmação destrutiva. extra: widget opcional (ex.: checkbox) exibido no corpo."""
    d = Modal(parent, text, detail, width=460, icon_name='dialog-warning-symbolic')
    if extra is not None:
        d.body.pack_start(extra, False, False, 0)
    else:
        d.body.set_margin_top(4); d.body.set_margin_bottom(14)
    d.add_action('Cancelar', Gtk.ResponseType.CANCEL)
    d.add_action(ok, Gtk.ResponseType.OK, 'danger-solid')
    answer = d.run_modal(); d.destroy()
    return answer == Gtk.ResponseType.OK


def option_list(options, active=None):
    """Lista de RadioButtons em cartões. options: [(id, título, descrição)]. Retorna (box, getter)."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    group = None; buttons = []
    for key, title, desc in options:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2); card.get_style_context().add_class('option-card')
        rb = Gtk.RadioButton.new_with_label_from_widget(group, title); group = group or rb
        rb.set_active(key == active)
        card.pack_start(rb, False, False, 0)
        if desc:
            l = Gtk.Label(label=desc); l.set_xalign(0); l.set_line_wrap(True); l.set_margin_start(26); l.get_style_context().add_class('field-hint')
            card.pack_start(l, False, False, 0)
        box.pack_start(card, False, False, 0); buttons.append((key, rb))
    return box, lambda: next((k for k, b in buttons if b.get_active()), None)
