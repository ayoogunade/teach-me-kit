# teach-me-kit

Shared renderer for Ayo's `/teach-me` lecture videos: narrated slides with soft (toggleable) captions, chapters, pause-and-predict countdowns, "Write this down" cards, an end quiz and a flashcards file. Works for any course or personal topic.

- `teachkit/draw.py`: canvas, rich text, code panel, graph, countdown ring
- `teachkit/cards.py`: the scene/step model and every standard card
- `teachkit/build.py`: estimate, preview, TTS, render, check
- `example/lesson.py`: template lesson that uses every standard card
- `setup.sh`: one-time setup (Python packages, voice model, fonts)

## Setup (once per machine or workspace)
```
git clone --depth 1 https://github.com/ayoogunade/teach-me-kit /home/claude/teach-me-kit
bash /home/claude/teach-me-kit/setup.sh
```
Needs Python 3 and ffmpeg. The voice model goes to `~/.cache/teachkit/models` (override with `TEACHKIT_MODELS`). It uses the fp32 `kokoro-v1.0.onnx`, which is about 3.7x faster than the int8 file on typical cloud CPUs.

## Making a lesson
1. `mkdir -p <work>/<ID>` and copy `example/lesson.py` there. Set `META`: `id`, `title`, `out_name`, `subtitle`, `course` (footer text, or `''` for a personal topic), `voice=None` for a random pick, and optional `speak` pronunciation fixes.
2. Write the content: `scene(chapter, steps)`, steps from `S(sentences, draw_fn)` and the builders in `cards.py` (`title_card`, `bullet_steps`, `definition_frame`, `writedown_step`, `predict_steps`, `mistake`, `table`, `summary_frame`, `tips_steps`, `end_quiz`, `flashcards_step`), and flashcards with `card(term, definition)`. Only write custom draw functions for topic-specific animations (tables filling in, traces, graphs).
3. `python3 <repo>/teachkit/build.py <work>/<ID> estimate`: keep it at or under 25:00 before any TTS.
4. `... list`, then `... preview s:i s:i ...` on the 4 to 6 busiest steps and look at the PNGs. Fix overlaps now.
5. `... render` in the background (`nohup ... > render.log 2>&1 &`) and poll the log. A 20 minute lesson renders in roughly 10 to 15 minutes on 2 CPUs. Renders queue: if another render is running on the machine, the log says so and this one waits its turn (set `TEACHKIT_PARALLEL=1` to skip the queue on a big machine).
6. The render ends with `check`, which must print `CHECK OK`. Look at the frames it saves in `build/check/`.
7. Output in `<work>/<ID>/out/`: `<out_name>.mp4` (captions + chapters inside), `<out_name>.srt`, `<out_name>_flashcards.txt` (`~` between term and definition, `*` between cards).

Re-render after an edit: `... clean NN` for each changed scene, then `render` again (TTS is cached per sentence).

Rich text marks: `[[b:blue]] [[y:yellow]] [[r:red]] [[g:green]] [[m:mono]] [[k:bold]] [[u:muted]]`.

Pronunciation: `META['speak']` adds regex fixes for the audio only; captions keep the written text. Built in: course codes like CMPT 332, IDs like PDC4, P1/L2/T3, PCB, I/O, UNIX, CPU, OS, PID, cobegin, coend, goto.

Style: 1920x1080, 30 fps, navy #10141E, Inter, blue accent, yellow for the current item, red for wrong, green for right. No em-dashes in on-screen text, narration or flashcards (`check` scans for them).
