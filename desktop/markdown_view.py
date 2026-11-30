"""Renderização segura de Markdown em Gtk.TextView (sem HTML nem conteúdo externo).

Títulos têm escala por nível (H1 > H2 > H3 …), blocos têm respiro, listas recuo com
marcador pendurado, checklists ☐/☑, citações, código em bloco, tabelas, riscado e régua.
"""
from gi.repository import Pango

ACCENT = '#aebcf5'
STYLES = {
    'h1': {'weight': 800, 'scale': 1.75, 'pixels-above-lines': 14, 'pixels-below-lines': 8, 'foreground': '#f6f7fb'},
    'h2': {'weight': 700, 'scale': 1.42, 'pixels-above-lines': 14, 'pixels-below-lines': 6, 'foreground': '#f1f2f7'},
    'h3': {'weight': 700, 'scale': 1.2, 'pixels-above-lines': 10, 'pixels-below-lines': 4, 'foreground': '#eceef5'},
    'h4': {'weight': 700, 'scale': 1.05, 'pixels-above-lines': 8, 'pixels-below-lines': 2, 'foreground': '#e3e6f0'},
    'h5': {'weight': 700, 'scale': 1.0, 'pixels-above-lines': 6, 'foreground': '#c9cdda'},
    'h6': {'weight': 700, 'scale': 0.92, 'pixels-above-lines': 6, 'foreground': '#a9aebd'},
    'gap': {'scale': 0.45},
    'strong': {'weight': 700},
    'em': {'style': Pango.Style.ITALIC},
    's': {'strikethrough': True, 'foreground': '#9a9eae'},
    'code': {'family': 'monospace', 'background': '#2c2f3a', 'foreground': '#e7d8b0', 'scale': 0.95},
    'pre': {'family': 'monospace', 'paragraph-background': '#22242d', 'foreground': '#dfe3ee', 'left-margin': 18, 'right-margin': 12, 'pixels-above-lines': 2, 'pixels-below-lines': 2, 'scale': 0.95, 'wrap-mode': 0},
    'link': {'foreground': ACCENT, 'underline': Pango.Underline.SINGLE},
    'quote': {'foreground': '#b9c0dc', 'style': Pango.Style.ITALIC, 'left-margin': 22, 'paragraph-background': '#22242c', 'pixels-below-lines': 6},
    'li': {'pixels-below-lines': 3},
    'done': {'strikethrough': True, 'foreground': '#8d91a0'},
    'bullet': {'foreground': ACCENT, 'weight': 700},
    'rule': {'foreground': '#3f4352', 'family': 'monospace', 'scale': 0.95},
    'hr': {'foreground': '#3a3e4b', 'pixels-above-lines': 8, 'pixels-below-lines': 8},
    'table': {'family': 'monospace', 'scale': 0.95, 'foreground': '#dfe3ee'},
    'th': {'weight': 700, 'foreground': '#f1f2f7'},
}


def _ensure_tags(buf):
    table = buf.get_tag_table()
    for name, props in STYLES.items():
        if not table.lookup(name):
            buf.create_tag(name, **props)
    for depth in range(1, 7):
        name = f'indent{depth}'
        if not table.lookup(name):
            buf.create_tag(name, left_margin=10 + 22 * depth, indent=-18)


def render(text, view):
    try:
        from markdown_it import MarkdownIt
    except ImportError:
        return False
    buf = view.get_buffer(); buf.set_text(''); _ensure_tags(buf)
    width = max(20, (view.get_allocated_width() or 600) // 9)
    active = []; lists = []; state = {'line_start': True, 'blank': True}
    table_rows = []

    def put(content, *extra):
        if not content:
            return
        tags = list(dict.fromkeys(active + list(extra)))
        if tags:
            buf.insert_with_tags_by_name(buf.get_end_iter(), content, *tags)
        else:
            buf.insert(buf.get_end_iter(), content)
        state['line_start'] = content.endswith('\n')

    def newline():
        if not state['line_start']:
            put('\n')

    def gap():
        newline(); put('\n', 'gap')

    def flush_table():
        if not table_rows:
            return
        cols = max(len(r[1]) for r in table_rows)
        widths = [max(len(r[1][i]) if i < len(r[1]) else 0 for r in table_rows) for i in range(cols)]
        newline()
        for header, cells in table_rows:
            line = '  '.join((cells[i] if i < len(cells) else '').ljust(widths[i]) for i in range(cols)).rstrip()
            put(line + '\n', 'table', *(['th'] if header else []))
            if header:
                put('──'.join('─' * w for w in widths) + '\n', 'table', 'rule')
        gap(); table_rows.clear()

    def inline_text(token):
        return ''.join(c.content for c in (token.children or []) if c.type in ('text', 'code_inline'))

    def process(tokens):
        row = None; in_table = False; header = False
        for pos, token in enumerate(tokens):
            t = token.type
            if in_table:
                if t == 'tr_open':
                    row = []
                elif t in ('th_open', 'td_open'):
                    header = t == 'th_open'
                elif t == 'inline' and row is not None:
                    row.append(inline_text(token))
                elif t == 'tr_close':
                    table_rows.append((header, row)); row = None
                elif t == 'table_close':
                    in_table = False; flush_table()
                continue
            if t == 'table_open':
                in_table = True; continue
            if t == 'inline':
                process(token.children or [])
            elif t in ('text', 'html_inline', 'html_block'):
                value = token.content
                if value.startswith('[ ] '):
                    put('☐  ', 'bullet'); put(value[4:])
                elif value[:4].lower() == '[x] ':
                    put('☑  ', 'bullet'); active.append('done'); put(value[4:]); active.remove('done')
                else:
                    put(value)
            elif t == 'softbreak':
                put(' ')
            elif t == 'hardbreak':
                put('\n')
            elif t == 'code_inline':
                put(' ' + token.content + ' ', 'code')
            elif t in ('fence', 'code_block'):
                newline()
                body = token.content.rstrip('\n')
                lines = body.split('\n') if body else ['']
                for line in lines:
                    put(' ' + line + ' \n', 'pre')
                gap()
            elif t == 'heading_open':
                newline(); active.append(token.tag if token.tag in STYLES else 'h3')
            elif t == 'heading_close':
                tag = token.tag if token.tag in STYLES else 'h3'
                if tag in active:
                    active.remove(tag)
                put('\n')
            elif t == 'paragraph_open':
                if not lists:
                    newline()
            elif t == 'paragraph_close':
                if lists or 'quote' in active:
                    newline()
                else:
                    gap()
            elif t in ('strong_open', 'em_open', 's_open', 'link_open'):
                active.append({'strong_open': 'strong', 'em_open': 'em', 's_open': 's', 'link_open': 'link'}[t])
            elif t in ('strong_close', 'em_close', 's_close', 'link_close'):
                tag = {'strong_close': 'strong', 'em_close': 'em', 's_close': 's', 'link_close': 'link'}[t]
                if tag in active:
                    active.remove(tag)
            elif t == 'blockquote_open':
                newline(); active.append('quote')
            elif t == 'blockquote_close':
                if 'quote' in active:
                    active.remove('quote')
                gap()
            elif t in ('bullet_list_open', 'ordered_list_open'):
                newline(); lists.append([t == 'ordered_list_open', int(token.attrGet('start') or 1)])
                active.append(f'indent{min(6, len(lists))}')
            elif t in ('bullet_list_close', 'ordered_list_close'):
                if lists:
                    active.remove(f'indent{min(6, len(lists))}'); lists.pop()
                if not lists:
                    gap()
            elif t == 'list_item_open':
                newline()
                ahead = next((x for x in tokens[pos + 1:pos + 4] if x.type == 'inline'), None)
                is_task = ahead is not None and ahead.content[:4].lower() in ('[ ] ', '[x] ')
                if is_task:
                    pass
                elif lists and lists[-1][0]:
                    put(f'{lists[-1][1]}.  ', 'bullet', 'li'); lists[-1][1] += 1
                else:
                    put(['•', '◦', '▪'][(len(lists) - 1) % 3] + '  ', 'bullet', 'li')
            elif t == 'list_item_close':
                newline()
            elif t == 'hr':
                newline(); put('─' * min(width, 60) + '\n', 'hr')
            elif t == 'image':
                put('🖼 ' + (token.content or 'imagem'))
    md = MarkdownIt('commonmark', {'html': False}).enable(['table', 'strikethrough'])
    process(md.parse(text or ''))
    # Remove linhas em branco extras do final.
    end = buf.get_end_iter(); start = end.copy()
    while start.backward_char() and start.get_char() == '\n':
        pass
    if not start.is_end():
        start.forward_char()
        if start.compare(end) < 0:
            buf.delete(start, end)
    return True
