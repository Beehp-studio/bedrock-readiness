# Legal basics and privacy (LEGAL, PRIV, MONEY, LIC) — not legal advice

## Contents
- Privacy (stage 2)
- Legal basics (stage 3)
- Money (stage 3)
- Licences (stage 1)

## Privacy (stage 2)
- **PRIV-1** No third-party trackers, pixels or ad scripts. Any analytics are first-party or opt-in, numbers only, and
  listed in the privacy policy. Loading a tracking pixel before consent is a common source of lawsuits.
- **PRIV-2** Logs and error reports carry no personal data, tokens or secrets; redact before writing.
- **PRIV-3** A retention schedule (what's kept, for how long, then deleted) and a way for a user to export their data.
- **PRIV-4** Sensitive personal data encrypted at rest; personal data never in URLs or query strings.
- **AUTH-3** Account deletion inside the app (required by app stores too), removing personal data and derived copies.
- **PRIV-5** Pages load nothing from other companies' servers by default. A font, script, stylesheet or image fetched
  from its vendor tells that vendor every visitor's address and the page they were on, before any consent; a court
  has awarded damages against a site for exactly that with web fonts. Self-host them. Any outside host a page really needs (a payment
  form, a human check) is on a short written allow-list, enforced by the Content Security Policy and named in the
  privacy policy. Pictures a person chooses (a cover from a search, a pasted image address) can't be self-hosted or
  listed in full: name the sources the app itself offers, and say in the privacy policy that a picture's own site sees
  the visitor's address. Script proof: every outside host that a page, stylesheet or the CSP names for scripts, styles,
  fonts, frames and connections is on the allow-list, and every picture host is named in the privacy policy. Break: add
  a font link to the vendor's servers.
- **PRIV-6** Private answers are never cached or leaked through addresses and referrers (security-abuse.md).

## Legal basics (stage 3)
- **LEGAL-1** Terms and a privacy policy that match what the app actually does, including every processor it uses.
  Write each point in plain words, a sentence or two: what is kept, why, and for how long. That's the usual length,
  and readers skip anything longer. Check every fact against the code before writing it. For example: "Sign-in cookie:
  keeps you signed in on this device. It holds a random session id, nothing else, and lasts 30 days."
- **LEGAL-2** An age gate suited to the audience (13+ is common; under-18s may need a parent to buy). Some app-store
  and state laws now require age checks for apps; check the current rules for the markets you ship in.
- **LEGAL-3** One-click unsubscribe on every non-account email (CAN-SPAM and similar); no marketing texts without opt-in (TCPA).
- **LEGAL-4** Every marketing claim has proof on file ("cut setup time by half in a 20-person test", not "the best"); AI claims especially
  (regulators have fined unproven AI claims). A chatbot's promises can bind the company.
- **LEGAL-5** If the app hosts other people's content (uploads, share links), register a copyright (DMCA) agent and
  name it in the terms with how notices, counter-notices and repeat infringers are handled. Safe harbour depends on it.
- Alt text on every meaningful image is now A11Y-3 (stage 2); missing alt text is a common basis for accessibility suits.
- Biometrics (face matching, fingerprints) only with explicit consent where the law requires it.
- **LEGAL-8** Who it's for. The terms say the minimum age in one sentence ("not for children under 13" is the usual
  line; younger needs the children's-privacy steps for each market, which is a project of its own). Sign-up asks
  where there are accounts (LEGAL-2 tests the gate). Nothing is knowingly kept from a child: an account found to be
  under age is closed and its data removed. No face templates, fingerprints or voice prints are stored without
  explicit consent; picture features that describe a whole photo are not identifiers, features that recognise a
  person are. Script proof, from the repo: the terms page's source contains the age sentence and sign-up refuses without the
  confirmation.
  Break: remove the sentence from the terms. The owner signs any `manual` pass.

- **LEGAL-7** EU and UK users: a lawful basis for each kind of processing; consent before non-essential cookies or
  tracking (ePrivacy); data processing agreements with every processor; access, export and deletion requests answered
  within the legal deadline (one month under GDPR); international transfers covered.
- These are a starting list for the US, EU and UK, not legal advice. Other markets (Canada, Brazil, Australia,
  California's privacy law and others) add their own rules: check the ones you ship to.

## Money (stage 3)
- **MONEY-1** A double click can't charge twice; refunds and chargebacks count once; paid access ends only when nothing
  paid remains; trials can't restart with the same identity.
- **MONEY-2** Use a merchant of record or a provider that handles receipts, sales tax and VAT.
- Digital goods sold inside iOS and Android apps use the store's in-app purchase.

## Licences (stage 1)
- **LIC-1** The app's own licence (or EULA) chosen; third-party licences compatible with how it's distributed, and
  credited (a THIRD-PARTY-NOTICES file); fonts and images licensed for the use.

