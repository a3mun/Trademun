# Trademun v2.1.1 — Mobile Performance Pass

## Scope

This branch prepares a performance and mobile-stability pass on top of
`feature/trademun-v2.1.0-public-platform`. It is not deployed to Production.

## Implementation

- Removed the global PageAtmosphere component and its route-tracking effect; the
  application now uses the existing solid navy page background.
- Removed unused page-wide atmosphere, grid, candle, coin, neural-mesh, and footer
  decoration CSS. The global stylesheet was reduced from 54.6 KB to about 9.9 KB
  (roughly 82%) while retaining the dedicated login illustration, market icon
  treatment, sticky header, and compact footer surface.
- Reduced the SignalCard quote fallback polling interval from 5 seconds to 15 seconds.
- Tightened SignalCard's upper header and content spacing by a few pixels without
  increasing the card height or shrinking the lower target/entry sections.
- Increased mobile SignalCard live-price typography and chart height.
- Memoized the main Sparkline, made its SVG gradient ID deterministic, moved hooks
  before conditional returns, and changed its path to a smooth curve.
- Reduced the market clock's state update frequency from one second to 30 seconds.
- Removed backdrop blur from the market marquee and slowed its ticker animation.
- Added explicit crypto icon dimensions and eager loading for the visible crypto
  symbol grid.
- Split the Tehran stock-market guide from the Chrome extension guide and replaced
  infrastructure-oriented notification wording with user instructions.
- Kept the strategy controls on one compact row, disabled source-incompatible
  timeframes in SettingsPanel, and corrected Tabdeal's price-only guidance.
- Selecting Wallex now normalizes an incompatible persisted scalp setup to Swing
  and a valid 1-hour timeframe; the same correction also runs after reload.
- When a supported Wallex timeframe has no analysis result, SignalCard and the
  timeframe table explicitly state that Wallex currently has no analysis for
  that symbol/timeframe; generic temporary-error wording and retry are suppressed.
- The timeframe table shows lock icons for Tabdeal, unsupported Wallex intervals,
  and API responses explicitly marked analysis-unavailable. A missing Wallex cache
  entry also appears as a locked no-analysis row.
- Selecting Forex through SettingsPanel or the shared store now defaults directly
  to BTC-USD (بیت‌کوین / تتر); previously persisted Forex selections are migrated.
- API startup pre-warms the complete BTC-USD/Nobitex/Futures analysis response for
  all six timeframes, sequentially in a background thread. Only the default
  market is warmed to limit startup CPU/network bursts.
- Audited the public FAQ and About copy: indicator counts now consistently say
  more than 25, and guest-only feature descriptions match the actual access gates.
- Added immutable one-year caching for content-hashed Next.js assets and five-minute
  CDN caching for public informational pages. Private pages and API responses remain
  non-cacheable.
- Removed the full-screen subscription-verification spinner from the homepage.
  Authenticated visitors now receive the public page shell immediately while the
  subscription check runs; protected signal/timeframe content remains a lightweight
  placeholder until the server confirms access.
- Added a lightweight PWA service worker registered 1.2 seconds after the first
  page load completes. It caches only immutable Next.js static assets and app icons,
  with a 100-entry cap. It does not pre-cache large bundles or intercept HTML,
  API responses, authenticated data, live quotes, or WebSockets. The first-ever
  visit still loads over the network; subsequent PWA launches can reuse cached
  static assets without a large precache download or startup CPU burst.

## Automated validation

GitHub Actions runs ESLint on the audited files without known legacy lint debt,
then runs the production Next.js build, which also performs the project TypeScript check. The existing
repository-wide lint command currently reports unrelated pre-existing violations
in other files and in untouched sections of older components; those are not silently
treated as passing.

## Manual mobile checklist

- [ ] Open the public homepage on a real Android device and an iPhone if available.
- [ ] Scroll continuously for at least 60 seconds; confirm the ticker, header, and
      market selector remain visible and responsive.
- [ ] Switch between crypto, global markets, and Tehran stocks repeatedly.
- [ ] Confirm symbol icons remain visible after scrolling away and back.
- [ ] Confirm live prices continue updating while scrolling.
- [ ] Confirm SignalCard price is readable and does not overflow at narrow widths.
- [ ] Confirm the sparkline is visible, smooth, and does not distort TP/SL references.
- [ ] Open and close the guide; confirm Tehran stocks and Chrome extension are
      separate sections and notification instructions are user-facing.
- [ ] Confirm strategy choices remain one-line and compact in SettingsPanel.
- [ ] Install/open the PWA once, allow the first load to finish, then reopen it with
      a warm cache and confirm static chunks/icons are served from Cache Storage.
- [ ] Confirm the service worker never caches HTML, API, authenticated responses,
      quotes, or WebSocket traffic.
- [ ] Select Wallex and verify only 1-hour/daily are enabled; select Tabdeal and
      verify the price/depth-only message with no analysis timeframe controls.
- [ ] Repeat with a cold browser cache and then a warm cache.
- [ ] Inspect browser Network/Performance: no recurring background SVG animation,
      no scroll-driven atmosphere updates, and no unnecessary quote polling bursts.

## CDN and cache verification

After a separately approved frontend deployment, verify response headers for:

- `/_next/static/*`: `Cache-Control` includes `public`, `max-age=31536000`,
  and `immutable`.
- `/`, `/about`, `/faq`, and `/contact`: CDN cache lifetime is five minutes
  with stale-while-revalidate.
- `/login`, dashboard/admin/subscription routes, and `api.trademun.ir`: private
  or no-store behavior is preserved.
- `/sw.js`: `Cache-Control: no-cache, no-store, must-revalidate` so updates are checked.

Purge the CDN only after the approved deployment. No Production cache purge,
restart, API deployment, database operation, or server change is part of this branch.


## Tabdeal behavior — price-only

Tabdeal does not provide an independent OHLCV feed in the current integration.
When its price is selected, the UI must not present a signal computed from a
fallback exchange as a Tabdeal signal.

- The SignalCard shows only Tabdeal's live quote and the separately fetched
  Tabdeal order book.
- No direction, confidence, entry, SL/TP, checklist, deep-analysis paragraph,
  or timeframe signal is exposed for Tabdeal fallback responses.
- Nobitex fallback candles and embedded fallback order-book data are not shown
  as Tabdeal data; the Tabdeal sparkline request is skipped.
- The timeframe table explicitly reports that signal analysis is unavailable.
- The API's analysis-availability flag is false for Tabdeal fallback responses.
- The card height remains fixed. For other notice-bearing cards, only the
  sparkline height is reduced to preserve space for entry and TP1–TP3.


## Wallex analysis timeframe policy

The current Trademun integration validates only 1-hour and daily Wallex candles.

The official Wallex UDF history documentation currently lists resolutions 1, 60, 180, 360, 720, and 1D. These API labels are not sufficient evidence that every returned series has the requested cadence. The repository's recorded live probe (2026-10-03) found:

| Requested resolution | Observed result |
| --- | --- |
| 1 | Empty response |
| 5 | 1-minute bars (wrong cadence) |
| 15 | 1-minute bars (wrong cadence) |
| 30 | Error |
| 60 | 1-hour bars |
| 1D | Daily bars |

Therefore, 1-minute, 5-minute, 15-minute, and 30-minute Wallex analysis remain disabled until a fresh live probe confirms correctly spaced bars. Do not trust HTTP 200 alone and do not label 1-minute bars as a longer interval. The frontend skips unsupported Wallex sparkline requests; both the analyzer service and the deep-analysis/sparkline API routes reject unsupported source/timeframe combinations rather than falling back to another exchange.

For Tabdeal, the timeframe table now displays a fixed no-analysis state for every row. It does not offer retry actions or animated loading placeholders. For Wallex, the 1-hour and daily rows remain the only potentially supported analysis intervals; if no result exists, the UI says that Wallex currently has no analysis for that symbol/timeframe and does not invite a retry. Unsupported Wallex intervals remain visibly disabled. The settings panel repairs a previously persisted Wallex + scalp combination by switching to Swing and 1-hour. For any other supported exchange/timeframe pair whose cache has not been populated yet, the table uses a static waiting label instead of repeatedly pulsing skeletons. SignalCard initializes in a non-loading state for unsupported source/timeframe combinations and skips its loading timeout/retry path.

## BTC/USDT analysis cache warm-up

At API startup, a background task sequentially analyzes BTC-USD on Nobitex Futures for all six application timeframes (1m, 5m, 15m, 30m, 1h, daily), with the complete response enabled so the normal analysis cache is populated. Signal recording is skipped. Only this default market is warmed; the former secondary XAUT warm-up was removed to reduce work. Cache freshness still follows the existing timeframe TTL policy (30 seconds through 30 minutes). This is a one-time startup warm-up, not a periodic job: no recurring six-timeframe computation is added to the 2 GB production server. If a user arrives after a timeframe cache expires, normal on-demand analysis may still be required.

## SEO, guest and authenticated caching review

- Public canonical/metadata, robots rules, and sitemap entries are limited to public pages; dashboard/admin/payment-result routes remain noindex and are not added to the sitemap.
- Public homepage, informational pages, and the public extension-guide page use a five-minute shared CDN cache with stale-while-revalidate. Login, subscription, dashboard, admin, and payment-result routes retain their explicit private/no-store policy.
- Content-hashed Next.js assets use a one-year immutable cache. Public images/logos/fonts use a shorter browser/CDN policy because their filenames are not content hashes.
- Login, subscription, dashboard, admin, and payment-result route shells explicitly use private, no-store headers. The API host also keeps private, no-store globally. Authenticated responses, user-specific data, live quotes, and WebSocket traffic are not made publicly cacheable. No blanket cache rule is added to guest and logged-in API routes because that could leak account-specific responses.
- No SEO claim, canonical URL, robots rule, or cache header is changed in this pass without a demonstrated defect.
