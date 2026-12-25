# Struffle guide

Topic in, finished video out. The AI you pick in Settings writes the script, Kokoro speaks it, whisper-cli times every word, Pexels or Pollinations supply visuals, and Remotion renders the video. This page covers the command line and the API; to install, see the [main README](../README.md).

## Setup
```bash
uv run struffle setup    # checks the tools, downloads models, builds the UI; safe to rerun
```
- Settings live in `.env` (see `.env.example`); the Settings page writes the same file. Without a Pexels key every scene uses AI images, which take about 45 s each on the free Pollinations tier.
- `channels.toml` and `topics.txt` are yours and stay out of git.

## Make clips
```bash
uv run struffle make "why walking is the most underrated exercise"   # one clip
uv run struffle make "..." --style bold-yellow --voice am_michael    # styles: warm, bold-yellow, clean-white
uv run struffle script "..."                                         # just print the script, fast check
./scripts/run_all.sh                                                          # every topic in topics.txt, unattended (Windows: scripts\run_all.cmd)
./scripts/run_all.sh --limit 5                                                # first 5 topics only
uv run struffle ideas --n 40 --theme "sleep"                         # add new topics to topics.txt
uv run struffle scout "morning habits" --channel my-channel           # popular YouTube videos on a subject, and which ideas to remake
uv run struffle strategy --channel my-channel                          # your best and worst videos, and new topics built on what works
```
`scout` needs a YouTube sign-in (below). It only reads: it never downloads, queues or posts anything. `strategy` also needs the YouTube Analytics API turned on in your Google Cloud project and at least 10 public videos. If you signed in before it existed, run `struffle auth` once more. It sends your video titles and numbers to the AI you chose. Both are also on the Ideas page, as "Find viral videos" and "Learn from my channel".

## Landscape videos (16:9), any topic
```bash
uv run struffle landscape "how the moon makes the tides" --minutes 3   # 1 to 10 minutes
```
The same steps as a Short, with wide footage and captions at the bottom. Output goes to `library/landscape/<topic>/`: the video and `post.txt`. Add a Pexels key in Settings first: without one, every scene is a free AI image at about a minute each.

## Hindi painting explainers (16:9)
In the app: choose Landscape, open Options and add the images.
```bash
uv run struffle paint "topic in Hindi or English" painting.jpg detail.jpg --notes facts.txt   # about 8 minutes
```
The AI looks at your images (pick a model that can see images) and picks a close-up for every line. `--minutes` sets the length (0.5-15), `--voice` is one of the fast but robotic `hm_omega`, `hm_psi`, `hf_alpha` (default) and `hf_beta`, or, if you have the optional `voice-lab` folder beside this one, the natural `Amit` and `Kavya`, which take about 3.5 minutes per minute of speech.
Use large images (3000 px or more) so close-ups stay sharp, and put researched facts in the notes file.
Output goes to `library/hindi/<story>/`: the video, `captions.srt`, `thumbnail.jpg` and `upload.txt` (title, description, tags and the other upload fields, then a list of facts to check). `<story>` is the images' folder name under `paintings/`.
To reword: edit `work/script.json` in that folder, delete the mp4, rerun the same command; only changed lines are voiced again.
Set `PAINT_HANDLE` in `.env` to show the channel handle.

## Episodes of your own series (9:16)
Have clips you made elsewhere, for example with an AI video tool? This joins them into one finished episode. It runs from the command line only.
```bash
uv run struffle episode episodes/my-series/ep01-the-paper-boat.md clip1.mp4 clip2.mp4 --music track.mp3
```
It puts your clips in order and adds the opening text, captions, a title card at the end (2 to 5 s, by length) and one music track (leave out `--music` for none). Captions use the storyboard's wording and the clips' timing.

The storyboard is a small text file. The first shot's on-screen text opens the video, and the last shot's is the title card:
```markdown
# S1 EP 01: The Paper Boat

**Lesson:** A small plan beats a big rush.
**Topic:** What a plan is

## Storyboard

### Shot 1 | 8 s
**On-screen text:** The boat sank twice.
- **MIA:** Why does it sink?
- **LEO:** Fold it slowly.

### Shot 2 | 8 s
**On-screen text:** Will it float?
- **MIA:** It floats!
```
Output goes to `library/episodes/<episode>/`: the video and `post.txt`. To redo an episode, delete its folder and run again. Set `SERIES_NAME`, `SERIES_HANDLE` and `SERIES_TAGS` in `.env` to use them in the title, description and tags. Your `episodes/` folder stays out of git.

## Where things go
- `library/<slug>/<short-name>.mp4`: the clip, named from the topic's key words (e.g. `drinking-glass-water-morning-wake.mp4`)
- `library/<slug>/post.txt`: separate TITLE, DESCRIPTION (ends with exactly 3 hashtags) and TAGS blocks, one per YouTube upload field
- `library/index.md`: one row per finished clip, for a quick morning review
- `library/failed.txt`: topics that failed and why. `run_all.sh` makes a second pass over them; rerun it to retry again (finished clips are skipped).
- If the Claude or Pexels limit is hit, the batch waits and continues by itself (Claude: up to 6 h, then it stops and can be rerun).
- A finished clip's folder holds only the video, `post.txt` and `script.json`; other working files (script, voice, captions, footage) are deleted once it renders.
  While a clip is unfinished they stay, so a rerun resumes where it stopped. To redo a finished clip, delete its folder and run again.

## Topics
`topics.txt`: one topic per line. Lines starting with `#` are skipped. Comment out or delete a topic to drop it.

## Tune the look
- Captions, hook, watermark, progress bar and music: `remotion/src/compositions/ClipVideo.tsx`
- Style presets and music volume: `STYLES` in `scripts/struffle/make.py`
- Writing rules (tone, length, endings): `SYSTEM` in `scripts/struffle/script.py`. Your channel's name and subject come from Settings.
- Live preview: `cd remotion && npx remotion studio`, then choose ClipVideo and paste a job's `props.json`.

## API and job queue
```bash
uv run struffle serve    # http://127.0.0.1:8765, localhost only; also starts the worker (one job at a time)
```
- Queue: `curl -X POST localhost:8765/jobs -H 'Content-Type: application/json' -d '{"template":"short","params":{"topic":"..."}}'` (the JSON header is required). `GET /templates` lists the inputs each template takes.
- Watch: `GET /jobs/<id>/events` (server-sent events), or `GET /jobs/<id>`. Finished videos are under `/files/` (read-only view of `library/`).
- Edit and redo: `PUT /jobs/<id>/script` with `{"lines": [...]}` (same number of lines), then `POST /jobs/<id>/rerender`. The old video moves to `library/_previous/`.
- Files: `POST /uploads?name=pic.jpg` with the raw file as the body and `Content-Type: application/octet-stream`; use the returned path in `params`.
- API jobs live in `library/api/<id>-<slug>/`; state is in `struffle.db`. Interactive docs: `/docs`.

## The UI
```bash
uv run struffle serve         # open http://127.0.0.1:8765 : Create, Library, Calendar, Ideas, Settings (press N for a new video)
cd ui && npm run build         # after changing the UI; the server shows ui/dist
cd ui && npm run dev           # while working on the UI: http://localhost:5173, proxies to the server on :8765
```
- "Import old videos" in the Library adds the finished folders you made with the CLI. They can be viewed and scheduled, not rerendered.
- The Library marks videos that are public on YouTube, also ones you uploaded by hand. It asks YouTube each time you open the page and matches by file size, so a changed title is fine but a re-edited file is not found. Use the status list to see only the posted or only the unposted ones. "To post" lists the videos you copied to `library/_to-post/`, in file name order (start the names with 01, 02, ...); the public ones stay in the list with their mark. The page remembers your filters and sort order.
- The Create preview shows hook, captions and style only (no footage or voice). The finished video plays in the normal player.
- `npm test` in `ui/` runs the calendar tests. `STRUFFLE_DB=/path/x.db uv run struffle serve --port 8766` runs a scratch server on another database.

## Publish and schedule (YouTube)
Channels live in `channels.toml` (handle, timezone, category, `made_for_kids`, language, slots). Uploads are always `private` with `publishAt`, so YouTube publishes them at that time and the Mac can sleep.
```bash
uv run struffle auth my-channel                   # once per channel: opens your browser, saves .secrets/tokens/my-channel.json
uv run struffle publish library/<job> --channel my-channel --at 2026-12-25T18:00   # no offset = the channel's timezone
uv run struffle publish library/<job> --channel my-channel --next-slot             # next free slot from `slots`
```
- Title, description and tags come from the job's `upload.txt` or `post.txt`. `thumbnail.jpg` and `captions.srt` are sent too when they exist. Paintings get both; for any video the upload window lets you pick your own image or a frame of the video (saved as `thumbnail.jpg`, the old one moves to `library/_previous/`), or leave it to YouTube. `POST /schedule/<upload id>/thumbnail` sends that file for a video that is already scheduled. Custom thumbnails need a verified YouTube account.
- API: `POST /jobs/<id>/schedule` with `{"channel": "...", "publish_at": "..."}`, `{"next_slot": true}`, or an instant upload `{"now": "private"}` (no publish time, you publish in Studio) / `{"now": "public", "confirm": true}` (the UI asks first; YouTube may keep it private if the Google project is unverified). The Calendar keeps to YouTube: `POST /schedule/sync` asks YouTube about every scheduled upload (deleted there = dropped, moved in Studio = updated, made public or unscheduled = no longer shown), `PATCH /schedule/<upload id>` with `{"publish_at": "2027-01-05T09:00"}` changes the time, and `DELETE /schedule/<upload id>` takes it off the schedule. That last one never deletes the video: it stays private in YouTube Studio. Add `"edits": {"title", "description", "tags", "category_id", "language", "made_for_kids"}` to change anything from the post file and channel defaults. In the UI: the two yellow buttons "Upload" and "Schedule and upload" (Calendar page, or a video in the Library) open a form with all of these fields (on the Calendar, drag a video to another day, use the pencil to change its time or thumbnail, the bin to remove it from the schedule, and "Refresh from YouTube" to re-check); "Schedule and upload" adds a date and a time, both empty until you pick them.
   `GET /schedule?from=2026-12-01&to=2027-01-01` lists uploads.
- A folder is never uploaded twice to the same channel (a failed upload can be retried). Check YouTube Studio before retrying one that stopped midway.
- Sign-in uses the client in `.secrets/client_secret.json` and needs its registered callback port (5678) free while you sign in. If the Google consent screen is in "Testing", tokens last 7 days: run `auth` again, or publish the consent screen.
- Uploads from a Google project that has not passed Google's API audit may be locked to private; they then never go public by themselves.

## Tests
`uv run pytest` here, `npm test` in `ui/`. AI, network, voice and render calls are faked. `uv run python tests/smoke.py` makes real videos without an AI. GitHub runs both on Mac, Windows and Linux after every push.
