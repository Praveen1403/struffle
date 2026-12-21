# clipforge (My Channel)

Topic in, finished 9:16 Short out. Everything runs locally and for free:
Claude writes the script (through the `claude` CLI, using your Claude quota), Kokoro speaks it, whisper-cli times every word, Pexels or Pollinations supply visuals, and Remotion renders the video.

## One-time setup
1. `cp .env.example .env` (already done). Add a free Pexels key from https://www.pexels.com/api/ as `PEXELS_API_KEY=...`.
   Without a key every scene uses AI images, which take about 45 s each on the free Pollinations tier.
2. The `claude` CLI must be installed and signed in. Set `CLAUDE_MODEL` in `.env` to pick a model (empty = your CLI default).

## Make clips
```bash
uv run clipforge make "why walking is the most underrated exercise"   # one clip
uv run clipforge make "..." --style bold-yellow --voice am_michael    # styles: warm, bold-yellow, clean-white
uv run clipforge script "..."                                         # just print the script, fast check
./run_all.sh                                                          # every topic in topics.txt, unattended
./run_all.sh --limit 5                                                # first 5 topics only
uv run clipforge ideas --n 40 --theme "sleep"                         # add new topics to topics.txt
```

## Hindi painting explainers (16:9)
```bash
uv run clipforge paint "topic in Hindi or English" painting.jpg detail.jpg --notes facts.txt   # about 8 minutes
```
Claude looks at your images and picks a close-up for every line. `--minutes` sets the length (0.5-15), `--voice` is `Amit` (default) or `Kavya`, which run from `../voice-lab` and take about 3.5 minutes per minute of speech, or the fast but robotic `hm_omega`, `hm_psi`, `hf_alpha`, `hf_beta`.
Use large images (3000 px or more) so close-ups stay sharp, and put researched facts in the notes file.
Output goes to `jobs/hindi/<story>/`: the video, `captions.srt`, `thumbnail.jpg` and `upload.txt` (title, description, tags and the other upload fields, then a list of facts to check). `<story>` is the images' folder name under `paintings/`.
To reword: edit `work/script.json` in that folder, delete the mp4, rerun the same command; only changed lines are voiced again.
Set `PAINT_HANDLE` in `.env` to show the channel handle.

## My Series episodes (9:16)
```bash
uv run clipforge neural my-series/season-1/ep01-the-fifth-lunchbox.md clip1.mp4 clip2.mp4 clip3.mp4 clip4.mp4 --music track.mp3
```
Joins your finished clips in order, adds the opening text, captions, the title card (2 to 5 s, by length) and one music track (leave out `--music` for none). Captions use the storyboard's wording and the clips' timing. The prompts for the clips are in each episode file.
Output goes to `jobs/neural/<episode>/`: the video and `post.txt`. To redo an episode, delete its folder and run again. Set `NEURAL_HANDLE` in `.env` to name the channel in the description.
Only the opening text and title card are added; 7 other shots across the series have on-screen text to add by hand.
It is separate from daily habits and paintings: its own command, module, folder and handle.

## Where things go
- `jobs/<slug>/<short-name>.mp4`: the clip, named from the topic's key words (e.g. `drinking-glass-water-morning-wake.mp4`)
- `jobs/<slug>/post.txt`: separate TITLE, DESCRIPTION (ends with exactly 3 hashtags) and TAGS blocks, one per YouTube upload field
- `jobs/index.md`: one row per finished clip, for a quick morning review
- `jobs/failed.txt`: topics that failed and why. `run_all.sh` makes a second pass over them; rerun it to retry again (finished clips are skipped).
- If the Claude or Pexels limit is hit, the batch waits and continues by itself (Claude: up to 6 h, then it stops and can be rerun).
- A finished clip's folder holds only the video, `post.txt` and `script.json`; other working files (script, voice, captions, footage) are deleted once it renders.
  While a clip is unfinished they stay, so a rerun resumes where it stopped. To redo a finished clip, delete its folder and run again.

## Topics
`topics.txt`: one topic per line. Lines starting with `#` are skipped. Comment out or delete a topic to drop it.

## Tune the look
- Captions, hook, watermark, progress bar and music: `remotion/src/compositions/ClipVideo.tsx`
- Style presets and music volume: `STYLES` in `clipforge/make.py`
- Writing rules (tone, length, endings): `SYSTEM` in `clipforge/script.py`
- Live preview: `cd remotion && npx remotion studio`, then choose ClipVideo and paste a job's `props.json`.

## API and job queue
```bash
uv run clipforge serve    # http://127.0.0.1:8765, localhost only; also starts the worker (one job at a time)
```
- Queue: `curl -X POST localhost:8765/jobs -H 'Content-Type: application/json' -d '{"template":"short","params":{"topic":"..."}}'` (the JSON header is required). `GET /templates` lists the inputs each template takes.
- Watch: `GET /jobs/<id>/events` (server-sent events), or `GET /jobs/<id>`. Finished videos are under `/files/` (read-only view of `jobs/`).
- Edit and redo: `PUT /jobs/<id>/script` with `{"lines": [...]}` (same number of lines), then `POST /jobs/<id>/rerender`. The old video moves to `jobs/_previous/`.
- Files: `POST /uploads?name=pic.jpg` with the raw file as the body and `Content-Type: application/octet-stream`; use the returned path in `params`.
- API jobs live in `jobs/api/<id>-<slug>/`; state is in `struffle.db`. Interactive docs: `/docs`.

## The UI
```bash
uv run clipforge serve         # open http://127.0.0.1:8765 : Create, Library, Calendar, Ideas, Settings (press N for a new video)
cd ui && npm install && npm run build    # once, and after changing the UI; the server shows ui/dist
cd ui && npm run dev           # while working on the UI: http://localhost:5173, proxies to the server on :8765
```
- "Import old videos" in the Library adds the finished folders you made with the CLI. They can be viewed and scheduled, not rerendered.
- The Create preview shows hook, captions and style only (no footage or voice). The finished video plays in the normal player.
- `npm test` in `ui/` runs the calendar tests. `STRUFFLE_DB=/path/x.db uv run clipforge serve --port 8766` runs a scratch server on another database.

## Publish and schedule (YouTube)
Channels live in `channels.toml` (handle, timezone, category, `made_for_kids`, language, slots). Uploads are always `private` with `publishAt`, so YouTube publishes them at that time and the Mac can sleep.
```bash
uv run clipforge auth my-channel                   # once per channel: opens your browser, saves .secrets/tokens/my-channel.json
uv run clipforge publish jobs/<job> --channel my-channel --at 2026-12-25T18:00   # no offset = the channel's timezone
uv run clipforge publish jobs/<job> --channel my-channel --next-slot             # next free slot from `slots`
```
- Title, description and tags come from the job's `upload.txt` or `post.txt`. `thumbnail.jpg` and `captions.srt` are sent too when they exist (paintings).
- API: `POST /jobs/<id>/schedule` with `{"channel": "...", "publish_at": "..."}`, `{"next_slot": true}`, or an instant upload `{"now": "private"}` (no publish time, you publish in Studio) / `{"now": "public", "confirm": true}` (the UI asks first; YouTube may keep it private if the Google project is unverified). The Calendar keeps to YouTube: `POST /schedule/sync` asks YouTube about every scheduled upload (deleted there = dropped, moved in Studio = updated, made public or unscheduled = no longer shown), `PATCH /schedule/<upload id>` with `{"publish_at": "2027-01-05T09:00"}` changes the time, and `DELETE /schedule/<upload id>` takes it off the schedule. That last one never deletes the video: it stays private in YouTube Studio. Add `"edits": {"title", "description", "tags", "category_id", "language", "made_for_kids"}` to change anything from the post file and channel defaults. In the UI: the two yellow buttons "Upload" and "Schedule and upload" (Calendar page, or a video in the Library) open a form with all of these fields (on the Calendar, drag a video to another day, use the pencil to change its time, the bin to remove it from the schedule, and "Refresh from YouTube" to re-check); "Schedule and upload" adds a date and a time, both empty until you pick them.
   `GET /schedule?from=2026-12-01&to=2027-01-01` lists uploads.
- A folder is never uploaded twice to the same channel (a failed upload can be retried). Check YouTube Studio before retrying one that stopped midway.
- Sign-in uses the client in `.secrets/client_secret.json` and needs its registered callback port (5678) free while you sign in. If the Google consent screen is in "Testing", tokens last 7 days: run `auth` again, or publish the consent screen.
- Uploads from a Google project that has not passed Google's API audit may be locked to private; they then never go public by themselves.

## Tests
`uv run pytest`
