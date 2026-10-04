# Security

## Who sees what

A guest sees a photo only when all of these hold:

1. The event's share link is on.
2. You marked that photo **Shared**. Imported photos never are; rejecting a photo unshares it.
3. They either matched it (selfie or jersey number), or you turned on the event's gallery, which lists every shared photo.

They reach an event only by its share token (128 bits) and a photo only through a signed link from a search, valid for 7 days. Photo ids never appear in public URLs, so nobody can page through an event. The one place these rules live is `hub/share/access.py`.

Downloads have all camera metadata stripped (GPS, serial numbers), carry your watermark if the event has it on, are 2400 px unless you turn off "smaller downloads" for that event, and a hidden fingerprint if that event has the mark on. If an Artist name is set (settings page), downloads write it into EXIF Artist and © Copyright; "full" exports and on-screen views don't carry it — downloads are new files, so camera tags never survive a guest download. Selfies are embedded in memory and discarded; only the search's IP and result count are logged.

## Proving a photo is yours

Metadata can't: every social network strips it on upload. That's what the hidden ownership mark is
for — an invisible fingerprint, embedded in the image itself (event-specific; off by default,
per-event switch in Share). It rides guest downloads *and* small exports. If a guest re-uploads a
download as-is — including to Instagram, whose resize and recompression were measured — `pics verify
<file>` names the event. Limits, on purpose: it's not DRM. Screenshots, crops, rotations and small
contrast/saturation edits defeat it; the visible watermark is the deterrent, this is the evidence
for a takedown.

## Owner pages stay off the internet

| Layer | What it does |
|---|---|
| Public hostname | Should forward only `/e/…`, `/api/share/…` and static assets, 404 for the rest ([deploy.md](deploy.md)) |
| Hub | Refuses owner routes and login on any request carrying a proxy header (`CF-Connecting-IP`, `X-Forwarded-For`, …), unless `HUB_OWNER_OVER_INTERNET` is on |
| Login | One password (12+ characters), 5 tries a minute per IP, `SameSite=Strict` cookie (marked `Secure` only when `HUB_OWNER_OVER_INTERNET` is on, because owners log in over plain http on the LAN, where a `Secure` cookie is dropped), and same-origin checks on every change |

The hub never trusts `X-Forwarded-For` for a client's address: it can be forged to look like a LAN address.

Other defences: strict security headers and a hash-based CSP; no published API schema; rate limits on searches and downloads; a size and pixel limit on uploaded selfies; the container runs read-only as an unprivileged user.

## Alerts

Every event below is listed on the Security page. These also push an alert through [Apprise](https://github.com/caronc/apprise/wiki) (Discord, Telegram, email and about 100 more) to the URLs in `HUB_ALERT_URLS`, at most once per kind per 30 minutes:

| Alert | When |
|---|---|
| Canary link opened | Someone used a share link that exists only in the database (below) |
| Login from a new IP | First successful login from an address |
| Failed logins | 5 within 15 minutes |
| Link guessing | 30 invalid share or photo links within an hour |

Heavy guest downloads are recorded on the Security page but don't alert: bulk downloads are what a
shared gallery is for, and an alert on them would be noise.

The rules are the `RULES` table in `hub/security/log.py`.

### The canary

The hub creates one decoy event, with a live-looking share link that is never shown or handed out. Anyone who opens it read the database or a backup of it. It's hidden from your event list.

## Biometric data

Face embeddings of everyone photographed are stored in the hub's database. Some places regulate this (Illinois' BIPA, the EU's GDPR). Keep the database private, and delete an event in pics when you no longer share it: that hides it everywhere at once, moves its photos to the trash, and deletes them for good when the trash empties — its faces and previews go with it (docs/storage.md).

A shared photo a guest can reach is served from the importer's preview until its file finishes uploading, then from the copy the importer stored. So sharing does **not** wait for an upload, and a guest never sees more than the file the owner shared — a pending photo that never arrives simply shows the preview.
