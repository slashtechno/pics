# Exporting

Owner only; rejected photos are never exported. Code: `hub/export/routes.py`. Two targets:

| Target | You get |
|---|---|
| `full` | The camera file, untouched — full quality, tags and capture date intact, no watermark, no mark. A RAW-only photo gives the JPEG embedded in the RAW (also untouched). |
| `small` | REDUCED_EDGE (2400) px on the long edge — the app's one reduced size, same as guest downloads. Camera metadata stripped, the © tag added when Artist is set (settings), the event's watermark if it's on (the lines — website, Instagram — are your choice per event), the event's hidden mark if it's on. |

A zip of an event's photos (selected, or rated N stars and up) streams one photo at a time. A single
photo can be sent from a phone's share sheet straight into another app where the browser supports
file sharing (needs https). Publishing to social media without the visible watermark: turn the
event's watermark off, keep the hidden mark on, export `small`.

There is no direct upload. The Instagram and Google APIs need an OAuth app, stored tokens and their
review processes — more to maintain than a download.