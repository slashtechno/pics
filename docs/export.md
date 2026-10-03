# Exporting to Google Photos and Instagram

Owner only; rejected photos are never exported. Code: `hub/export/routes.py`.

| Destination | Target | You get |
|---|---|---|
| Google Photos | `full` | The camera JPEG, untouched: full quality and capture date. A RAW-only photo gives the JPEG embedded in the RAW. |
| Instagram | `instagram` | 2048 px on the long edge, camera metadata removed, the event's watermark if it's on. Instagram recompresses, and crops anything outside 4:5 to 1.91:1. |

A zip of an event's photos (selected, or rated N stars and up) streams one photo at a time. A single photo can be sent from a phone's share sheet straight into the Instagram or Google Photos app where the browser supports file sharing (needs https).

There is no direct upload. Google's and Instagram's APIs need an OAuth app, stored tokens and their review processes, which is more to maintain than a download.
