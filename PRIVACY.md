# Privacy policy for Struffle

Last updated: 24 December 2026

Struffle runs only on its owner's computer. The owner is whoever downloaded and runs that copy. This page says what it does with data. The short version: it collects nothing, and it sends nothing to the developer. Google account data goes only to Google, except your own video titles and numbers, which go to the AI you picked when you run the Strategist.

## Who uses it
Only the owner of each copy, with the owner's own YouTube channels and the owner's own Google project. There is no shared service, and nobody else is asked to sign in.

## What Google data it uses
When the owner signs in, Google asks for permission for these scopes:
- `https://www.googleapis.com/auth/youtube.upload`: to upload the owner's videos.
- `https://www.googleapis.com/auth/youtube.force-ssl`: to add captions and set thumbnails on those videos, and to search public YouTube videos.
- `https://www.googleapis.com/auth/youtube.readonly` and `https://www.googleapis.com/auth/yt-analytics.readonly`: to read how the owner's own videos did, for the Strategist.

Struffle uses this access to upload the owner's own videos, set their title, description, tags, thumbnail and captions, and set a publish time. Two commands read more, only when the owner runs them:
- **Scout** ("Find viral videos" on the Ideas page, or `struffle scout`) searches public YouTube videos. Their titles, links and view counts are kept on the owner's computer; ones older than 30 days are deleted at the next search, or when the Ideas page opens.
- **Strategist** ("Learn from my channel", or `struffle strategy`) reads the owner's video titles, publish dates, views, watch percentage, shares and subscribers gained per video. These numbers are not saved.

It does not read comments or who the subscribers are.

## Where the data goes
- The sign-in token is saved in a file on the owner's computer. It is never uploaded, shown in the app, or put in the code.
- Videos and their text are sent only to YouTube, through Google's YouTube Data API.
- There is no developer server. The developer cannot see the owner's token, videos or channel.
- Struffle has no analytics, no ads and no tracking. The voice engine it uses (Microsoft's ONNX Runtime) reports usage to Microsoft by default; Struffle turns that off.
- Nothing is sold, shared or transferred to third parties.

## Google API Services User Data Policy
Struffle's use of information received from Google APIs follows the [Google API Services User Data Policy](https://developers.google.com/terms/api-services-user-data-policy), including its Limited Use requirements.

## Other services the owner's computer talks to
To make videos, Struffle talks to these services. Only the Strategist sends Google account data, as described here.
- **The AI the owner picks in Settings** gets the video topic, the script text, the channel name and description, any fact notes, and for painting videos the painting images. Scout sends it the titles, channel names and views per day of the public videos it found. Strategist sends it the owner's video titles, publish dates and numbers. With Ollama, all of this stays on the owner's computer. With Claude, OpenAI, Google Gemini, OpenRouter or a custom address, that company's own privacy terms apply.
- **Pexels** gets search words for stock footage, and **Pollinations** gets image descriptions.
- **Google Fonts** serves the caption fonts.

API keys are saved in a file on the owner's computer. Each key is sent only to the service it belongs to, and the app never shows a saved key.

## Keeping or removing data
The owner can delete the token file on their computer at any time, and can remove Struffle's access at https://myaccount.google.com/permissions. Removing access stops all uploads.

## Contact
Open an issue on this repository's GitHub page.
