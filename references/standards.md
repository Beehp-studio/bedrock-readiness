# Standards map: where each outside standard lands in the checklist

Standards last read: 2026-11-30

The checklist is bedrock's own, but it has to cover what the public standards cover. This file maps every part of each
standard to check IDs, so a gap shows as an empty row, and lists what is left out on purpose. Read the standards
again once a year, or when one publishes a new version (`doctor.py` says when the date above is over a year old):
fetch each standard's own list, walk this file row by row, and turn any row with no check, or a check that no longer
covers it, into a new or tightened check (checklist.md, "Adding, tightening or retiring a check").

## Contents
- OWASP ASVS 5.0
- OWASP Top 10:2025
- OWASP API Security Top 10 (2023)
- OWASP MASVS (phone apps)
- WCAG 2.2, levels A and AA
- NIST SSDF (SP 800-218)
- SLSA
- Cloudflare Workers best practices
- Lessons that became checks
- Left out on purpose

## OWASP ASVS 5.0
Stage 2 aims at Level 1, stage 3 at Level 2. Mapped by chapter, because requirement numbers move between
releases; chapters were reorganised too between 4.0 and 5.0, so re-map the table when a new major version comes out.
A chapter with a check beside it isn't proof every requirement in it is met: walk the chapter's own list when
re-reading.

| Chapter | Checks |
|---|---|
| V1 Encoding and Sanitization | WEB-2, WEB-7, WEB-8 |
| V2 Validation and Business Logic | INP-1, ABU-1, ABU-5, ABU-8, ABU-9, ABU-13, ABU-14, MONEY-1, JOB-1 |
| V3 Web Frontend Security | WEB-1, WEB-3, WEB-6, WEB-7, WEB-9, PRIV-5 |
| V4 API and Web Service | ABU-11, AUTHZ-3, AUTHZ-4, WEB-10, WEB-11 |
| V5 File Handling | WEB-5, ABU-7, MEM-4 |
| V6 Authentication | AUTH-1, AUTH-4, AUTH-5, AUTH-8, AUTH-9, ABU-8, A11Y-5 |
| V7 Session Management | AUTH-2, AUTH-6, AUTH-8, WEB-3 |
| V8 Authorization | AUTHZ-1, AUTHZ-2, AUTHZ-3, AUTHZ-4 |
| V9 Self-contained Tokens | AUTH-7 |
| V10 OAuth and OIDC | AUTH-7 |
| V11 Cryptography | SEC-10, SEC-17, AUTH-1, PRIV-4 |
| V12 Secure Communication | WEB-9, NET-3, MOB-1 |
| V13 Configuration | SEC-2, SEC-9, SEC-14, SEC-16, WEB-11, OPS-10 |
| V14 Data Protection | PRIV-2, PRIV-3, PRIV-4, PRIV-6, AUTH-3 |
| V15 Secure Coding and Architecture | SEC-3, SEC-4, SEC-18, SEC-19, SEC-11, JOB-1, API-2, WEB-8 |
| V16 Security Logging and Error Handling | LOG-1, PRIV-2, SEC-5, DATA-2, OBS-1, WEB-11 |
| V17 WebRTC | left out (see the end) |

## OWASP Top 10:2025

| Category | Checks |
|---|---|
| A01 Broken Access Control (now includes server-side request forgery) | AUTHZ-1, AUTHZ-2, AUTHZ-3, AUTHZ-4, WEB-3, WEB-4, WEB-6 |
| A02 Security Misconfiguration | WEB-11, WEB-1, SEC-9, LOC-1, OPS-10 |
| A03 Software Supply Chain Failures | SEC-3, SEC-4, SEC-18, SEC-19, REL-6, REL-7, REL-12, REL-16 |
| A04 Cryptographic Failures | SEC-10, SEC-17, AUTH-1, PRIV-4, WEB-9, NET-3 |
| A05 Injection | WEB-2, WEB-7, WEB-8, AI-1 |
| A06 Insecure Design | SEC-11, ABU-1 to ABU-14, MONEY-1, OPS-11 |
| A07 Authentication Failures | AUTH-1, AUTH-2, AUTH-4, AUTH-5, AUTH-6, AUTH-7, AUTH-8, AUTH-9, ABU-8 |
| A08 Software or Data Integrity Failures | REL-2, REL-6, REL-7, REL-14, WEB-8, WEB-10, PRIV-5 |
| A09 Security Logging and Alerting Failures | LOG-1, OBS-1, OPS-3, DATA-2 |
| A10 Mishandling of Exceptional Conditions | SEC-5, INP-1, NET-1, NET-2 |

## OWASP API Security Top 10 (2023)

| Risk | Checks |
|---|---|
| API1 Broken Object Level Authorization | AUTHZ-1 |
| API2 Broken Authentication | AUTH-1, AUTH-5, AUTH-6, AUTH-7, ABU-8 |
| API3 Broken Object Property Level Authorization | AUTHZ-4 |
| API4 Unrestricted Resource Consumption | ABU-1, ABU-2, ABU-7, ABU-11, ABU-14, API-1, COST-1, COST-2, AI-5, AI-9 |
| API5 Broken Function Level Authorization | AUTHZ-2, AUTHZ-3 |
| API6 Unrestricted Access to Sensitive Business Flows | ABU-5, ABU-9, ABU-14, MONEY-1 |
| API7 Server Side Request Forgery | WEB-4 |
| API8 Security Misconfiguration | WEB-11, WEB-1, WEB-3 |
| API9 Improper Inventory Management | OPS-10, OPS-9 |
| API10 Unsafe Consumption of APIs | NET-2, NET-1, NET-3 |

## OWASP MASVS (phone apps)
Eight control groups, 24 controls. Server-side controls are met by the same checks as for a web app.

| Group | Checks |
|---|---|
| MASVS-STORAGE-1, -2 | SEC-13, MOB-3, PRIV-2 |
| MASVS-CRYPTO-1, -2 | SEC-10, SEC-17 |
| MASVS-AUTH-1 (sign-in and authorisation, on the server), -2 (unlocking on the device), -3 (a re-check before sensitive actions) | AUTH-1, AUTH-7, AUTHZ-3; MOB-3; AUTH-2 |
| MASVS-NETWORK-1, -2 | MOB-1, NET-3 (certificate pinning: left out, see the end) |
| MASVS-PLATFORM-1, -2, -3 | MOB-2, MOB-1, MOB-3 |
| MASVS-CODE-1, -2, -3, -4 | MOB-4, SEC-3, SEC-4, MOB-2, INP-1 |
| MASVS-RESILIENCE-1 to -4 | only "no debugging in release builds" (MOB-3); the rest left out, see the end |
| MASVS-PRIVACY-1 to -4 | PRIV-1, PRIV-3, MOB-3, STORE-1, LEGAL-1 |

## WCAG 2.2, levels A and AA

| Success criteria | Check |
|---|---|
| 1.1.1 Non-text Content; 4.1.2 Name, Role, Value; 4.1.3 Status Messages | A11Y-3 |
| 1.2.1 to 1.2.5 audio and video alternatives, captions, audio description | A11Y-7 |
| 1.3.1 Info and Relationships; 1.3.2 Meaningful Sequence; 1.3.5 Identify Input Purpose; 1.4.5 Images of Text | A11Y-8 |
| 1.3.3 Sensory Characteristics; 1.3.4 Orientation | A11Y-9 |
| 1.4.1 Use of Color; 1.4.2 Audio Control; 1.4.12 Text Spacing; 1.4.13 Content on Hover or Focus | A11Y-9 |
| 1.4.3 Contrast (Minimum); 1.4.11 Non-text Contrast | UX-2 |
| 1.4.4 Resize Text; 1.4.10 Reflow; 3.1.1 Language of Page; 3.1.2 Language of Parts | A11Y-7 |
| 2.1.1 Keyboard; 2.1.2 No Keyboard Trap; 2.4.3 Focus Order; 2.4.7 Focus Visible; 2.4.11 Focus Not Obscured | A11Y-1 |
| 2.1.4 Character Key Shortcuts | A11Y-10 |
| 2.2.1 Timing Adjustable; 2.2.2 Pause, Stop, Hide | A11Y-9 |
| 2.3.1 Three Flashes or Below Threshold | A11Y-2 |
| 2.4.1 Bypass Blocks; 2.4.2 Page Titled; 2.4.4 Link Purpose; 2.4.5 Multiple Ways; 2.4.6 Headings and Labels | A11Y-8 |
| 2.5.1 Pointer Gestures; 2.5.2 Pointer Cancellation; 2.5.3 Label in Name | A11Y-10 |
| 2.5.4 Motion Actuation | A11Y-9 |
| 2.5.7 Dragging Movements; 2.5.8 Target Size (Minimum); 3.3.8 Accessible Authentication | A11Y-5 |
| 3.2.1 On Focus; 3.2.2 On Input; 3.2.3 Consistent Navigation; 3.2.4 Consistent Identification; 3.2.6 Consistent Help | A11Y-10 |
| 3.3.1 Error Identification; 3.3.2 Labels or Instructions; 3.3.3 Error Suggestion | A11Y-6 |
| 3.3.4 Error Prevention (Legal, Financial, Data); 3.3.7 Redundant Entry | A11Y-10 |
| a pass with a real screen reader (no single criterion; catches what the automatic checks can't) | A11Y-4 |

## NIST SSDF (SP 800-218)

| Practice | Checks |
|---|---|
| PO.1 security requirements written | this checklist, SEC-11 |
| PO.2 roles and responsibilities | OPS-9, OPS-5 |
| PO.3 supporting toolchains | REL-1, REL-7, REL-15 |
| PO.4 criteria for security checks | stages and gates (`lint_baseline.py --gate`) |
| PO.5 secure environments for development and builds | SEC-8, SEC-9, REL-12, REL-16, DEV-4, DEV-5 |
| PS.1 protect code from tampering | REL-14, REL-3, SEC-8 |
| PS.2 a way to verify a release | REL-2, REL-6 |
| PS.3 archive and protect each release | REL-6, REL-4, REL-9 |
| PW.1, PW.2 design to meet the requirements, and review the design | SEC-11, SEC-6 |
| PW.4 reuse well-secured software | SEC-3, SEC-4, SEC-18, LIC-1 |
| PW.5 secure coding | the WEB, AUTH and AUTHZ checks, SEC-5, SEC-10 |
| PW.6 build settings | REL-6, REL-7 |
| PW.7 review and analyse code | REL-15 |
| PW.8 test executable code | REL-1, REL-10, SEC-7 |
| PW.9 secure by default | WEB-11, LOC-1, AUTHZ-3 |
| RV.1 find vulnerabilities continuously | SEC-4, SEC-12, SEC-6 |
| RV.2 assess, prioritise and fix | SEC-19 |
| RV.3 find root causes | OPS-11 |

## SLSA

| Level | Checks |
|---|---|
| Build L1: provenance exists | REL-6 |
| Build L2: a hosted build platform signs the provenance | REL-6, REL-7 |
| Build L3: hardened, isolated builds | left out for now, see the end; REL-12 keeps a self-hosted runner to trusted code |
| Source track: protected branches, history kept, review | REL-14, REL-3, REL-15 |

## Cloudflare Workers best practices
From Cloudflare's own best-practices page (also the `workers-best-practices` skill, where installed).

| Practice | Where |
|---|---|
| Stream large or unbounded bodies | MEM-4, ABU-11 |
| No secrets in source or config; use the secret store | SEC-1, SEC-9, SEC-14 |
| No `Math.random()` for tokens or IDs | SEC-10 |
| Async work is awaited, returned or given to `ctx.waitUntil()` | API-2 |
| No mutable request state at module level | API-2, MEM-3 |
| Compare secrets with the Web Crypto pattern, not `==` | SEC-17 |
| `passThroughOnException()` isn't error handling | SEC-5 |
| Logs and traces switched on, with sampling | OBS-1, DATA-2, PRIV-2 (decide it; write the reason if logs stay off) |
| Compatibility date kept current; bindings instead of REST calls; generated binding types; placement near a regional database | `platforms/cloudflare-workers.md` (guidance, not a check) |

## Lessons that became checks
Every incident ends in a check (OPS-11). The ones so far, some from the apps bedrock grew up with and some from what
went wrong for other people:

| What went wrong | Check |
|---|---|
| Test browsers started with a fresh profile each time; on Windows each one made a failed sign-in and the account locked | DEV-4 |
| A live payment key was pasted into a chat | SEC-14, SEC-15 |
| A month of hosted CI minutes ran out; a self-hosted runner would have run other people's pull requests | REL-11, REL-12, REL-13, REL-16 |
| Agent and model use ran far past what the task needed | DEV-5, AI-9 |
| Web fonts loaded from their vendor's servers (a court awarded a visitor damages for it) | PRIV-5 |
| An API key shipped in a front end, where anyone could read and use it | SEC-16 |
| A flood on a site with no spending alerts or caps produced a very large bill | COST-1, COST-2 |
| No statement of who the app is for (children's data) | LEGAL-8 |
| Text messages and emails with no rate limits | ABU-14 |
| Dev servers, helpers and startup entries left behind; memory used up | DEV-1, EXIT-1 to EXIT-7, MEM-1 to MEM-7 |

## Left out on purpose
Each with the reason, and what would bring it back.
- **ASVS Level 3:** for systems where a breach costs lives or very large sums. Back when an app holds `sensitive-data`
  for other people at scale.
- **ASVS V17 WebRTC, and the WebSocket part of V4:** no app uses either. Add a check before the first one does (for
  WebSockets: the origin is checked and the connection is signed in like any request).
- **MASVS-RESILIENCE (anti-tamper, obfuscation, anti-debug, device integrity):** these protect value kept on the
  device (in-app payments, licence checks, game state). The phone apps here keep their value on the server. Back when
  an app sells or unlocks something on the device itself.
- **Certificate pinning (MASVS-NETWORK-2):** a pin that isn't rotated in time locks every user out. Back with
  `sensitive-data`, together with a tested rotation path.
- **SLSA Build L3:** needs a build platform that isolates builds from each other and signs provenance the build can't
  forge. Back when installers are shipped to the public from CI (REL-6 moves from L2 to L3).
- **WCAG AAA:** the target is AA. Individual AAA criteria are worth taking where cheap (2.5.5 target size of 44 px
  is already the rule for primary touch targets in A11Y-5).
