# Struffle

[![Works on](https://github.com/Praveen1403/struffle/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/Praveen1403/struffle/actions/workflows/check.yml)

**Type a topic, get a finished video.** Struffle writes the script, records the voice-over, adds word-by-word captions, finds the footage, renders the video, and can schedule it on your YouTube channel.

It runs on your own computer. There is no website, no sign-up and no Struffle server: your videos, keys and YouTube sign-in stay with you. You work in a local web page, or in the terminal.

![The Create page: type a topic and press Make](docs/images/create.jpg)

## What you can do with it

| You want to | Use |
|---|---|
| Make a 25 to 47 second vertical Short from one sentence | **Create → Shorts** |
| Make a 1 to 10 minute widescreen video on any topic | **Create → Landscape** |
| Turn your own pictures of a painting into a narrated Hindi explainer | **Create → Landscape**, then add images under Options |
| Join your own clips into an episode, with captions, title card and music | `struffle episode` ([guide](docs/guide.md)) |
| Make a whole list of Shorts overnight | `./scripts/run_all.sh`, or `scripts\run_all.cmd` on Windows |
| Get new topics when you run out | **Ideas** |
| See which videos on a subject are popular, and which ideas suit your channel | **Ideas → Find viral videos** |
| Get topics based on what already worked on your channel | **Ideas → Learn from my channel** |
| Fix a line of the script and render again | Open the video in the **Library** |
| Upload now, or schedule for later | **Library** or **Calendar** |
| Move, retime or unschedule a video | **Calendar** |

## Features

**Making videos**
- Scripts from the AI you choose: free and local, your Claude plan, or your own API key.
- Voice-over made on your computer with Kokoro. No voice service to pay for.
- Captions timed to each spoken word, in three styles: warm, bold yellow and clean white.
- Real stock footage from Pexels, with AI images where nothing fits.
- Your own background music, if you add some.
- A queue that makes one video at a time, with live progress. An unfinished video picks up where it stopped.

**The Library**
- Every video with its title, description and tags, ready to copy.
- Search, sort and filter by type, channel or status. It remembers your choices.
- Marks the videos that are already public on YouTube, even ones you uploaded by hand.

**YouTube**
- Edit the title, description, tags, category, language and "made for kids" before uploading.
- Choose the thumbnail: a frame of the video, your own image, or YouTube's pick.
- Schedule by date and time. YouTube publishes it, so your computer can be off by then.
- Week and month calendar: drag a video to another day, or change its time or thumbnail.
- Several channels, each with its own timezone and settings.

**Safety**
- Uploads are private unless you pick Public and confirm it.
- It never deletes a video from YouTube.
- "Find viral videos" only reads public titles and numbers. It never downloads or copies anyone's video.

## How it works

```mermaid
flowchart LR
  A[Your topic] --> B[Script<br/>your AI]
  B --> C[Voice<br/>Kokoro]
  C --> D[Word timing<br/>whisper.cpp]
  D --> E[Footage<br/>Pexels or AI images]
  E --> F[Render<br/>Remotion]
  F --> G[Video and<br/>YouTube text]
  G -. if you want .-> H[Upload or<br/>schedule]
```

1. **Script.** Your AI writes a hook, short lines, and a title, description and tags.
2. **Voice.** Kokoro reads the lines aloud on your computer.
3. **Word timing.** whisper.cpp listens to the voice-over and notes when each word is said.
4. **Footage.** Each line gets a clip from Pexels, or an AI image.
5. **Render.** Remotion puts it all together into an MP4.
6. **Upload.** Only when you ask for it.

Everything you make is saved in the `library/` folder: each video with its title, description and tags.

![A finished Short in the Library, with its title, description and tags](docs/images/video.jpg)

This 42 second Short was made from one line, "why cats knead soft blankets". It took about 10 minutes, because without a Pexels key every scene is an AI image.

## Install

Pick your computer and run its commands in order. You need about 3 GB of free disk space.

- [Mac with Apple silicon](#mac-with-apple-silicon) (M1 or newer)
- [Mac with Intel](#mac-with-intel)
- [Windows](#windows)
- [Linux](#linux)

The last command downloads about 500 MB of voice and caption models. It is safe to run again.

### Mac with Apple silicon
Needs macOS 15 or newer. Open **Terminal**. If you don't have [Homebrew](https://brew.sh), install it first.

**1. Install the tools**
```bash
brew install git uv ffmpeg node whisper-cpp
```
**2. Get Struffle and set it up**
```bash
git clone https://github.com/Praveen1403/struffle.git
cd struffle
uv run struffle setup
```

### Mac with Intel
Needs macOS 15 or newer. Not sure which Mac you have? Open the Apple menu, then **About This Mac**: it shows "Intel" or "Apple M".

**1. Install [MacPorts](https://www.macports.org/install.php)** (Homebrew no longer has ready-made tools for Intel Macs), then open a new **Terminal** and install the tools
```bash
sudo port -bN install cmake ffmpeg nodejs22 npm10
curl -LsSf https://astral.sh/uv/install.sh | sh
```
**2. Build the caption tool**, [whisper.cpp](https://github.com/ggml-org/whisper.cpp)
```bash
git clone --depth 1 https://github.com/ggml-org/whisper.cpp
cmake -S whisper.cpp -B whisper.cpp/build -DBUILD_SHARED_LIBS=OFF -DGGML_METAL=OFF
cmake --build whisper.cpp/build -j --target whisper-cli
sudo mkdir -p /usr/local/bin && sudo cp whisper.cpp/build/bin/whisper-cli /usr/local/bin/
```
**3. Open a new Terminal**, then get Struffle and set it up
```bash
git clone https://github.com/Praveen1403/struffle.git
cd struffle
uv run struffle setup
```

### Windows
Needs Windows 10 or 11. Open **PowerShell** from the Start menu, not as administrator.

**1. Install [Scoop](https://scoop.sh)**, which installs the tools. Skip this if you have it.
```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
Invoke-RestMethod -Uri https://get.scoop.sh | Invoke-Expression
```
**2. Install the tools**
```powershell
scoop install git uv ffmpeg nodejs-lts whisper-cpp
```
**3. Get Struffle and set it up**
```powershell
git clone https://github.com/Praveen1403/struffle.git
cd struffle
uv run struffle setup
```

### Linux
These commands are for Ubuntu 24.04. Other systems need the same tools under their own package names.

**1. Install the tools**
```bash
sudo apt update && sudo apt install -y git curl ffmpeg cmake build-essential libnss3 libdbus-1-3 libatk1.0-0 libasound2t64 libxrandr2 libxkbcommon-dev libxfixes3 libxcomposite1 libxdamage1 libgbm-dev libcups2 libcairo2 libpango-1.0-0 libatk-bridge2.0-0
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash - && sudo apt install -y nodejs
curl -LsSf https://astral.sh/uv/install.sh | sh
```
**2. Build the caption tool**, [whisper.cpp](https://github.com/ggml-org/whisper.cpp)
```bash
git clone --depth 1 https://github.com/ggml-org/whisper.cpp
cmake -S whisper.cpp -B whisper.cpp/build -DBUILD_SHARED_LIBS=OFF
cmake --build whisper.cpp/build -j --target whisper-cli
sudo cp whisper.cpp/build/bin/whisper-cli /usr/local/bin/
```
**3. Open a new terminal**, then get Struffle and set it up
```bash
git clone https://github.com/Praveen1403/struffle.git
cd struffle
uv run struffle setup
```

## Start it

The same on every computer. Run it in the `struffle` folder, then open http://127.0.0.1:8765
```bash
uv run struffle serve
```
Open **Settings**, pick an AI and press **Test**. Then go to **Create**, type a topic and press **Make**. To stop Struffle, press Ctrl+C in the terminal.

## Update

Stop Struffle first. Then, in the `struffle` folder:
```bash
git pull
uv run struffle setup
```
Your videos, keys and settings stay as they are.

## Pick an AI

| Choice | What you need |
|---|---|
| Ollama | Free and local. Install [Ollama](https://ollama.com) and pull a model. Models of 8 GB or more write better scripts. |
| Claude command line | [Claude Code](https://code.claude.com), signed in. Uses your Claude plan. |
| Anthropic, OpenAI, Google Gemini, OpenRouter | Your own API key from that company. They bill you for use. |
| Custom address | Any server that speaks the OpenAI chat format, such as LM Studio. |

Painting videos need a model that can see images.

A free [Pexels key](https://www.pexels.com/api/) gives you real stock footage. Without one, every scene is an AI image, which is slower.

Keys are saved in the `.env` file on your computer. The app can replace or remove a key, but never shows it again.

## Connect YouTube (optional)

Every copy of Struffle uses its owner's own free Google Cloud project:

1. In the [Google Cloud console](https://console.cloud.google.com), make a project and turn on the **YouTube Data API v3**. For "Learn from my channel", also turn on the **YouTube Analytics API**.
2. Set up the **OAuth consent screen** and add your own Google account as a test user.
3. Create an **OAuth client** of type **Web application** with the redirect address `http://localhost:5678/`. Download its JSON file and save it as `.secrets/client_secret.json`. Never share or commit this file.
4. Edit `channels.toml`: your channel's handle, timezone, category, and an honest `made_for_kids`.
5. In **Settings**, press **Connect** next to the channel and sign in.

Good to know:
- While the consent screen is in "Testing", Google ends the sign-in after 7 days. Press **Reconnect** when that happens.
- YouTube may keep uploads from new, unaudited Google projects private.
- Custom thumbnails need a [verified YouTube account](https://www.youtube.com/verify).
- "Learn from my channel" needs at least 10 public videos.

## Your own music

Save a WAV file as `remotion/public/bgm.wav`, and new videos play it quietly in the background. Only use music you have the rights to.

## From the terminal

Everything also works without the web page:
```bash
uv run struffle make "why walking is the most underrated exercise"
```
```bash
uv run struffle landscape "how the moon makes the tides" --minutes 3
```
```bash
uv run struffle --help
```
The [guide](docs/guide.md) covers every command, the API, and how to change the look.

## What is in each folder

| Folder | What it holds |
|---|---|
| `scripts/` | All the Python code: `struffle/` has the commands, the queue and every step of making a video, and `run_all` makes a whole list of videos |
| `ui/` | The web page (React) |
| `remotion/` | The video layouts, captions and effects |
| `tests/` | Tests for the Python app |
| `docs/` | The [guide](docs/guide.md) and screenshots |
| `library/` | Everything you make: each video with its title, description, tags, script and thumbnail |

These are made on your computer and never go to git: `library/`, `models/`, `.env`, `.secrets/`, `channels.toml`, `topics.txt` and `struffle.db`.

## Privacy

Struffle collects nothing. The [privacy policy](PRIVACY.md) lists the services your computer talks to and what each one gets.

## Licence

Struffle's own code is [MIT](LICENSE). It builds on other work with its own terms:
- **[Remotion](https://www.remotion.dev/docs/license)** renders the videos. It is free for individuals and companies of up to 3 people. Larger companies need a paid Remotion licence.
- The caption and hook animations come from [OpenShorts](https://github.com/mutonby/openshorts), under the [MIT licence](remotion/LICENSE-openshorts).
- The Kokoro voice model is Apache 2.0, whisper.cpp and its model are MIT, and the Noto Serif font is under the SIL Open Font License.
- Footage comes from Pexels under the Pexels licence, and AI images from Pollinations.
