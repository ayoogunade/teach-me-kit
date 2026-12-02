"""teachkit build tool.

Usage:  python3 <repo>/teachkit/build.py <lesson_dir> <command> [args]
(run setup.sh once first; it installs packages and downloads the voice model and fonts)

<lesson_dir>/lesson.py must (copy <repo>/example/lesson.py to start):
    from cards import *
    META = dict(id='PDC4', title='UNIX Processes', out_name='PDC4_UNIX_Processes',
                course='CMPT 332 Operating Systems',   # footer text; any course or '' for personal topics
                subtitle='CMPT 332 Operating Systems  |  ...',
                voice=None,              # None = random male/female pick, saved in build/voice.txt
                speak=[(r'regex', 'replacement'), ...])   # optional extra pronunciation fixes (audio only)
    ... then call scene(...) and card(...) to add scenes and flashcards.

Commands
    estimate        word count and estimated length (run BEFORE tts; aim for <= 25 min)
    list            one line per step: scene, step, first sentence
    preview s:i ... render those steps to build/preview_s_i.png (look at them with Read)
    tts             synthesize narration (cached per sentence; safe to re-run)
    render          tts + frames + encode + assemble + flashcards + check  (run in background)
    check           ffprobe streams/chapters, em-dash scan, save 4 check frames to build/check/
After editing a scene, delete build/scenes/sceneNN.mp4 and its frames (build/frames/sNN_*) or run
`clean NN` so only that scene re-renders.
    clean NN ...    remove cached frames and encoded video for those scene numbers
"""
import sys, os, re, json, hashlib, subprocess, random, importlib.util, glob, time
KIT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, KIT)
import numpy as np, soundfile as sf

MODELS = os.environ.get('TEACHKIT_MODELS', os.path.expanduser('~/.cache/teachkit/models'))
VOICES = ['af_heart', 'af_bella', 'bf_emma', 'am_michael', 'am_fenrir', 'bm_george']
SR = 24000; FPS = 30; GAP = 0.32; LEAD = 0.2
WPS = 2.55   # measured kokoro words per second at speed 1.0 (estimate only)

LD = os.path.abspath(sys.argv[1]); CMD = sys.argv[2] if len(sys.argv) > 2 else 'estimate'
B = LD + '/build'; TTS = B + '/tts'; FR = B + '/frames'; SC = B + '/scenes'; OUT = LD + '/out'
for d in (TTS, FR, SC, OUT): os.makedirs(d, exist_ok=True)
sys.path.insert(0, LD)

import draw, cards
spec = importlib.util.spec_from_file_location('lesson', LD + '/lesson.py')
lesson = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lesson)
META = lesson.META
draw.configure(f"{META['id']}  {META['title']}", META.get('course', ''))
SCENES = cards.SCENES
NAME = META['out_name']

def voice():
    if META.get('voice'): return META['voice']
    p = B + '/voice.txt'
    if not os.path.exists(p): open(p, 'w').write(random.choice(VOICES))
    return open(p).read().strip()
VOICE = voice()
LANG = 'en-gb' if VOICE.startswith('b') else 'en-us'

BASE_SPEAK = [
    (r'\b([A-Z]{3,4}) (\d{3})\b', lambda m: ' '.join(m.group(1)) + ' ' + ' '.join(m.group(2))),   # course codes: CMPT 332 -> C M P T 3 3 2
    (r'\b([A-Z]{2,4})(\d)\b', lambda m: ' '.join(m.group(1)) + ' ' + m.group(2)),   # PDC4 -> P D C 4
    (r'\b([PLT])(\d+)\b', r'\1 \2'),
    (r'\bPCB\b', 'P C B'), (r'\bPCBs\b', 'P C Bs'), (r'\bI/O\b', 'I O'), (r'\bUNIX\b', 'Unix'),
    (r'\bCPU\b', 'C P U'), (r'\bOS\b', 'O S'), (r'\bPID\b', 'P I D'), (r'\bRAM\b', 'ram'),
    (r'\b[Cc]obegin\b', 'co-begin'), (r'\b[Cc]oend\b', 'co-end'), (r'\b[Gg]oto\b', 'go to'),
]
def speak_text(t):
    for a, b in list(META.get('speak', [])) + BASE_SPEAK: t = re.sub(a, b, t)
    return t.replace('*', '').replace('_', ' ')

def speed(st): return 0.92 if st.get('slow') else 1.0
def key(t, sp): return hashlib.md5(f'{VOICE}|{sp}|{speak_text(t)}'.encode()).hexdigest()

def sentences():
    seen = {}
    for sc in SCENES:
        for st in sc['steps']:
            for s in st['say']: seen[(s, speed(st))] = 1
    return list(seen)

# ------------------------------------------------------------------ estimate / list
def estimate():
    words = sum(len(s.split()) for s, _ in sentences())
    nsent = sum(len(st['say']) for sc in SCENES for st in sc['steps'])
    holds = sum(st['hold'] + (st['pause'] if st['say'] else 0) + (LEAD if st['say'] else 0) for sc in SCENES for st in sc['steps'])
    t = words / WPS + nsent * GAP + holds
    print(f'{len(SCENES)} scenes, {sum(len(sc["steps"]) for sc in SCENES)} steps, {nsent} sentences, {words} words')
    print(f'estimated length {int(t // 60)}:{int(t % 60):02}  (cap is 25:00; trim if over)')
    for i, sc in enumerate(SCENES):
        w = sum(len(s.split()) for st in sc['steps'] for s in st['say'])
        h = sum(st['hold'] for st in sc['steps'])
        print(f'  scene {i:02} {sc["chapter"] or "(cont.)"}: ~{(w / WPS + h) / 60:.1f} min')

def listing():
    for si, sc in enumerate(SCENES):
        for j, st in enumerate(sc['steps']):
            print(si, j, (st['say'][0] if st['say'] else '(silent)')[:80])

# ------------------------------------------------------------------ tts
def do_tts():
    # fp32 model + 2 intra-op threads is ~3.7x faster than the int8 model on this CPU (int8 lacks fast kernels here)
    import onnxruntime as ort
    from kokoro_onnx import Kokoro
    so = ort.SessionOptions(); so.intra_op_num_threads = os.cpu_count() or 2; so.inter_op_num_threads = 1
    model = f'{MODELS}/kokoro-v1.0.onnx' if os.path.exists(f'{MODELS}/kokoro-v1.0.onnx') else f'{MODELS}/kokoro-v1.0.int8.onnx'
    k = Kokoro.from_session(ort.InferenceSession(model, so, providers=['CPUExecutionProvider']), f'{MODELS}/voices-v1.0.bin')
    todo = [(s, sp) for s, sp in sentences() if not os.path.exists(f'{TTS}/{key(s, sp)}.wav')]
    t0 = time.time()
    for i, (s, sp) in enumerate(todo):
        p = f'{TTS}/{key(s, sp)}.wav'
        a, sr = k.create(speak_text(s), voice=VOICE, speed=sp, lang=LANG)
        a = np.asarray(a, dtype=np.float32)
        nz = np.where(np.abs(a) > 0.01)[0]
        if len(nz): a = a[max(0, nz[0] - 600): nz[-1] + 1200]
        sf.write(p + '.tmp.wav', a, sr); os.rename(p + '.tmp.wav', p)
        if i % 20 == 0: print(f'tts {i + 1}/{len(todo)}  {time.time() - t0:.0f}s', flush=True)
    print('TTS DONE', flush=True)

# ------------------------------------------------------------------ timeline
def timeline():
    t = 0.0; steps = []; cues = []; chapters = []
    for si, sc in enumerate(SCENES):
        if sc['chapter']: chapters.append((sc['chapter'], t))
        for j, st in enumerate(sc['steps']):
            start = t; cur = start + (LEAD if st['say'] else 0); sents = []
            for n, s in enumerate(st['say']):
                info = sf.info(f'{TTS}/{key(s, speed(st))}.wav'); d = info.frames / info.samplerate
                sents.append((s, cur, d, speed(st))); cues.append((cur, cur + d, s))
                cur += d + (GAP * (1.6 if st.get('slow') else 1) if n < len(st['say']) - 1 else 0)
            end = cur + (st['pause'] if st['say'] else 0) + st['hold']
            nfr = max(1, round((end - start) * FPS))
            steps.append(dict(scene=si, idx=j, start=start, dur=nfr / FPS, nfr=nfr, sents=sents))
            t = start + nfr / FPS
    return steps, cues, chapters, t

# ------------------------------------------------------------------ frames (2 processes)
def _frame(args):
    si, j = args
    p = f'{FR}/s{si:02}_{j:03}.png'
    if not os.path.exists(p):
        SCENES[si]['steps'][j]['draw']().out(p + '.tmp.png'); os.rename(p + '.tmp.png', p)
    return p

def render_frames():
    from multiprocessing import Pool
    jobs = [(si, j) for si, sc in enumerate(SCENES) for j in range(len(sc['steps']))]
    with Pool(2) as pool:
        for n, _ in enumerate(pool.imap_unordered(_frame, jobs)):
            if n % 50 == 0: print(f'frames {n}/{len(jobs)}', flush=True)
    print('FRAMES DONE', flush=True)

# ------------------------------------------------------------------ encode (still frames held, 2 scenes at a time)
def encode_scenes():
    steps, *_ = timeline(); procs = []
    for si in range(len(SCENES)):
        out = f'{SC}/scene{si:02}.mp4'
        if os.path.exists(out): continue
        ss = [s for s in steps if s['scene'] == si]
        lst = f'{SC}/scene{si:02}.txt'
        with open(lst, 'w') as f:
            for s in ss: f.write(f"file '{FR}/s{si:02}_{s['idx']:03}.png'\nduration {s['dur']:.6f}\n")
            f.write(f"file '{FR}/s{si:02}_{ss[-1]['idx']:03}.png'\n")
        total = sum(s['nfr'] for s in ss); tmp = f'{SC}/scene{si:02}.tmp.mp4'
        # Duplicate frames at the output (-fps_mode cfr), not with the fps filter: the filter queues every copy of a
        # long-held slide at once (a 20 s slide = 600 frames, ~3.4 GB) and gets OOM-killed. Same output, ~250 MB.
        cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', lst, '-vf', 'format=yuv420p',
               '-fps_mode', 'cfr', '-r', str(FPS), '-frames:v', str(total), '-c:v', 'libx264', '-preset', 'veryfast',
               '-tune', 'stillimage', '-crf', '20', '-pix_fmt', 'yuv420p', '-threads', '1', tmp]
        procs.append((subprocess.Popen(cmd), tmp, out, si))
        while len([p for p in procs if p[0].poll() is None]) >= 2: time.sleep(0.5)
    for p, tmp, out, si in procs:
        if p.wait() != 0: sys.exit(f'scene {si} encode FAILED')
        os.rename(tmp, out)
    print('ENCODE DONE', flush=True)

def fmt(t):
    ms = int(round(t * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f'{h:02}:{m:02}:{s:02},{ms:03}'

def assemble():
    steps, cues, chapters, total = timeline()
    audio = np.zeros(int(round(total * SR)) + SR, dtype=np.float32)
    for st in steps:
        for s, start, d, sp in st['sents']:
            a, _ = sf.read(f'{TTS}/{key(s, sp)}.wav', dtype='float32')
            i = int(round(start * SR)); audio[i:i + len(a)] += a
    sf.write(f'{B}/narration.wav', audio[:int(round(total * SR))], SR)
    out_cues = []
    def split(a, b, s):
        if len(s) <= 100: out_cues.append((a, b, s)); return
        w = s.split(' '); mid = len(s) / 2; best = None
        for k in range(1, len(w)):
            left = ' '.join(w[:k]); score = abs(len(left) - mid) - (12 if left.endswith((',', ':', ';', '.')) else 0)
            if best is None or score < best[0]: best = (score, k)
        l, r = ' '.join(w[:best[1]]), ' '.join(w[best[1]:]); m = a + (b - a) * len(l) / (len(l) + len(r))
        split(a, m, l); split(m, b, r)
    for a, b, s in cues: split(a, b, s.replace('*', '').replace('_', ' '))
    srt = f'{OUT}/{NAME}.srt'
    with open(srt, 'w') as f:
        for i, (a, b, s) in enumerate(out_cues, 1): f.write(f'{i}\n{fmt(a)} --> {fmt(b)}\n{s}\n\n')
    with open(f'{B}/chapters.txt', 'w') as f:
        f.write(f";FFMETADATA1\ntitle={META['id']} {META['title']}\n")
        for i, (name, t0) in enumerate(chapters):
            t1 = chapters[i + 1][1] if i + 1 < len(chapters) else total
            f.write(f'[CHAPTER]\nTIMEBASE=1/1000\nSTART={int(t0 * 1000)}\nEND={int(t1 * 1000)}\ntitle={name}\n')
    with open(f'{SC}/all.txt', 'w') as f:
        for si in range(len(SCENES)): f.write(f"file '{SC}/scene{si:02}.mp4'\n")
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', f'{SC}/all.txt', '-c', 'copy', f'{B}/video.tmp.mp4'], check=True)
    os.rename(f'{B}/video.tmp.mp4', f'{B}/video.mp4')
    out = f'{OUT}/{NAME}.mp4'
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', f'{B}/video.mp4', '-i', f'{B}/narration.wav', '-i', srt,
                    '-i', f'{B}/chapters.txt', '-map', '0:v', '-map', '1:a', '-map', '2:s', '-map_metadata', '3', '-map_chapters', '3',
                    '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k', '-c:s', 'mov_text', '-metadata:s:s:0', 'language=eng',
                    '-metadata:s:a:0', 'language=eng', '-movflags', '+faststart', out + '.tmp.mp4'], check=True)
    os.rename(out + '.tmp.mp4', out)
    # flashcards
    fc = '*'.join(f'{t.strip()}~{d.strip()}' for t, d in cards.FLASHCARDS)
    open(f'{OUT}/{NAME}_flashcards.txt', 'w').write(fc.replace('\n', ' '))
    json.dump(dict(voice=VOICE, total=total, chapters=chapters), open(f'{B}/summary.json', 'w'))
    print(f'voice {VOICE}  length {int(total // 60)}:{int(total % 60):02}  flashcards {len(cards.FLASHCARDS)}')
    for name, t0 in chapters: print(f'  {int(t0 // 60)}:{int(t0 % 60):02} {name}')
    print('ASSEMBLE DONE', flush=True)

def check():
    out = f'{OUT}/{NAME}.mp4'; problems = []
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type', '-of', 'csv=p=0', out], capture_output=True, text=True).stdout.split()
    for need in ('video', 'audio', 'subtitle'):
        if need not in r: problems.append(f'missing {need} stream')
    nch = subprocess.run(['ffprobe', '-v', 'error', '-show_chapters', '-of', 'csv=p=0', out], capture_output=True, text=True).stdout.strip().count('\n') + 1
    for p in [f'{OUT}/{NAME}.srt', f'{OUT}/{NAME}_flashcards.txt', LD + '/lesson.py']:
        if '—' in open(p).read(): problems.append(f'em-dash in {os.path.basename(p)}')
    if not cards.FLASHCARDS: problems.append('no flashcards (use card(term, definition))')
    steps, _, _, total = timeline()
    if total > 25 * 60: problems.append(f'length {total / 60:.1f} min is over the 25 min cap')
    os.makedirs(f'{B}/check', exist_ok=True)
    busiest = sorted(steps, key=lambda s: -len(' '.join(x[0] for x in s['sents'])))[:4]
    for s in busiest:
        t = s['start'] + s['dur'] / 2
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{t:.2f}', '-i', out, '-frames:v', '1', f"{B}/check/s{s['scene']:02}_{s['idx']:03}.png"])
    print(f'chapters {nch}; check frames in {B}/check/')
    print('CHECK OK' if not problems else 'CHECK PROBLEMS: ' + '; '.join(problems))

if __name__ == '__main__':
    if CMD == 'estimate': estimate()
    elif CMD == 'list': listing()
    elif CMD == 'preview':
        for a in sys.argv[3:]:
            si, j = map(int, a.split(':')); SCENES[si]['steps'][j]['draw']().out(f'{B}/preview_{si}_{j}.png')
            print(f'{B}/preview_{si}_{j}.png')
    elif CMD == 'tts': do_tts()
    elif CMD == 'clean':
        for n in sys.argv[3:]:
            n = int(n)
            for p in glob.glob(f'{FR}/s{n:02}_*.png') + glob.glob(f'{SC}/scene{n:02}.mp4'): os.remove(p)
        print('cleaned')
    elif CMD == 'render':
        # One render at a time per machine: parallel renders on a small CPU count thrash (about 3x slower overall).
        # Set TEACHKIT_PARALLEL=1 to skip the lock on a big machine.
        import fcntl
        lockf = open(os.path.join(os.path.dirname(MODELS), 'render.lock'), 'w')
        if not os.environ.get('TEACHKIT_PARALLEL'):
            try: fcntl.flock(lockf, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                print('another render is running; waiting for it to finish (this is normal, do not restart)', flush=True)
                fcntl.flock(lockf, fcntl.LOCK_EX)
        t0 = time.time(); do_tts(); print(f'[{time.time() - t0:.0f}s]')
        render_frames(); print(f'[{time.time() - t0:.0f}s]')
        encode_scenes(); print(f'[{time.time() - t0:.0f}s]')
        assemble(); check(); print(f'RENDER DONE in {time.time() - t0:.0f}s')
    elif CMD == 'check': check()
    else: sys.exit(__doc__)
