"""Template lesson for teachkit. Copy this file to /home/claude/videos/<ID>/lesson.py and replace the content.
Every standard /teach-me part is shown once. Keep custom drawing to lesson-specific visuals.
Rich text marks: [[b:blue]] [[y:yellow]] [[r:red]] [[g:green]] [[m:mono]] [[k:bold]] [[u:muted]]
"""
from cards import *

META = dict(id='DEMO', title='Read and Write Sets', out_name='DEMO_Read_and_Write_Sets', course='CMPT 332 Operating Systems',
            subtitle='CMPT 332 Operating Systems  |  teachkit demo', voice=None,
            speak=[(r'\bR\(P\)', 'R of P'), (r'\bW\(P\)', 'W of P')])

# ---------------------------------------------------------------- 0 title
scene('Introduction', [
    S(['Welcome. This is a short demo of the shared lesson kit.',
       'It covers read sets and write sets in under two minutes.'],
      title_card('DEMO', 'Read and Write Sets', META['subtitle'],
                 ['Read set and write set', 'A worked table', 'One trap, one quiz'])),
])

# ---------------------------------------------------------------- 1 concept, bullets revealed one by one
ITEMS = ['[[b:Read set]] R(P): all data a process reads',
         '[[b:Write set]] W(P): all data a process writes',
         'Example: [[m:c := a + b]] has R = {a, b} and W = {c}']
SIDE = ([1180, 640, 1860, 960], 'Prof vs textbook', 'Same names in both. [[y:Bernstein]] uses these sets.', YELLOW)
scene('Read and write sets', bullet_steps('1.1', 'Read and write sets', ITEMS, [
    ['The read set of a process is all the data it reads during execution.'],
    ['The write set is all the data it writes.'],
    ['For example, c gets a plus b reads a and b, and writes c.'],
], side=SIDE) + [
    writedown_step('1.2', 'Read and write sets', ['R(P) = data P reads', 'W(P) = data P writes', '[[m:x := x + 2]]: R = {x}, W = {x}'],
                   ['Write this down.', 'R of P is the data P reads. W of P is the data P writes.',
                    'A statement like x gets x plus 2 has x in both sets.'], hold=4.0),
])

# ---------------------------------------------------------------- 2 custom animation: table filling row by row
ROWS = [['[[m:a := x + y]]', '{x, y}', '{a}'], ['[[m:b := a * 2]]', '{a}', '{b}'], ['[[m:x := x + 1]]', '{x}', '{x}']]
def tbl(k):
    def f():
        cv = frame('2.1', 'Worked example')
        table(cv, [80, 170, 1300, 700], ['Statement', 'R', 'W'], ROWS, widths=[0.5, 0.25, 0.25], size=32, upto=k, hl_row=k - 1)
        return cv
    return f
scene('Worked example', [
    S(['Let us fill in a table.', 'a gets x plus y reads x and y, and writes a.'], tbl(1)),
    S(['b gets a times 2 reads a, and writes b.'], tbl(2)),
    S(['x gets x plus 1 reads x and writes x.'], tbl(3), hold=0.5),
] + predict_steps('2.2', 'Pause and predict', 'Which variable appears in both [[m:R]] and [[m:W]] of [[m:x := x + 1]]?',
                  ['Pause and predict. Which variable is in both sets of the last statement?'],
                  '[[g:x]]. It is read on the right side and written on the left.',
                  ['x. It is read on the right and written on the left.'], total=5))

# ---------------------------------------------------------------- 3 trap card
scene('Common mistake', [
    S(['A common mistake is to leave the variable on the left out of the read set.',
       'If it also appears on the right, it is read too.'],
      lambda: mistake('3.1', 'left side only written?', 'For [[m:x := x + 1]]: R = {}, W = {x}',
                      'For [[m:x := x + 1]]: R = {x}, W = {x}', 'A variable on both sides is [[y:read and written]].'), hold=1.0),
])

# ---------------------------------------------------------------- 4 ending: summary, tips, quiz, flashcards
scene('Summary and quiz', [
    S(['Here is the summary.'], summary_frame('4.1', [['R(P)', 'Data P reads', 'Right side of :='],
                                                      ['W(P)', 'Data P writes', 'Left side, and maybe right too']]), hold=2.0),
] + tips_steps('4.2', ['Write R and W for every statement before testing anything.'],
               [['Exam tip: always write both sets for every statement first.']])
  + end_quiz('4', [('Q1. Give R and W for [[m:c := a + b]].', ['Question one. Give the read and write sets of c gets a plus b.'],
                    'R = {a, b}, W = {c}.', ['R is a and b. W is c.'])], total=5)
  + [flashcards_step('4.9', META['out_name'] + '_flashcards.txt', 'read sets, write sets.')])

card('Read set R(P)', 'All the data a process reads (uses) during execution')
card('Write set W(P)', 'All the data a process writes (changes) during execution')
