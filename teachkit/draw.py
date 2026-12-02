"""teachkit drawing helpers. All coordinates are in 1920x1080 space; drawing is 2x supersampled.
Call configure(footer_left) once (build.py does it from META)."""
import re, math
from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
SS = 2
BG = '#10141E'; PANEL = '#182033'; BORDER = '#2A3550'
TEXT = '#E6EAF2'; MUTED = '#8A94A8'; BLUE = '#4C8DFF'; YELLOW = '#FFD34D'
RED = '#FF5C5C'; GREEN = '#3DDC84'; DIM = '#3A4560'
EXTRA = ['#C77DFF', '#FF9F43', '#2EC4B6', '#FF7AB6']  # extra series colours (threads, processes)
PANEL2 = '#141B2B'
CONFIG = {'footer_left': '', 'footer_right': ''}
def configure(footer_left, footer_right=None):
    CONFIG['footer_left'] = footer_left
    if footer_right: CONFIG['footer_right'] = footer_right

import os as _os
_HERE = _os.path.dirname(_os.path.abspath(__file__))
FONT_DIRS = [_os.environ.get('TEACHKIT_FONTS', ''), _os.path.join(_HERE, '..', 'fonts'),
             '/usr/share/fonts/opentype/inter', '/usr/share/fonts/truetype/inter', '/usr/share/fonts/truetype/dejavu',
             '/Library/Fonts', _os.path.expanduser('~/Library/Fonts'), _os.path.expanduser('~/.local/share/fonts')]
def _find(name):
    for d in FONT_DIRS:
        if d and _os.path.exists(_os.path.join(d, name)): return _os.path.join(d, name)
    raise FileNotFoundError(f'font {name} not found; run setup.sh (looked in {[d for d in FONT_DIRS if d]})')
FONT_FILES = {'b': 'Inter-Bold.otf', 's': 'Inter-SemiBold.otf', 'r': 'Inter-Regular.otf',
              'm': 'DejaVuSansMono.ttf', 'mb': 'DejaVuSansMono-Bold.ttf'}

_fc = {}
def font(kind, size):
    key = (kind, size)
    if key not in _fc:
        _fc[key] = ImageFont.truetype(_find(FONT_FILES[kind]), size * SS)
    return _fc[key]

def hexa(c, a):
    c = c.lstrip('#'); return tuple(int(c[i:i+2], 16) for i in (0, 2, 4)) + (a,)

class Canvas:
    def __init__(self):
        self.im = Image.new('RGB', (W * SS, H * SS), BG)
        self.d = ImageDraw.Draw(self.im, 'RGBA')
    def s(self, v): return [x * SS for x in v] if isinstance(v, (list, tuple)) else v * SS
    def rect(self, box, fill=None, outline=None, width=2, r=14):
        self.d.rounded_rectangle(self.s(box), radius=r * SS, fill=fill, outline=outline, width=width * SS)
    def text(self, xy, t, kind='r', size=30, fill=TEXT, anchor='la'):
        self.d.text(self.s(xy), t, font=font(kind, size), fill=fill, anchor=anchor)
    def tw(self, t, kind='r', size=30):
        return self.d.textlength(t, font=font(kind, size)) / SS
    def line(self, pts, fill, width=3):
        self.d.line([c * SS for p in pts for c in p], fill=fill, width=width * SS)
    def circle(self, c, r, fill=None, outline=None, width=3):
        x, y = c
        self.d.ellipse(self.s([x - r, y - r, x + r, y + r]), fill=fill, outline=outline, width=width * SS)
    def poly(self, pts, fill):
        self.d.polygon([c * SS for p in pts for c in p], fill=fill)
    def out(self, path):
        self.im.resize((W, H), Image.LANCZOS).save(path)

# ---------- rich text: [[b:text]] blue, [[y:..]] yellow, [[r:..]] red, [[g:..]] green, [[m:..]] mono, [[k:..]] bold
STY = {'b': ('s', BLUE), 'y': ('s', YELLOW), 'r': ('s', RED), 'g': ('s', GREEN), 'm': ('m', TEXT), 'k': ('b', TEXT), 'u': ('r', MUTED)}
def tokens(text, kind, color):
    out = []; prev_space = True
    for part in re.split(r'(\[\[\w:.*?\]\])', text):
        if not part: continue
        m = re.match(r'\[\[(\w):(.*?)\]\]$', part)
        if m:
            k, c = STY[m.group(1)]
            if m.group(1) == 'm': c = color if color != TEXT else '#CFE3FF'
            for i, w in enumerate(m.group(2).split(' ')):
                if w: out.append((w, k, c, i > 0 or prev_space))
            prev_space = False
        else:
            for i, w in enumerate(part.split(' ')):
                if w: out.append((w, kind, color, i > 0))
            prev_space = part.endswith(' ')
    return out

def rich(cv, x, y, text, size=32, maxw=1600, kind='r', color=TEXT, lh=1.38):
    """Draw wrapped rich text; returns bottom y. Blank-line separated paragraphs supported."""
    if '\n' in text:
        for para in text.split('\n'):
            if para.strip() == '': y += size * 0.5; continue
            y = rich(cv, x, y, para.strip(), size, maxw, kind, color, lh)
        return y
    toks = tokens(text, kind, color)
    sp = cv.tw(' ', kind, size)
    cx, cy = x, y
    first = True
    for w, k, c, spc in toks:
        if w == '': continue
        wl = cv.tw(w, k, size)
        if not first and spc and cx + sp + wl > x + maxw:
            cx = x; cy += size * lh; first = True
        if not first and spc: cx += sp
        cv.text((cx, cy), w, k, size, c)
        cx += wl; first = False
    return cy + size * lh

def rich_height(cv, text, size, maxw, kind='r', lh=1.38):
    if '\n' in text:
        return sum(rich_height(cv, p.strip(), size, maxw, kind, lh) if p.strip() else size * 0.5 for p in text.split('\n'))
    toks = tokens(text, kind, TEXT); sp = cv.tw(' ', kind, size)
    cx = 0; lines = 1; first = True
    for w, k, c, spc in toks:
        if w == '': continue
        wl = cv.tw(w, k, size)
        if not first and spc and cx + sp + wl > maxw: cx = 0; lines += 1; first = True
        if not first and spc: cx += sp
        cx += wl; first = False
    return lines * size * lh

# ---------- frame chrome
def frame(num, title, accent=BLUE):
    cv = Canvas()
    if num:
        bw = cv.tw(num, 'b', 34) + 36
        cv.rect([60, 34, 60 + bw, 96], fill=accent, r=12)
        cv.text((60 + bw / 2, 65), num, 'b', 34, '#0B1020' if accent in (YELLOW, GREEN) else '#FFFFFF', anchor='mm')
        cv.text((60 + bw + 26, 65), title, 'b', 46, TEXT, anchor='lm')
    else:
        cv.text((60, 65), title, 'b', 46, TEXT, anchor='lm')
    cv.line([(60, 122), (1860, 122)], BORDER, 2)
    cv.text((60, 1046), CONFIG['footer_left'], 'r', 22, MUTED, anchor='lm')
    cv.text((1860, 1046), CONFIG['footer_right'], 'r', 22, MUTED, anchor='rm')
    return cv

def panel(cv, box, title=None, color=BORDER, fill=PANEL, tcolor=MUTED):
    cv.rect(box, fill=fill, outline=color, width=2, r=16)
    if title:
        cv.text((box[0] + 24, box[1] + 18), title, 's', 24, tcolor)
        return box[1] + 60
    return box[1] + 24

# ---------- code panel
def code(cv, box, lines, size=30, hl=None, badges=None, title=None, dim=None, gutter=True, lh=None):
    """lines: list of str. hl: {idx: color}. badges: {idx: [(label,color)]}. dim: set of idx drawn muted."""
    use_gutter = badges is not None and gutter
    hl = hl or {}; badges = badges or {}; dim = dim or set()
    y0 = panel(cv, box, title)
    lh = lh or size * 1.42
    bx = box[0] + (154 if use_gutter else 28)
    i = 0
    while i < len(lines):
        if i in hl:
            j = i
            while j + 1 in hl and hl[j + 1] == hl[i]: j += 1
            cv.rect([box[0] + 8, y0 + i * lh - 4, box[2] - 8, y0 + (j + 1) * lh - 6], fill=hexa(hl[i], 52), outline=hl[i], width=2, r=8)
            i = j + 1
        else: i += 1
    for i, ln in enumerate(lines):
        y = y0 + i * lh
        m = re.match(r'^(\s*)(L\d+)\s*:\s*(.*)$', ln)
        col = MUTED if i in dim else TEXT
        if m and not ln.strip().lower().startswith(('fork', 'join', 'goto')):
            cv.text((bx, y + 2), m.group(2) + ':', 'mb', size, BLUE if i not in dim else MUTED)
            cv.text((bx + cv.tw('L00: ', 'm', size), y + 2), m.group(3), 'm', size, col)
        else:
            lab_w = cv.tw('L00: ', 'm', size) if any(re.match(r'^\s*L\d+\s*:', l) for l in lines) else 0
            st = ln.strip() if lab_w else ln
            kw = ln.strip().split(' ')[0].lower().rstrip(';') if ln.strip() else ''
            c = col
            if kw in ('cobegin', 'coend'): c = YELLOW if i not in dim else MUTED
            elif kw in ('begin', 'end'): c = '#9CC2FF' if i not in dim else MUTED
            cv.text((bx + lab_w, y + 2), st if lab_w else ln, 'm', size, c)
        if i in badges:
            bxx = box[0] + 12
            for lab, bc in badges[i][:3]:
                cv.rect([bxx, y + 2, bxx + 40, y + lh - 10], fill=bc, r=8)
                cv.text((bxx + 20, y + (lh - 8) / 2), lab, 'b', 17, '#0B1020', anchor='mm')
                bxx += 44
    return y0 + len(lines) * lh

# ---------- graph
def graph(cv, box, layout, edges, state=None, estyle=None, r=34, title=None, labels=None):
    """layout: {node: (fx, fy)} fractions in box. state: {node: 'done'|'cur'|'pend'|'red'|'green'}.
    estyle: {(a,b): (color, dashed)}."""
    state = state or {}; estyle = estyle or {}
    y0 = panel(cv, box, title)
    px0, py0, px1, py1 = box[0] + 50, y0 + 20, box[2] - 50, box[3] - 40
    pos = {n: (px0 + fx * (px1 - px0), py0 + fy * (py1 - py0)) for n, (fx, fy) in layout.items()}
    def rad(n): return 12 if n in ('START', 'END') else r
    for (a, b) in edges:
        if a not in pos or b not in pos: continue
        col, dashed = estyle.get((a, b), ('#9AA6BD', False))
        (x1, y1), (x2, y2) = pos[a], pos[b]
        dx, dy = x2 - x1, y2 - y1; L = math.hypot(dx, dy); ux, uy = dx / L, dy / L
        sx, sy = x1 + ux * (rad(a) + 4), y1 + uy * (rad(a) + 4)
        ex, ey = x2 - ux * (rad(b) + 6), y2 - uy * (rad(b) + 6)
        hx, hy = ex - ux * 20, ey - uy * 20
        if dashed:
            seg = math.hypot(hx - sx, hy - sy); n = int(seg // 22)
            for k in range(n):
                if k % 2 == 0:
                    t0, t1 = k / n, min((k + 1) / n, 1)
                    cv.line([(sx + (hx - sx) * t0, sy + (hy - sy) * t0), (sx + (hx - sx) * t1, sy + (hy - sy) * t1)], col, 4)
        else:
            cv.line([(sx, sy), (hx, hy)], col, 4)
        px, py = -uy, ux
        cv.poly([(ex, ey), (hx + px * 11, hy + py * 11), (hx - px * 11, hy - py * 11)], col)
    for n, (x, y) in pos.items():
        st = state.get(n, 'done')
        if n in ('START', 'END'):
            cv.circle((x, y), 12, fill=MUTED)
            cv.text((x + 22, y), n.lower(), 'r', 22, MUTED, anchor='lm')
            continue
        if st == 'pend':
            cv.circle((x, y), r, fill=BG, outline=DIM, width=3); tc = DIM
        elif st == 'cur':
            cv.circle((x, y), r + 6, fill=hexa(YELLOW, 40)); cv.circle((x, y), r, fill='#3A3214', outline=YELLOW, width=4); tc = YELLOW
        elif st == 'red':
            cv.circle((x, y), r, fill='#3A1A1E', outline=RED, width=4); tc = RED
        elif st == 'green':
            cv.circle((x, y), r, fill='#143A26', outline=GREEN, width=4); tc = GREEN
        else:
            cv.circle((x, y), r, fill='#1F3560', outline=BLUE, width=3); tc = TEXT
        lab = (labels or {}).get(n, n)
        cv.text((x, y), lab, 'b', 26, tc, anchor='mm')
    return pos

# ---------- misc cards
def bullets(cv, box, items, size=32, reveal=None, cur=None, gap=22, numbered=False):
    x0, y = box[0], box[1]
    for i, it in enumerate(items):
        if reveal is not None and i >= reveal: break
        col = TEXT
        mark = f'{i+1}.' if numbered else '•'
        mc = YELLOW if cur == i else BLUE
        if cur == i:
            hgt = rich_height(cv, it, size, box[2] - x0 - 60)
            cv.rect([x0 - 18, y - 10, box[2], y + hgt - 4], fill=hexa(YELLOW, 22), outline=hexa(YELLOW, 160), width=2, r=10)
        cv.text((x0, y), mark, 'b', size, mc)
        y = rich(cv, x0 + (52 if numbered else 40), y, it, size, box[2] - x0 - 60, color=col) + gap
    return y

def callout(cv, box, title, text, color=BLUE, size=28):
    cv.rect(box, fill=hexa(color, 30), outline=color, width=2, r=14)
    cv.text((box[0] + 24, box[1] + 18), title, 'b', 24, color)
    rich(cv, box[0] + 24, box[1] + 58, text, size, box[2] - box[0] - 48)

def countdown(cv, c, n, total):
    x, y = c; R = 90
    cv.circle((x, y), R, fill=PANEL, outline=BORDER, width=6)
    # arc
    frac = n / total
    cv.d.arc(cv.s([x - R, y - R, x + R, y + R]), start=-90, end=-90 + 360 * frac, fill=YELLOW, width=10 * SS)
    cv.text((x, y), str(n), 'b', 80, YELLOW, anchor='mm')
