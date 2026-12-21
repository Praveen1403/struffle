# Privacy policy for Struffle

Last updated: 21 December 2026

Struffle is a personal tool that runs only on its owner's computer. This page says what it does with data. The short version: it collects nothing, and it sends nothing to the developer or to anyone else except YouTube.

## Who uses it
Only the owner, with the owner's own YouTube channels. It is not offered to other people, and nobody else is asked to sign in.

## What Google data it uses
When the owner signs in, Google asks for permission for these scopes:
- `https://www.googleapis.com/auth/youtube.upload`: to upload the owner's videos.
- `https://www.googleapis.com/auth/youtube.force-ssl`: to add captions and set thumbnails on those videos.

Struffle uses this access only to upload the owner's own videos, set their title, description, tags, thumbnail and captions, and set a publish time. It does not read the owner's other videos, comments, subscribers or analytics.

## Where the data goes
- The sign-in token is saved in a file on the owner's computer. It is never uploaded, shown in the app, or put in the code.
- Videos and their text are sent only to YouTube, through Google's YouTube Data API.
- There is no developer server. The developer cannot see the owner's token, videos or channel.
- Struffle has no analytics, no ads and no tracking.
- Nothing is sold, shared or transferred to third parties.

## Google API Services User Data Policy
Struffle's use of information received from Google APIs follows the [Google API Services User Data Policy](https://developers.google.com/terms/api-services-user-data-policy), including its Limited Use requirements.

## Other services the owner's computer talks to
To make videos, Struffle may send a video topic or script text to a language model, ask Pexels for stock footage, or fetch fonts. None of these calls include Google account data.

## Keeping or removing data
The owner can delete the token file on their computer at any time, and can remove Struffle's access at https://myaccount.google.com/permissions. Removing access stops all uploads.

## Contact
Open an issue on this repository's GitHub page.
