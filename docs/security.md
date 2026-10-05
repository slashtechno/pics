# Security

## Who sees what

Each event has a visibility. The one place these rules live is `hub/share/access.py`:

| Visibility | What guests get |
|---|---|
| **Private** | Nothing, in any way — the link, the address and the shared flags all mean nothing. |
| **Link only** | People holding the event's address see the photos you marked **Shared**. Not listed anywhere. |
| **Discoverable** | Exactly *link only*, and additionally listed on the public home page — once something is shared. The only difference. |

An event has **one address** (`/e/…`), and everything that used to be that address keeps working as an
*alias* — so renaming an event, or replacing its address with a fresh random one, never breaks a link
you already handed out. An address you type yourself is a readable one, and therefore guessable: that
is the trade you make for something you can say out loud. Removing an alias is how you revoke that link
— it stops working immediately, as does turning the event private.

An event listed on the home page shows one picture there — the same one its card shows you: the cover
you picked, or the event's newest photo guests may see if you picked none. **A cover is always a photo
guests may see**: the cull screen refuses an unshared one, and unsharing or rejecting the cover hands
the choice back to the event. An event with nothing shared has no cover at all, and isn't listed on
the home page either — there would be nothing to see on the other end of the click
(`hub/photos/covers.py`, `share/routes.py`; enforced in `events/routes.py` and `photos/routes.py`).

Photos come in an order you choose, and a guest cannot see the choice or change it: **your stars first,
then the time it was shot** (or plain capture order, if you'd rather), decided per event in Share and
applied in `photos/order.py`. Guests get a gallery that arrives sorted — never a rating, never a switch.

The **notice** is the one piece of your own text a guest's page draws as markup, so it goes through two
libraries that don't leave that to chance: markdown is parsed with raw HTML switched off, then only a
short tag whitelist survives (paragraphs, line breaks, bold, italic, links — and only http/https/mailto
ones). A tag you type is text a guest reads, not a tag their browser runs (`share/notice.py`).

Within a visible event, a guest sees a photo only if you marked it **Shared** (rejecting unshares it). Photos are addressed only by signed links (valid 7 days); photo ids never appear in public URLs, so nobody can page through an event.

"Smaller downloads" changes size and JPEG quality only: 2400 px at quality 85, or the full-size file at quality 95 when it's off. Everything else is identical either way — camera metadata (GPS, serial numbers) always stripped, the © tag always written when Artist is set, the watermark and the hidden mark always applied when the event has them on — and with "smaller downloads" off they are, too, exactly the same; only the pixel size and JPEG quality differ (2400/85 vs full-size/95); which watermark lines appear (your website, your @instagram) is your choice per event (settings page defines them); "full" exports and on-screen views don't carry any of it. If an Artist name is set (settings page), downloads write it into EXIF Artist and © Copyright; "full" exports and on-screen views don't carry it — downloads are new files, so camera tags never survive a guest download. Selfies are embedded in memory and discarded; only the search's IP and result count are logged.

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
| `HUB_PUBLIC_PORT` (8001) | The guest surface only: `/e/…`, `/api/share/…`, `/api/discoverable`, `/api/profile`, `/api/auth/me`, static files. No owner or login route is even compiled in. |

So "owner pages stay off the internet" is structural, not a config detail: give your tunnel
`http://pics:8001` and it can only ever serve guest pages, whatever it forwards — one hostname and
one service in Cloudflare, nothing else. The owner app is reached at the LAN/tailnet address you
publish (`docker run -p <lan-or-tailnet-ip>:8100:8000 …`), which tailnet devices reach at the Pi's
tailnet IP with no `tailscale serve`. Details: [deploy.md](deploy.md).

Within the guest surface, each event's `visibility` decides what exists: `private` (nothing at all),
`link` (only with the address), `discoverable` (also listed on the home page).

Cookie: `SameSite=Strict`, httpOnly, no `Secure` flag — the owner logs in over plain http on the LAN
or tailnet, and a `Secure` cookie set there is never sent back. Password: 12+ characters, 5 tries a
minute per IP.

Other defences: strict security headers and a hash-based CSP; no published API schema; rate limits on
searches and downloads; a size and pixel limit on uploaded selfies; the container runs read-only as an
unprivileged user.

## Rate limits

Only calls that **do work** are limited, and `hub/ratelimit.py` is the one place that says which: a
download (a render, a watermark, a hidden mark, a security-log line) gets 60 a minute, a selfie search
(a face model per call, on a Pi) 20, and login (a password being guessed) 5. Enforced by middleware
beside the header hardening, so no route handler has to remember a limit exists. A refusal is a 429
with `Retry-After` and a sentence naming the wait.

**Reading is deliberately not limited.** A thumbnail is a file off disk, a view is one re-encode, and
the access control on both is the event's address and its signed links. Everyone on one wifi shares a
public IP, so a limit there protects nothing and refuses a room: a gallery is a screenful of thumbnails
arriving at once. Downloads are the exception because each one is work and is worth counting — the
guest page takes one press per download — and says so, in the hub's own words, when a download is
refused, rather than saving the error as a file. An image that failed retries twice before admitting it
can't be shown (a guest is often on flaky wifi).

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
