# Struffle

Struffle is a personal tool that makes YouTube Shorts and long videos on my own computer and schedules them to my own YouTube channels.

It is not a public service. There is no website, no sign-up and no server. It runs only on the owner's Mac, and it is used only with the owner's own YouTube channels.

## What it does
- Writes a short script, adds a voice-over and captions, and renders the video with Remotion.
- Keeps a queue of videos and shows them in a local web page (`http://127.0.0.1:8765`).
- Uploads finished videos to the owner's YouTube channel as **private** and sets a publish time, so YouTube publishes them later.

## YouTube access
Struffle asks Google for permission to upload videos and manage captions on the owner's own channels (`youtube.upload` and `youtube.force-ssl`). It uses that permission only to upload the owner's videos, set their title, description, thumbnail and captions, and set the publish time.

Read the [privacy policy](PRIVACY.md).

## Code
- `struffle/`: the app (Python package `clipforge`, the Remotion compositions in `struffle/remotion/`, the web UI in `struffle/ui/`). See [struffle/README.md](struffle/README.md) to run it.
- [PLAN.md](PLAN.md): the build plan.
