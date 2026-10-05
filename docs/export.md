# Exporting

Owner only; rejected photos are never exported. Code: `hub/export/routes.py`. Two targets:

| Target | You get |
|---|---|
| `full` | The camera file, untouched: full quality, tags and capture date intact, no watermark, no mark. A RAW-only photo gives the JPEG embedded in the RAW. |
| `small` | 2400 px on the long edge (`REDUCED_EDGE`, the one reduced size, same as guest downloads). Camera metadata stripped, the © tag added when Artist is set, the event's watermark and hidden mark if they're on. What this carries is in [security.md](security.md#what-a-download-carries). |

A zip of an event's photos (selected, or rated N stars and up) streams one photo at a time.

One photo has one Download menu in the loupe: Small (the `small` export; on a phone with https it opens the share sheet), the JPEG original, and the RAW original. The originals are the stored files as they are and also work for photos in the trash. A RAW-only photo adds "JPEG from the RAW" (the `full` export).

To publish to social media without the visible watermark, turn the event's watermark off, keep the hidden mark on, and download Small.

There is no direct upload. The Instagram and Google APIs need an OAuth app, stored tokens and their review processes, which is more to maintain than a download.
