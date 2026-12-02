# Mobile apps (Capacitor, native shells): how to meet the checks

> Field-tested once (one app taken to TestFlight). Still lighter than the web and desktop guides: add what each store review teaches.

## Getting ready for the stores (stage 2, before the first submission)
- **Where builds run:** a hosted Mac build service for iOS and Android store builds (Codemagic or similar; a free
  tier of a few hundred Mac minutes covers manual builds), started by hand, never on every push. Tests on every change
  run in ordinary CI instead (REL-1, REL-10): Mac minutes are the expensive ones.
- **STORE-2:** keep the native shell in its own small repo or folder (the web app stays the source). Signing goes
  through the store's API key stored in the build service; certificates and profiles live there too, never in the
  repo. The build number comes from the build service's counter, so it always rises. Prove the pipeline with one
  TestFlight or internal-testing build installed on a real phone before any review.
- **STORE-3:** stores reject a website in a box. Ship at least one thing only the app can do (the share sheet to add
  from other apps, widgets, notifications, offline). Anything the store forbids in apps (buying digital goods outside
  its payment system, donation links for non-charities, links to buy elsewhere) is hidden by one flag the shell sets,
  and a test loads the app with that flag and checks none of it shows.


## Lessons from a first TestFlight run (Capacitor, iOS)
- **Two kinds of update.** Web changes reach the app on the next open once the web app is deployed; native changes
  (icons, plugins, permissions, share sheet, push, zoom or swipe behaviour) need a new store build. Say which kind each
  fix is, or a tester reports "nothing changed" when the web fix simply isn't deployed yet.
- **Account-wide, made once:** the developer membership, the store API key, the distribution certificate and the push
  key are shared by every app on the team. Each new app needs only its own app ID, store record and profiles.
- **The shell:** `server.url` points at the live app; `allowNavigation` matches whole hosts only, so send outside
  links to the system browser from a small plugin (`shouldOverrideLoad`) rather than relying on the default hand-off.
  Subclass the bridge view controller and make the scene delegate create *your* subclass, or your plugins silently
  never register. Turn off link previews and page zoom (a double tap can zoom the page and stick), keep edge-swipe back
  (each full-screen view pushes a history entry). Swift block comments nest: `/*` inside a comment breaks the build.
- **Your own Swift files aren't in the target** after `cap add ios`; add them (and any extension target) with a script
  that runs before signing on every build and is safe to run twice. An extension's version and build must match the app's.
- **What review and the upload check look at:** the encryption flag in Info.plist (HTTPS only means exempt), a reason
  string for camera and photo library (a file input offering "Take Photo" crashes without the camera one), arm64 only,
  a privacy manifest declaring required-reason APIs, a 1024 px opaque full-bleed icon (the default framework icon is an
  instant rejection), and a launch screen.
- **Profiles go invalid** whenever a capability changes; re-save them and fetch them again in the build service. App
  groups must be configured on each ID, not just ticked.
- **Build service:** pin the Xcode version (a moving "latest" can lag the store's required SDK); take the build number
  from the service's counter (a store lookup can fall back to 0 and reuse a number); on failure print the compiler's
  error lines into the log; add a step that lists the extensions, signed entitlements and privacy manifest in the
  built package. Internal testers get builds without beta review.
- **Review:** minimum functionality (STORE-3; the share sheet plus notifications passed); no buying, prices, trials or
  desktop downloads in the app (one class on the root element hides them, tested); account deletion reachable in the
  app and working for a password-only demo account; a demo account for the reviewer; the notification prompt only after
  a meaningful action; iPad either checked at every width or not offered; a listing draft whose privacy labels match
  the privacy page.
- **Feel, before the owner tests on a phone:** no tap flash, press feedback, 44 px targets, one motion for tabs,
  everything closes on an outside tap, a swipe, a close button or Back (nothing can trap the user), nothing in the home
  bar's zone, safe areas respected.

- **STORE-1** See stores.md; account deletion inside the app; Sign in with Apple when other social sign-ins exist.
- **AUTH-1** Passkeys through the platform (associated domains / Digital Asset Links files served by the web app).
- **SEC-2** No secrets in the app bundle: anything shipped in the app is public. Use short-lived tokens from the server.
- **PRIV-1** Privacy manifest (iOS) and data safety form (Android) match what the app and its SDKs collect.
- **RANGE-1/2** Test the smallest supported phone, a tablet, and an older device; safe areas; dynamic type at the
  largest size.
- **MEM** Web views in a native shell share the phone's memory: same WEBMEM budget, lower on older phones; release
  images off-screen.
- **REL-4** Phased rollout with a halt; a server-side kill switch for features (REL-5) because store releases are slow.
- **REL-2** Over-the-air web updates (if used) are signed and can be rolled back.


## Phone-only checks (MOB-1 to MOB-4, from OWASP MASVS)
- **MOB-1** The app talks only to its own hosts, over TLS. iOS: App Transport Security stays on (no
  `NSAllowsArbitraryLoads`). Android: `usesCleartextTraffic="false"` and a network security config without cleartext
  exceptions. The web view may navigate only to an allow-list of the app's hosts (`allowNavigation`, matched as whole
  hosts), every other link opens in the system browser, and plugins (the JavaScript bridge) answer only to pages from
  that list. Script proof: read Info.plist, the manifest and the Capacitor config; break: add an arbitrary-loads
  exception or a `*` navigation rule.
- **MOB-2** What arrives from outside is untrusted: a deep link, a universal link, a custom URL scheme, a share-sheet
  item, a push payload, pasted text. Each goes through the same validation as web input, lands on a fixed list of
  screens, and never by itself signs in, pays, deletes or loads an outside page inside the app. Test the handler
  with a link to another host, a script address and an oversized value. Break: open whatever address the link names.
- **MOB-3** Nothing sensitive leaks from the phone: no secrets in the package (anything shipped is public), tokens in
  the keychain or keystore (SEC-13) and left out of device backups, nothing personal in logs, a blank or blurred
  snapshot in the app switcher for screens with private data, no keyboard learning on secret fields, and release
  builds with debugging and web-view inspection off. Ask only for the permissions the app uses, at the moment it
  needs them, with the reason in plain words. A face or fingerprint unlock releases a key held in the keychain or
  keystore; it is never just a yes the app remembers. Script proof: the release config has inspection off and the manifest
  lists only expected permissions; break: turn web-view inspection on for release builds.
- **MOB-4** Old versions can be retired: the oldest supported OS still gets security updates, and the server can
  demand a minimum app version, shown as a must-update screen, so a broken or unsafe build can be switched off without
  waiting for everyone to update. Test: an old version number gets the update screen. Break: ignore the minimum.
