# Security

## Who sees what

Each event has a visibility. The one place these rules live is `hub/share/access.py`:

| Visibility | What guests get |
|---|---|
| **Private** | Nothing, in any way — even a valid link, even photos you marked shared. |
| **Link only** | People holding the share link/QR see the photos you marked **Shared** (they arrive there by matching themselves, or via the event's gallery). |
| **Discoverable** | The link works *and* the event is listed on the public home page, reachable by its slug (e.g. `/e/championship-2026`) or any old slug aliases you keep. Set the slug in the Share panel; guests never need a token to arrive, only to see a photo. |

Within a visible event, a guest sees a photo only if you marked it **Shared** (rejecting unshares it). Photos are addressed only by signed links (valid 7 days); photo ids never appear in public URLs, so nobody can page through an event.

Downloads have all camera metadata stripped (GPS, serial numbers), carry your watermark if the event has it on, are 2400 px unless you turn off "smaller downloads" for that event, and a hidden fingerprint if that event has the mark on. If an Artist name is set (settings page), downloads write it into EXIF Artist and © Copyright; "full" exports and on-screen views don't carry it — downloads are new files, so camera tags never survive a guest download. Selfies are embedded in memory and discarded; only the search's IP and result count are logged.

## Proving a photo is yours

Metadata can't: every social network strips it on upload. That's what the hidden ownership mark is
for — an invisible fingerprint, embedded in the image itself (event-specific; off by default,
per-event switch in Share). It rides guest downloads *and* small exports. If a guest re-uploads a
download as-is — including to Instagram, whose resize and recompression were measured — `pics verify
<file>` names the event. Limits, on purpose: it's not DRM. Screenshots, crops, rotations and small
contrast/saturation edits defeat it; the visible watermark is the deterrent, this is the evidence
for a takedown.

## Exposure: two ports, no proxy rules

The hub has **no LAN logic, no proxy detection, no hostname or path rules**. It runs two apps:

| Port | Surface |
|---|---|
| `HUB_PORT` (8000) | Everything: cull UI, settings, apply, and `/api/auth/*`. Password-gated, rate-limited. |
| `HUB_PUBLIC_PORT` (8001) | The guest surface only: `/e/…`, `/api/share/…`, `/api/discoverable`, static files. No owner or login route is even compiled in. |

So "owner pages stay off the internet" is structural, not a config detail: give your tunnel
`http://pics:8001` and it can only ever serve guest pages, whatever it forwards — one hostname and
one service in Cloudflare, nothing else. The owner app is reached at the LAN/tailnet address you
publish (`docker run -p <lan-or-tailnet-ip>:8100:8000 …`), which tailnet devices reach at the Pi's
tailnet IP with no `tailscale serve`. Details: [deploy.md](deploy.md).

Within the guest surface, each event's `visibility` decides what exists: `private` (nothing at all),
`link` (token/QR only), `discoverable` (also listed on the home page and reachable by slug).

Cookie: `SameSite=Strict`, httpOnly, no `Secure` flag — the owner logs in over plain http on the LAN
or tailnet, and a `Secure` cookie set there is never sent back. Password: 12+ characters, 5 tries a
minute per IP.

Other defences: strict security headers and a hash-based CSP; no published API schema; rate limits on
searches and downloads; a size and pixel limit on uploaded selfies; the container runs read-only as an
unprivileged user.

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

## AI crawlers

Blocked twice, deliberately: `web/static/robots.txt` (the politeness layer, a researched 2026 list:
OpenAI, Anthropic, Google-Extended/GoogleOther, Perplexity, Apple, Amazon, ByteDance, Meta, Common
Crawl, Cohere, DuckAssist, Diffbot, and the image-dataset crawlers img2dataset/ImagesiftBot) and a
403 in `hub/security/guards.py` for the same user agents — robots.txt is not enforcement. Normal
search engines stay allowed; the `X-Robots-Tag` header carries `noindex, noai, noimageai` on every
response so share pages never index anyway.

## Biometric data

Face embeddings of everyone photographed are stored in the hub's database. Some places regulate this (Illinois' BIPA, the EU's GDPR). Keep the database private, and delete an event in pics when you no longer share it: that hides it everywhere at once, moves its photos to the trash, and deletes them for good when the trash empties — its faces and previews go with it (docs/storage.md).

A shared photo a guest can reach is served from the importer's preview until its file finishes uploading, then from the copy the importer stored. So sharing does **not** wait for an upload, and a guest never sees more than the file the owner shared — a pending photo that never arrives simply shows the preview.
