# Security

## Who sees what

Each event has a visibility. The one place these rules live is `hub/share/access.py`.

| Visibility | What guests get |
|---|---|
| Private | Nothing, in any way: the link, the address and the shared flags mean nothing. |
| Link only | People holding the event's address see the photos you marked Shared. Not listed anywhere. |
| Discoverable | Exactly link only, and also listed on the public home page once something is shared. |

An event has one address (`/e/…`). Every address it had before stays as an alias, so renaming an event or replacing its address never breaks a link you already handed out. An address you type is readable and therefore guessable; that is the trade for something you can say out loud. Removing an alias revokes that link immediately, and so does making the event private.

Within a visible event, a guest sees a photo only if you marked it Shared (rejecting unshares it). Photos are addressed only by signed links valid for 7 days, so without a gallery nobody can page through an event: the only photos a stranger gets links to are the ones their search matched. A gallery event lists every shared photo to anyone with its link anyway, so its guests get a permalink (`?photo=78`, the Copy link button) that names a photo by its plain id. It opens only what the gallery list shows, so it stops working when you unshare the photo, turn the gallery off or roll a new event link.

| Rule | Where it lives |
|---|---|
| A cover is always a photo guests may see. The cull screen refuses an unshared one, and unsharing or rejecting the cover hands the choice back to the event. | `hub/photos/covers.py` decides; `events/routes.py` and `photos/routes.py` enforce |
| An event with nothing shared has no cover and isn't listed on the home page. | `hub/photos/covers.py`, `hub/share/portfolio.py` |
| Photos come in an order you choose per event: your stars first (a photo you haven't rated counts as 3), then capture time, or plain capture order. A guest never sees the ratings and can't change the order. The order is applied in Python, not SQL, because a burst is one tile. | `hub/photos/order.py` |
| The notice is the one piece of your text a guest page draws as markup. Markdown is parsed with raw HTML off, then only paragraphs, line breaks, bold, italic and http/https/mailto links survive. A tag you type shows as text. | `hub/share/notice.py` |

## What a download carries

| | Guest download | Export, JPEG left alone | Export, drawn again |
|---|---|---|---|
| Size | 2400 px at JPEG quality 85; full size at quality 95 when the event's "smaller downloads" is off | The camera file, untouched | Your choice: 2400 px at quality 85, or full size at quality 95 |
| Camera metadata (GPS, serial numbers) | Always stripped | Kept | Stripped |
| © tag and EXIF Artist | Written when Artist is set in Settings | Not written | Written when Artist is set |
| Visible watermark | When the event has it on; the lines are your profile links marked for the watermark in Settings | Never | Your choice, starting from the event's |
| Hidden mark | When the event has it on | Never | Your choice, starting from the event's |

On-screen views carry none of this. Selfies are embedded in memory and discarded; only the search's IP and result count are logged.

## Proving a photo is yours

Metadata can't: social networks strip it on upload. The hidden ownership mark is an invisible copy of your Artist name (Settings; the same text as the © tag) in the pixels. It is switched on per event in Share, off by default, and rides guest downloads and any export you turn it on for. If a guest re-uploads a download as-is, including to Instagram, `pics verify <file>` says whether it is yours. It says whose photo it is, not which event. The name must fit 32 bytes: the hub refuses the switch, or an Artist change, that wouldn't. Changing the Artist name later means older photos no longer verify.

It is not DRM. Screenshots, crops, rotations and small contrast or saturation edits defeat it. The visible watermark is the deterrent; the mark is evidence for a takedown. The math is in `hub/share/stegmath.py` (derived from invisible-watermark, MIT; license beside it) and the behavior around it in `hub/share/hidden.py`.

## Owner login

The owner app accepts two ways in. Both write the same signed `pics_session` cookie, checked by `hub/auth.py` on every owner route. The cookie carries how it was earned and a keyed fingerprint of the password, so changing `HUB_PASSWORD` signs the owner out once (log in again), and turning OIDC off ends its sessions.

| Way | Settings | Notes |
|---|---|---|
| Password | `HUB_PASSWORD` | 12 or more characters. The importer sends the same value as a bearer token. Stays available when Tinyauth is down. |
| Tinyauth (OIDC) | `HUB_OIDC_ISSUER`, `HUB_OIDC_CLIENT_ID`, `HUB_OIDC_CLIENT_SECRET`, `HUB_OIDC_REDIRECT_URL`, `HUB_OIDC_USERS` | On only when the first four are set (the redirect URL is optional); a partial set stops the hub at start. [deploy.md](deploy.md#tinyauth-login-optional) sets it up. |

Tinyauth cannot restrict a client to some of its accounts, so the callback accepts a login only when the returned user name (the `preferred_username` claim) is one of `HUB_OIDC_USERS`. Emails are not matched: the list holds Tinyauth user names. Anyone else is refused and recorded as `login_failed` in the security log, like a wrong password. A successful OIDC login is recorded as `login_ok` and, from a new address, `login_new_ip`.

The callback is the address the browser opened the owner app on plus `/api/auth/oidc/callback` (`https` when the proxy sends `X-Forwarded-Proto: https`), or `HUB_OIDC_REDIRECT_URL` when set. Tinyauth must have the address registered exactly, so a forged `Host` only breaks the forger's own login. The round trip keeps its state in a `pics_oidc` cookie: `SameSite=Lax` because the provider returns the browser cross-site, no `Secure` flag for the same reason as the owner cookie below.

Cookie `pics_session`: `SameSite=Strict`, httpOnly, no `Secure` flag, because the owner logs in over plain http on the LAN or tailnet and a `Secure` cookie set there is never sent back.

## Exposure: two ports, no proxy rules

The hub has no LAN logic, no proxy detection and no hostname or path rules. It runs two apps.

| Port | Surface |
|---|---|
| `HUB_PORT` (8000) | Everything: cull UI, settings, apply, `/api/auth/*` and the OIDC callback. Password- or Tinyauth-gated and rate-limited. |
| `HUB_PUBLIC_PORT` (8001) | Guest surface only: `/e/…`, `/api/share/…`, `/api/discoverable`, `/api/profile`, `/api/auth/me` and static files. No owner, login or OIDC route is compiled in. |

"Owner pages stay off the internet" is structural, not a setting. Point your tunnel at `http://pics:8001` and it can only serve guest pages, whatever it forwards. The owner app is reached at the LAN or tailnet address you publish ([deploy.md](deploy.md)). `create_guest_app` in `hub/app.py` lists exactly what the guest surface mounts; tests fail if an owner route appears there or if a non-public route is reachable without login.

Other defences: strict security headers and a hash-based CSP (from the SvelteKit build, [web.md](web.md)); no published API schema; a size and pixel limit on uploaded selfies; a container that runs read-only as an unprivileged user.

## Rate limits

`hub/ratelimit.py` is the one place that says what is limited and how much: one middleware and one `limited(path)` table. Only calls that do work are limited: a download (a render, a watermark, a hidden mark), a selfie search (a face model per call) and a login. A refusal is a 429 with `Retry-After`, and the guest page shows the hub's own message instead of saving the error as a file.

Reading is deliberately not limited. A thumbnail is a file off disk and everyone on one wifi shares a public IP, so a limit there protects nothing and refuses a whole room. The guest page sends one press per download, and an image that fails retries twice before giving up.

Limits count per client IP. Behind the Cloudflare tunnel the real address is in `cf-connecting-ip`, and only the guest app (the one the tunnel connects to) reads it, and only from a loopback or private peer. The owner app never reads it: anyone on the LAN or tailnet can send that header, so it counts the socket address, and a forged header can't dodge the login limit. The security log records the same address.

## Alerts

Every event below is listed on the Security page. These also push an alert through [Apprise](https://github.com/caronc/apprise/wiki) (Discord, Telegram, email and about 100 more) to the URLs in `HUB_ALERT_URLS`, at most once per kind per 30 minutes. The rules are the `RULES` table in `hub/security/log.py`. A rule counts events from every address together, on purpose: a guesser spread over many addresses is what the alert is for (per-address limits are [rate limits](#rate-limits)).

| Alert | When |
|---|---|
| Canary link opened | Someone used a share link that exists only in the database |
| Login from a new IP | First successful login from an address |
| Failed logins | 5 within 15 minutes |
| Link guessing | 30 invalid share or photo links within an hour |

Heavy guest downloads are recorded but don't alert, since bulk downloads are what a shared gallery is for. Each download line names the event and the photo's file name (`event 3 "Spring Meet", photo 78 (IMG_1234)`), so you can find it without a database lookup.

The canary is one decoy event with a live-looking share link that is never shown or handed out. Anyone who opens it read the database or a backup of it. It is hidden from your event list.

## Activity counts

Each event's Activity page shows visits, searches, photo views, downloads, the most popular photos, and visitors' countries, systems and browsers. It stores counts, never visitors: one row per event, photo, day and kind (`hub/stats/`), with no address, cookie, device id or raw user agent, so there is nothing to ask consent for. That is the usual reasoning for banner-free analytics, not legal advice; check it for where your guests live.

- The country comes from a data file inside the `geoip2fast` package, looked up from the address and then dropped; nothing leaves the machine and no country header from a proxy is needed. The data derives from MaxMind's GeoLite2: this product includes GeoLite2 data created by MaxMind, available from https://www.maxmind.com.
- The system and browser are family names from `ua-parser` ("iOS", "Instagram"); the user-agent string itself is not kept.
- A visit is counted when the page loads its event data, so link previews and crawlers that don't run the page are not. Thumbnails are not counted (a grid loads them all); a photo opened large is a view. Prefetching and bots that do run the page still inflate the numbers: read them as roughly how popular, not exactly.
- Anyone opening a share link counts, you included: the owner screens never call the share routes, but opening your own link (on either port) is a visit. Telling you apart would need an identifier.
- A failing counter is logged and dropped; it never fails the guest's request.
- The country and the security log's addresses both come from the one address the rate limiter believes (`hub/ratelimit.py`). Moving behind a different proxy than Cloudflare's tunnel means teaching that one place its header.
- Counts are not re-derivable, so they are the one thing in the database `pics reindex` cannot rebuild; the daily database snapshot keeps them. They are kept two years.

## AI crawlers

Blocked twice: `web/static/robots.txt` asks, and a 403 in `hub/security/guards.py` enforces it for the same user agents. A test keeps the two lists equal. Normal search engines stay allowed, and an `X-Robots-Tag: noindex, noai, noimageai` header on every response keeps share pages out of indexes.

## Biometric data

Face embeddings of everyone photographed are stored in the hub's database. Some places regulate this (Illinois' BIPA, the EU's GDPR). Keep the database private. Purging the last file of a photo from the trash deletes the photo's faces and numbers along with it, and deleting an event hides it everywhere at once, moves its photos to the trash, and removes its faces and previews when the trash empties ([storage.md](storage.md)). What remains is each purged file's hash, which says nothing about who was in it.

A shared photo is served from the importer's preview until its file finishes uploading, then from the stored copy. Sharing doesn't wait for an upload, and a guest never sees more than the file you shared.
