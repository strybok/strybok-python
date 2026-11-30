# Links without an API call: path links and Firebase long links

Every Strybok link used to be created first — in the dashboard, with the management API, by a
CSV import or by your app's `createLink`. With these settings you can also **write links
yourself**, from a route and values, and share them right away:

- **Path links**: any address of your app's link hosts whose path matches a route you allow,
  such as `https://go.example.com/product/42?id=7`.
- **Firebase long links**: `https://go.example.com/?link=https://example.com/product/42&apn=…`,
  as Firebase Dynamic Links wrote them, so old long links in emails, QR codes and app code work
  again once their domain points at Strybok ([Moving from Firebase](./firebase-migration.md)).

Both are **off by default**, per application, under **Setup → Links without an API call** (owners
and admins), or `parameterLinks` in `PATCH /v1/apps/{appId}`. The design, its limits and what an
open costs are in decision 0033.

> **Status:** built and covered by automated tests (2026-11-28), **deployed on 2026-11-28**. Nothing has
> been tried on a device, with a real Firebase Dynamic Links domain or with a long link someone
> published. **SDK versions before 0.5.0 (iOS, Android, Kotlin Multiplatform) and 0.4.0 (the
> others) deliver only one-segment path links, and without their payload**; the versions released
> on 2026-11-28 deliver them all with the option `parameterLinks` (below). Changed later on
> 2026-11-28 by the owner's answers, and deployed the same day:
> webhooks for these visits, previews from the URL only on custom domains, and the value of the
> SDK option `parameterLinks` in the integration guide. **Deferred deep links** for these links
> (below) were built on 2026-11-30 and are **not deployed**; the SDK versions they need are not
> released.

## What a link is made of

| Part            | Where it comes from                                                                                                                                                                                                                                             |
| --------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Route           | The URL's path (path links) or the path of `link` (long links). It must match one of your **allowed routes** — `/promo` exactly, `*` one segment (`/product/*`), a final `**` one or more (`/docs/**`) — and be a valid route: no `//`, no `.` or `..` segments |
| Payload         | Only the query parameters you list as **payload keys** (up to 20), the first value of each, as text, 1–256 characters without control characters, at most 4 KB together. Long links take them from the query of `link`                                          |
| Campaign values | The five `utm_*` parameters of the URL, as for every link                                                                                                                                                                                                       |
| Preview         | Your app's name, unless you allow **previews from the URL** (below), which only your custom domains read                                                                                                                                                        |
| Where it goes   | Phones without the app: your store pages, country rules and default fallback, as for every link — or your **web page**, for the phones you choose (below). Desktops: your **web page**, else your default fallback                                              |

A link you created always wins: when `/promo` is the slug of one of your links, a tap on
`https://go.example.com/promo` opens that link, whatever the routes say. Browsers' own requests —
`/favicon.ico`, `/robots.txt`, `/apple-touch-icon.png`, anything under `/.well-known/` and a few
more — are never links. Anything that is not a link gets the usual "Link not found" page.

These links work on every host of your app: the managed hostname, your active custom domains and
the alternate hostname `<label>--alt.<base>` that the iPhone "Open in the app" button of
[in-app browsers](./in-app-browsers.md) uses. With that button switched on, an iPhone visitor in
Facebook, TikTok and the like (not in Instagram) — and in Safari, while "Always show the landing
page" is on — gets "Open in the app" on the page of a path or long link too: the same address on
the other hostname, with the route and only the values the link was read with (payload keys, a
long link's parameters that were used) and valid `utm_*` values — never a parameter that was
refused, and never preview values, which the other hostname does not read.

### The web page

`https://example.com{path}` (or `https://example.com/app{path}`): `{path}` once, at the end. It
becomes the route, followed by the payload as the query string:
`https://go.example.com/product/42?id=7&utm_source=mail` sends a desktop to
`https://example.com/product/42?id=7`. Campaign values are added only with "Pass campaign
parameters" on, as for every link. The result must stay on that host and under that prefix, or
the visitor gets your default fallback.

**Desktops** always go there. **Phones without the app** go there too when you choose so —
iPhone and iPad, Android, each on its own (`webOnPhones`, decision
0049) — instead of your store page or default
fallback. That is the choice for links whose page works on the web for people who will not
install the app, such as a gallery: `https://go.example.com/g/<token>` opens the app on a phone
that has it and `https://example.com/g/<token>` on every other device. A phone reaches it only
when the app did not open: it is not installed, or the browser kept the link (an in-app browser, a
typed address); in an in-app browser the landing page's button leads there, and on Android its
"Open in the app" falls back to it. Like the desktop page, it comes before your app's routing
rules and country rules. Phones you leave out keep your store pages, country rules and default
fallback, and only they can get a deferred-link code: a visitor sent to the web page is never sent
to a store.

### Routes that carry secrets

When a route or a payload value is a secret — a gallery's access token in `/g/<token>`, a
one-time code — switch on **Routes and payload values are secret** (`secretRoutes`, decision
0050). Your app (`resolve`) and your web page still get the
route and the payload, as they must. What Strybok sends or keeps changes:

- **Webhooks** name these links by hashes only: `url` is `null`, and `parameterLink` has
  `routePathSha256` and `payloadSha256` instead of `routePath` and `payload`
  ([webhooks](./webhooks.md#linkclicked)). Hash your own tokens the same way to match them.
- **Abuse reports** of such a link keep `https://<host>/#route-sha256=<hash>` instead of its
  address; an operator who needs to know which link it was asks you.
- **No deferred links** for these links (decision
  0051): an Android visitor sent to the store gets
  no click id and an iPhone visitor no copy page, so nothing of the route waits on our side for an
  install, not even sealed. Links you create keep their deferred links.
- **Always, with or without the setting:** the service's log lines never name a link's path,
  analytics never keep a route, and the click record of a deferred link keeps the route sealed
  with a key that only its single-use click id gives — Strybok stores the hash of that id, not the
  id, so it cannot read the route back; only the app that presents the id can.

A hash protects only what cannot be guessed: a random token, not a short number. SDK versions
from iOS, Android and Kotlin Multiplatform 0.7.0 and the other SDKs 0.6.0 send `resolve` the link
in a request body; earlier ones put it in the query string of the request URL. Cloudflare, which
runs the service, processes every request's URL, and its security analytics keep a sample of
requests, with their paths, for 31 days: a token in a link's path can be in that sample.

### No open redirect

A link never sends anyone to a place you did not configure. The scheme, host and path of every
destination are yours; the URL supplies at most a route you allowed and values you listed. The
only URLs a request may name as destinations are Firebase's `afl`, `ifl`, `ofl` (and `link`,
on a desktop or a phone you send to the web page), and only when they match one of your
**destination patterns** — such as
`https://example.com/**`; a pattern ending in `?*` also allows a query string. The operators'
blocklist and, where switched on, Google Web Risk apply as to every destination
(decision 0021).

## Previews from the URL (off by default, custom domains only)

With **previews from the URL** on, `st` is the title, `sd` the description and `si` the image of
the link's preview in messengers and social apps, and of its landing page — Firebase's names. The
title is at most 120 characters and the description 300, both shown as plain text; the image only
from your **image hosts**. Anything else is left out.

**Only on your custom domains.** On the managed hostname (`<label>.strybok.link`) and its
alternate hostname the values are always ignored, whatever the setting says: those names are
under Strybok's own domain, which every app shares. There a link shows your app's name, and the
simulator and the link builder list `st`, `sd` and `si` as left out — "Previews from the URL are
used only on custom domains". Without an active custom domain the setting has no effect yet. That
is also where old Firebase long links live: your Firebase domain, moved to Strybok as a custom
domain.

**This is a phishing risk on your own domain.** Anyone can write a link on your custom domains
whose preview says "Your account is locked — sign in". The link still goes only where you allow,
but the preview appears under your domain. The dashboard asks you to confirm before it switches
this on. Leave it off unless you need old Firebase long links with social previews to look as they
did.

## Firebase long links

At the root path, with `link`:

| Parameter              | What happens                                                                                                                    |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| `link`                 | Required: `https` or `http`, on one of your **web domains**, at most 2,048 characters. Its path is the route, its query payload |
| `apn`, `ibi`           | When present, must be your app's Android package name and iOS bundle ID; otherwise the link is not found                        |
| `afl`, `ifl`, `ofl`    | Android, iOS and desktop fallbacks, only when they match a destination pattern; otherwise your own destinations                 |
| `st`, `sd`, `si`       | The preview, only with previews from the URL and on a custom domain                                                             |
| `utm_*`                | Campaign values                                                                                                                 |
| `isi`                  | Ignored: the App Store page is your app's own store URL                                                                         |
| `ipfl`, `ipbi`         | Ignored: iPads are treated like iPhones                                                                                         |
| `ius`                  | Ignored: apps are opened with Universal Links, never a custom scheme                                                            |
| `efr`                  | Ignored: there is no Firebase preview page; "Always show the landing page" is the setting for that                              |
| `amv`, `imv`           | Ignored: no minimum versions; check your app's version in the app                                                               |
| `at`, `ct`, `mt`, `pt` | Ignored: App Store analytics tokens are not added                                                                               |
| `d`                    | Ignored: use **Test this link** instead of Firebase's debug flowchart                                                           |

Desktops go to `ofl`, else to `link` itself when a destination pattern allows it, as Firebase
did, else to your web page. Phones go to their own `ifl` or `afl` when a pattern allows it, else
— only the phones you send to the web page — to `link` or your web page the same way. Long links work on every host of your app; an old Firebase domain with
a path prefix (`example.com/links`) cannot be moved, because custom domains are whole host names.

## In your app

The association files already cover every path (`/*` for iOS, the whole host for Android), so on
a phone with your app the OS hands these links to the app like any other.

**SDK versions before those below** (Android and Kotlin Multiplatform 0.4.0 and older, the
others 0.3.0 and older) accept a
link only when its path is one slug segment, and send `resolve` only its `utm_*` values:

| Link                                     | What those versions do                                    |
| ---------------------------------------- | --------------------------------------------------------- |
| `https://go.example.com/promo?id=7`      | Delivered with route `/promo` and an **empty payload**    |
| `https://go.example.com/product/42?id=7` | **Ignored** — nothing is delivered and no request is made |
| `https://go.example.com/?link=…`         | **Ignored**                                               |

**SDK versions with the option `parameterLinks`** — iOS, Android and Kotlin Multiplatform 0.5.0,
the other SDKs 0.4.0 (decision 0035, released on 2026-11-28) — deliver path links and Firebase long links, and send `resolve` only the payload keys
you give them:

```text
parameterLinks: { payloadKeys: ["id", "ref"] }
```

Take the value from **Setup → 3. Configure your app → "SDK — parameterLinks"** or from
`parameterLinks` in `GET /v1/apps/{appId}/integration` — your payload keys in order, there while
either kind is on (`null` otherwise). The keys are built into your app: when you change them in
the settings, the app sends the new ones only after you release a version with them; older
versions keep sending the keys they were built with.

Until your app uses such a version, handle these URLs in your own deep-link code — the route is
the path and the payload the query — or ask the API with the whole URL:

```http
POST /v1/public/resolve
Content-Type: application/json

{"url": "https://go.example.com/product/42?id=7"}
```

The link goes in the body, not in a query string (`GET /v1/public/resolve?url=…` answers the
same): a URL reaches the logs of proxies and platforms, a body does not.

```json
{
  "linkId": "link_…",
  "appId": "app_…",
  "routePath": "/product/42",
  "payload": { "id": "7" },
  "campaign": { "source": "mail" }
}
```

`linkId` is the hidden link that counts the opens of this kind (below); send it with your
`app_open` event as for any link. Treat the route and payload as untrusted, as for every link:
whoever writes the URL chooses them.

## After an install (deferred deep links)

_Built on 2026-11-30 (decision 0045), not
deployed; covered by automated tests only, never tried on a device._

A visitor who taps one of these links without your app, installs it and opens it can land on the
route, as with a link you created, under the same switches (Setup → "When a link opens in a
browser" and "iOS: links tapped before the app is installed"):

- **Android**, with "Restore the link after install" on: the store URL carries a single-use code,
  which the SDK exchanges on the first launch.
- **iOS**, with "Copy and paste the link" on: the page before the App Store copies the link with a
  code, and your app's paste button hands it to the SDK. The copied link is the link minimised:
  `https://go.example.com/product/42?id=7&strybok_click=dc_…` — only the route and the payload
  keys that were read; for a long link `/?link=<deep link>` with the deep link rebuilt from its
  scheme, host and route and those keys, without `apn`, `ibi`, `afl`, `ifl`, `ofl` or preview
  values.
- **Probabilistic matching never applies** to these links: it needs your permission per link, and
  these links have none.

The code keeps the link minimised for at most 24 hours. When the app redeems it, Strybok reads
that link again with your settings **as they are then**, exactly as for a tap: the app gets the
route, the payload and the campaign values that `resolve` would give, and the link minimised as
`url`. If the kind was switched off, the route is no longer allowed or the web domain was
removed in between, the code gives nothing — as a link you disabled; a payload key you removed is
left out. A link whose minimised form would be longer than 4,096 characters (only with long values
full of characters a URL must escape) gets no code.

**SDK versions:** iOS, Android and Kotlin Multiplatform **0.6.0**, the other SDKs **0.5.0**
restore every such link, **with or without** the option `parameterLinks` (not released yet).
Earlier versions with deferred links restore only path links of one segment (`/promo`), with
their payload; for a path link of several segments or a long link they get nothing — on Android
the code is used up and counted all the same.

## Webhooks

Since 2026-11-28 every browser visit of these links sends a [`link.clicked`](./webhooks.md#linkclicked)
like a link you created, once per visit: `linkId` is the hidden link of the kind, `slug` is
`null`, `url` is the link with only its route and the payload keys that were read (for a long
link `/?link=` with the deep link rebuilt from its scheme, host and route and those keys; nothing
else of the long link, no campaign or preview values), and
`parameterLink` holds the kind, route and payload — what `resolve` returns for the same URL. The
route and payload are the one exception to "nothing of the query string but `utm_*`" in webhooks;
they are what whoever wrote the URL chose. **No `link.app_opened`** is sent when your app reports
opening one: the SDK's event names only the hidden link, not the route. A deferred link that is
redeemed (above) does send one, named like the `link.clicked` with its `parameterLink`.

## What is not there

- **No probabilistic matching** after an install (above).
- **No `link.app_opened` webhooks** for your app's own reports of these links (above).
- **Numbers per kind, not per route**: App → Analytics shows path links and Firebase long links
  apart, each counted under one hidden link; the app's totals include them, its top links do not.
  Anyone can make up allowed routes and values, and each open is counted — and sent to your
  webhooks.

## Building and testing links

**Build a link** under the settings writes a link from a host, a route and values, shows what
Strybok will read from it with the saved settings, and **Test this link** runs the real link host
in a dry run: what a phone, a desktop or an in-app browser gets, without counting anything. The
same is `GET /v1/apps/{appId}/parameter-links/simulate?url=…&platform=ios` in the API.
