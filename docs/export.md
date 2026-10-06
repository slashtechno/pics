# Exporting

Owner only; rejected photos are never exported. The dialog opens on the picked photos, else the photo under the cursor; "Rated N+ stars" counts a photo you haven't rated as 3 (`Photo.stars`, the same rule the Best-first order uses). Code: `hub/export/routes.py`. One Export dialog serves the cull screen's header, the picked-photos bar and the loupe (the `E` key downloads the current photo's camera JPEG without asking). You choose the files, and for the JPEG how it comes out. One file downloads as itself, several as a zip that streams one photo at a time. Where the browser can hand a file to another app (phones, and desktop over https), a single JPEG also gets a Share button beside Download.

| Choice | You get |
|---|---|
| RAW | The stored file, never modified (nothing in pics changes a RAW). |
| JPEG, nothing below turned on | The camera file as stored: full quality, its tags and capture date kept. |
| JPEG with Reduce, Watermark or Hidden mark | Drawn again, which removes camera metadata (GPS, serial number) and adds your © tag when Artist is set. Reduce is 2400 px on the long edge at quality 85 (`REDUCED_EDGE`, the same size guests get); without it, full size at quality 95. What each carries is in [security.md](security.md#what-a-download-carries). |

The three JPEG switches start from the event's settings and are the export's own choice from there, so turning the event's watermark off isn't needed to export one without it. A photo with no RAW is skipped when you export only RAWs.

A photo kept as RAW only gives the JPEG the camera embedded in the RAW: full resolution, but compressed harder than a camera JPEG (about 86% of the fine texture on a Nikon Z 30, [storage.md](storage.md)). Cameras embed it with no EXIF, so pics copies the RAW's orientation, capture time, camera, serial number and GPS onto it without touching the pixels; when you ask for it drawn again, it is rotated upright instead.

A file in the trash isn't exported, and neither is a rejected photo. To get one back, change its decision and apply.

There is no direct upload. The Instagram and Google APIs need an OAuth app, stored tokens and their review processes, which is more to maintain than a download.
