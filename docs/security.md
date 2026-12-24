# Security

## Who sees what

| Visibility | What guests get |
|---|---|
| Private | Nothing: the event's links don't work. |
| Link only | People with the event's link see the photos you marked Shared. |
| Discoverable | The same, and the event is listed on the public home page once something is shared. |

`hub/share/access.py` is the one place that decides. A guest sees a photo only if it is shared and not rejected, and rejecting unshares it.

- **Links.** An event has one address (`/e/...`). When you change it, the old one stays as an alias, so links you handed out keep working. Removing an alias revokes that link, and making the event private stops them all. An address you type yourself is guessable.
- **Photos.** Without a gallery, guests see only the photos their search matched, through signed links that last 7 days. With a gallery they see every shared photo, and a photo's own link (`?photo=78`) opens only what the gallery shows.

| Rule | Where it lives |
|---|---|
| A cover is always a photo guests may see. Unsharing or rejecting it hands the choice back to the event. | `hub/photos/covers.py` decides; `events/routes.py` and `photos/routes.py` enforce |
| An event with nothing shared has no cover and isn't listed. | `hub/share/portfolio.py` |
| You choose each event's order: your stars first (unrated counts as 3), or capture time. Guests never see the stars and can't change the order. | `hub/photos/order.py` |
| The notice is the only text of yours a guest page draws as markup, limited to line breaks, bold, italic and links. | `hub/share/notice.py` |

## What a download carries

| | Guest download | Export, JPEG left alone | Export, drawn again |
|---|---|---|---|
| Size | 2400 px at JPEG quality 85; full size at 95 when the event's smaller downloads are off | The camera file | Your choice of the same two |
| Camera metadata (GPS, serial numbers) | Stripped | Kept | Stripped |
| © tag and EXIF Artist | When Artist is set in Settings | No | When Artist is set |
| Visible watermark: your profile links marked for it in Settings | When the event has it on | No | Your choice |
| Hidden mark | When the event has it on | No | Your choice |

The large on-screen view carries the event's visible watermark and the © tag, but not the hidden mark. Thumbnails carry neither, and no camera metadata.

## Proving a photo is yours

Metadata can't do it: social networks strip it. The hidden mark is an invisible copy of your Artist name in the pixels, switched on per event and off by default. If someone uploads a download as it is, `pics verify <file>`, run where the hub's database is, says whether it is yours. It reads for the current Artist name, so photos marked under an earlier name no longer verify. The name must fit in 32 bytes.

It survives recompression and resizing, but not screenshots, crops, rotations or edits: it is evidence for a takedown, and the visible watermark is the deterrent. The code is `hub/share/hidden.py`; the pixel math in `stegmath.py` is derived from invisible-watermark (MIT, license beside it).

## Owner login

You log in with `HUB_PASSWORD`, or through an OpenID Connect provider when one is [set up](deploy.md#single-sign-on-optional). Both write the same signed cookie, which `hub/auth.py` checks on every owner route. Changing the password signs every browser out, and turning OIDC off ends the sessions it started. The importer sends the password as a bearer token.

- Every account of the provider can reach the callback, so pics accepts only the user names in `HUB_OIDC_USERS`. Emails are not matched.
- The cookies have no `Secure` flag, because you may log in over plain http on your LAN, where a `Secure` cookie is never sent back. The session cookie is `SameSite=Strict` and httpOnly. The one that holds the OIDC round trip is `Lax`, because the provider sends the browser back from another site.

## Two ports

| Port | Serves |
|---|---|
| `HUB_PORT` (8000) | Everything, behind the owner login |
| `HUB_PUBLIC_PORT` (8001) | Share pages and the public home page. No owner, login or OIDC route exists there. |

Point a tunnel at the second port and it can only serve guest pages, with no path rules to get right. `create_guest_app` in `hub/app.py` lists what that port mounts, and tests fail if an owner route appears there or a non-public route answers without login.

The hub also sends strict security headers and a [content security policy](web.md#content-security-policy), publishes no API schema, limits the size of uploaded selfies, and runs in a read-only container as an unprivileged user.

## Rate limits

`limited()` in `hub/ratelimit.py` is the whole policy: downloads, selfie searches and logins are limited per address, each above what a person does by hand. A refusal is a 429 with `Retry-After`.

Looking at photos is not limited, though each large view is rendered on request: everyone on one wifi shares a public address, so a limit would refuse a whole room.

The real address behind a Cloudflare tunnel is in `cf-connecting-ip`. Only the guest app reads it, and only from a loopback or private peer, because anyone on your LAN can send that header to the owner app. Behind any other proxy, every guest counts as one address until `client_ip` in that file reads its header. The security log and the country counts use the same address.

## Alerts

The Security page lists the latest 500 events; they are kept for 180 days. These also go to the [Apprise](https://github.com/caronc/apprise/wiki) addresses in `HUB_ALERT_URLS` (Discord, Telegram, email and others), at most once per kind per 30 minutes. The rules are `RULES` in `hub/security/log.py`, and each counts all addresses together, so a guesser who spreads over many is still seen.

| Alert | When |
|---|---|
| Canary link opened | Someone opened a share link that exists only in the database, on an event that is never shown. They have read the database or a backup of it. |
| Login from a new IP | First successful login from an address |
| Failed logins | 5 within 15 minutes |
| Link guessing | 30 invalid share or photo links within an hour |

Downloads are recorded with the event and the file name, but don't alert.

## Activity counts

Each event's Activity page shows visits, searches, photo views, downloads, popular photos, and visitors' countries, systems and browsers. `hub/stats/` stores one count per event, photo, day and kind, for two years, and no address, cookie, device id or user agent. That is the usual reasoning for not asking consent, not legal advice.

- The country is looked up in a data file inside the `geoip2fast` package, so nothing leaves the machine. This product includes GeoLite2 data created by MaxMind, available from https://www.maxmind.com.
- A visit is the page loading its event data, so link previews don't count. Your own visits do.
- A failing counter is logged and dropped; it never fails the guest's request.

## Crawlers

Nothing is indexed: every response says `noindex`, the public home page included. AI crawlers are asked to stay away in `web/static/robots.txt` and refused with a 403 by `hub/security/guards.py`; a test keeps the two lists in step.

## Biometric data

The hub's database holds face embeddings of everyone photographed. Some places regulate this (Illinois' BIPA, the EU's GDPR), so keep the database and its backups private. Purging the last file of a photo deletes its faces and numbers. A guest's selfie is used in memory and never stored; the security log keeps the search's address and result count.
