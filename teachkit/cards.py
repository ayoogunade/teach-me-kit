"""teachkit standard cards and the scene/step model.

A lesson is a list of scenes. Each scene is one chapter (or a continuation) made of steps.
A step = S(sentences, draw_fn, hold=seconds_after, pause=gap_after_last_sentence).
draw_fn takes no arguments and returns a Canvas. The frame stays on screen while its sentences play.

Use the ready-made builders below for the standard parts of every /teach-me video so a lesson
file only has to supply content. Write custom draw functions (with draw.py helpers) only for
lesson-specific animations such as tables that fill in, traces, or graphs.
"""
from draw import *

# ------------------------------------------------------------------ scene / step model
SCENES = []
FLASHCARDS = []          # list of (term, definition); build.py writes the ~ / * file

def S(say, draw, hold=0.0, pause=0.55):
    if isinstance(say, str): say = [say] if say else []
    return dict(say=list(say), draw=draw, hold=hold, pause=pause)

def scene(chapter, steps, new_chapter=True):
    """Add a scene. chapter=None or new_chapter=False continues the previous chapter."""
    SCENES.append(dict(chapter=chapter if new_chapter else None, steps=steps))

def card(term, definition):
    FLASHCARDS.append((term, definition))

def countdown_steps(make, total=8):
    """make(k) -> Canvas showing the countdown at k. Silent 1 s steps from total down to 1."""
    return [S([], (lambda k: (lambda: make(k)))(k), hold=1.0, pause=0.0) for k in range(total, 0, -1)]

# ------------------------------------------------------------------ frames
def title_card(lesson_id, title, subtitle, items):
    def f():
        cv = Canvas()
        cv.text((960, 330), lesson_id, 'b', 40, BLUE, anchor='mm')
        cv.text((960, 430), title, 'b', 84 if len(title) < 34 else 66, TEXT, anchor='mm')
        cv.text((960, 520), subtitle, 'r', 34, MUTED, anchor='mm')
        cv.line([(760, 590), (1160, 590)], BLUE, 4)
        y = 650
        for it in items:
            cv.circle((560, y + 18), 7, fill=YELLOW)
            rich(cv, 585, y, it, 32, 1000); y += 58
        return cv
    return f

def bullet_frame(num, title, items, reveal=None, cur=None, side=None, numbered=False, size=34, accent=BLUE, width=1860):
    """side = (box, title, text[, color]) for a callout, e.g. a 'Prof vs textbook' box."""
    cv = frame(num, title, accent)
    bullets(cv, [80, 175, width, 1000], items, size=size, reveal=reveal, cur=cur, numbered=numbered)
    if side:
        callout(cv, side[0], side[1], side[2], side[3] if len(side) > 3 else BLUE)
    return cv

def bullet_steps(num, title, items, says, side=None, numbered=False, size=34, width=1860, last_hold=0.6):
    """One step per bullet: bullet i is revealed and highlighted while says[i] plays.
    says[i] is a list of sentences. Returns a list of steps."""
    out = []
    for i, sy in enumerate(says):
        k = i + 1
        out.append(S(sy, (lambda k: lambda: bullet_frame(num, title, items, reveal=k, cur=k - 1, side=side,
                                                          numbered=numbered, size=size, width=width))(k),
                     hold=last_hold if k == len(says) else 0.0))
    return out

def definition_frame(num, title, term, definition, notes=None, side=None):
    def f():
        cv = frame(num, title)
        cv.rect([80, 170, 1840, 470], fill=hexa(BLUE, 22), outline=BLUE, width=2, r=18)
        cv.text((120, 200), term, 'b', 40, BLUE)
        rich(cv, 120, 270, definition, 36, 1680)
        if notes: bullets(cv, [100, 520, 1840 if not side else 1120, 1000], notes, size=31)
        if side: callout(cv, side[0], side[1], side[2], side[3] if len(side) > 3 else YELLOW)
        return cv
    return f

def writedown(num, title, pts):
    cv = frame(num, 'Write this down: ' + title, GREEN)
    cv.rect([60, 150, 1860, 1010], fill=hexa(GREEN, 14), outline=GREEN, width=2, r=18)
    bullets(cv, [110, 195, 1810, 1000], pts, size=34 if len(pts) < 7 else 31, numbered=True, gap=26 if len(pts) < 7 else 16)
    return cv

def writedown_step(num, title, pts, say, hold=6.0):
    """Held 'Write this down' card. say: list of sentences, read slowly (build.py slows these)."""
    st = S(say, lambda: writedown(num, title, pts), hold=hold, pause=0.8)
    st['slow'] = True
    return st

def quiz_frame(num, title, question, n=None, total=8, answer=None, left=None, right=None, qsize=34, label='Pause and predict'):
    cv = frame(num, title, YELLOW)
    cv.text((80, 160), label, 'b', 30, YELLOW)
    rich(cv, 80, 210, question, qsize, 1420 if n is not None else 1760)
    if left: left(cv)
    if right: right(cv)
    if n is not None:
        countdown(cv, (1730, 280), n, total)
    if answer:
        callout(cv, answer[0], 'Answer', answer[1], GREEN, size=answer[2] if len(answer) > 2 else 30)
    return cv

def predict_steps(num, title, question, q_say, answer, a_say, total=8, visual=None, answer_box=(80, 560, 1860, 960), qsize=36, asize=32):
    """Full pause-and-predict sequence: question, silent countdown, answer reveal.
    visual(cv) can draw extra context (a table, code) under the question."""
    q = lambda n=None, ans=False: quiz_frame(num, title, question, n=n, total=total, qsize=qsize, left=visual,
                                             answer=(list(answer_box), answer, asize) if ans else None)
    return ([S(q_say, lambda: q())] + countdown_steps(lambda k: q(k), total) +
            [S(a_say, lambda: q(ans=True), hold=1.0)])

def mistake(num, title, wrong, right, why):
    """wrong/right: rich text strings or callables(cv) drawing inside their panels."""
    cv = frame(num, 'Common mistake: ' + title, RED)
    cv.rect([60, 150, 940, 840], fill=hexa(RED, 16), outline=RED, width=2, r=16)
    cv.text((90, 172), 'WRONG', 'b', 28, RED)
    cv.rect([980, 150, 1860, 840], fill=hexa(GREEN, 16), outline=GREEN, width=2, r=16)
    cv.text((1010, 172), 'RIGHT', 'b', 28, GREEN)
    if callable(wrong): wrong(cv)
    else: rich(cv, 90, 230, wrong, 32, 820)
    if callable(right): right(cv)
    else: rich(cv, 1010, 230, right, 32, 820)
    cv.rect([60, 865, 1860, 1010], fill=PANEL, outline=BORDER, width=2, r=14)
    rich(cv, 90, 890, why, 29, 1740)
    return cv

def table(cv, box, header, rows, widths=None, size=28, hl_row=None, colors=None, upto=None, title=None):
    """Generic table. widths: fractions. colors: {(r,c): color}. upto: only draw first n rows (animate fills).
    hl_row: index of the highlighted (current) row. Returns bottom y."""
    x0, y0, x1, y1 = box
    if title: y0 = panel(cv, box, title) - 10
    n = len(header); widths = widths or [1 / n] * n
    xs = [x0]
    for w in widths: xs.append(xs[-1] + w * (x1 - x0))
    rh = size * 2.1
    cv.rect([x0, y0, x1, y0 + rh], fill='#1F3560', r=10)
    for i, h in enumerate(header):
        rich(cv, xs[i] + 16, y0 + rh * 0.24, h, size, xs[i + 1] - xs[i] - 24, kind='b')
    y = y0 + rh + 6
    colors = colors or {}
    for j, row in enumerate(rows):
        if upto is not None and j >= upto: break
        hgt = max(rh, max(rich_height(cv, str(c), size, xs[i + 1] - xs[i] - 32) for i, c in enumerate(row)) + size * 0.6)
        fill = PANEL if j % 2 == 0 else PANEL2
        if j == hl_row:
            cv.rect([x0, y, x1, y + hgt - 4], fill=hexa(YELLOW, 30), outline=YELLOW, width=3, r=10)
        else:
            cv.rect([x0, y, x1, y + hgt - 4], fill=fill, r=10)
        for i, c in enumerate(row):
            rich(cv, xs[i] + 16, y + size * 0.3, str(c), size, xs[i + 1] - xs[i] - 32, color=colors.get((j, i), TEXT))
        y += hgt
    return y

def summary_frame(num, rows, header=('Concept', 'Meaning', 'Watch out'), widths=(0.22, 0.46, 0.32), size=26):
    def f():
        cv = frame(num, 'Summary of the lesson')
        colors = {(j, 0): BLUE for j in range(len(rows))}
        colors.update({(j, 2): YELLOW for j in range(len(rows))})
        table(cv, [60, 150, 1860, 1010], list(header), rows, widths=list(widths), size=size, colors=colors)
        return cv
    return f

def tips_steps(num, tips, says):
    return bullet_steps(num, 'Exam tips', tips, says, size=32)

def end_quiz(section, questions, total=8):
    """questions: list of (question_rich, q_say_list, answer_rich, a_say_list). Returns steps.
    Slide numbers are section.1, section.2 ..."""
    steps = []
    for i, (q, qs, a, as_) in enumerate(questions):
        if i == 0: qs = ['Now a short end quiz. Pause the video if you need more time.'] + list(qs)
        steps += predict_steps(f'{section}.{i + 1}', f'End quiz: question {i + 1} of {len(questions)}', q, qs, a, as_,
                               total=total, answer_box=(80, 520, 1860, 900), qsize=38, asize=34)
    return steps

def flashcards_step(num, fname, covers, next_text=None):
    def f():
        cv = frame(num, 'Flashcards')
        rich(cv, 80, 200, f'[[k:{len(FLASHCARDS)} flashcards]] for this lesson are in the file:', 36, 1700)
        cv.rect([80, 290, 1840, 380], fill=PANEL, outline=BLUE, width=2, r=14)
        cv.text((110, 335), fname, 'mb', 34, BLUE, anchor='lm')
        rich(cv, 80, 440, 'Import format: [[y:~]] between term and definition, [[y:*]] between cards. Covers: ' + covers, 34, 1760)
        if next_text: rich(cv, 80, 760, next_text, 34, 1760, color=MUTED)
        return cv
    return S(['The flashcards for this lesson are in the text file that came with this video.',
              'Review them tonight, and again in two days. That spacing is what makes it stick.',
              'That is the end of this lesson.'], f, hold=3.0, pause=1.0)
