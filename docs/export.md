# Exporting

Only you can export. One file downloads as itself, several as a zip that streams one photo at a time. Code: `hub/export/routes.py`.

| Choice | You get |
|---|---|
| RAW | The stored file, untouched. |
| JPEG, nothing below turned on | The camera file as stored: full quality, with its metadata. |
| JPEG with Reduce, Watermark or Hidden mark | Drawn again, without the camera's metadata. Sizes and tags: [security.md](security.md#what-a-download-carries). |

- The three JPEG switches start from the event's settings, but changing them here changes only this export.
- Rejected photos and files in the trash are never exported. To get one back, change its decision and apply.
- A photo without a RAW is skipped when you export only RAWs.
- "Rated N+ stars" counts a photo you haven't rated as 3.
- Where the browser can hand a file to another app (mostly phones, and only over https), a single JPEG also gets a Share button.

## Photos kept as RAW only

They export, and are shared, as the JPEG the camera embeds in the RAW. On a Nikon Z 30 that is full resolution with the camera's look, but compressed harder: it keeps about 86% of the fine texture of the camera JPEG at 100%, and the difference doesn't show at the 2400 px guests download. Cameras embed it without EXIF, so an untouched export copies the RAW's orientation, capture time, camera, serial number and GPS onto it.

There is no direct upload to Instagram or Google Photos: their APIs need an OAuth app, stored tokens and a review, which is more to maintain than a download.
