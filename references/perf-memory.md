# Memory and speed (MEM, EXIT, WEBMEM, API, PLAT)

## Contents
- Default budgets (the numbers)
- Every machine, not just the developer's
- Local processes
- Servers and Workers
- Pages in the browser
- Measuring

## Default budgets (the numbers)
An app writes its own budget (MEM-1, PERF-2). It may be stricter than these. A looser number needs its reason written
beside it, or the check stays open. "Modest device" is a 2020-era laptop with 8-16 GB and integrated graphics, or a
mid-range phone.

| What | Default | Check |
|---|---|---|
| Desktop or local process, idle | 1 GB committed or less | MEM-1, MEM-2 |
| Desktop or local process, working | 2 GB committed or less | MEM-1, MEM-2 |
| Back to idle after a job | within 60 s, commit within 15% or 100 MB of idle | MEM-7 |
| Flat after warm-up | the last 5 min of a 10 min run within 5% or 20 MB of the 5 before | MEM-2 |
| Sampling | commit and working set every 30 s, 10 min idle and 10 min in use | MEM-2 |
| Worker or serverless function | half the platform's memory limit (64 MB on a 128 MB isolate) | MEM-1, MEM-3 |
| Page, JS heap after 10 min of use | 150 MB or less | WEBMEM-1 |
| Page, steady climb | a second snapshot 5 min later within 10% or 10 MB | WEBMEM-1 |
| Hidden or minimised | no polling, no animation, no timer under a minute | WEBMEM-1, EXIT-4 |
| Idle in the background | under 0.5% CPU averaged over 10 min, no graphics use | EXIT-4 |
| List length before paging or virtualising | 200 rows | WEBMEM-2 |
| Image served | at most twice its shown size, lazy, with set dimensions | WEBMEM-2 |
| Cold start to usable | 3 s desktop, 2 s phone | PERF-2 |
| An action answers | within 100 ms; progress shown after 400 ms; done or still showing progress at 1 s | PERF-2, UX-3 |
| Server answer, its own time (no outside calls) | 200 ms or less for the heaviest route | PERF-3 |
| Queries per request | 10 or fewer, a fixed number (no N+1) | API-1 |
| CPU per request on Workers | under half the plan's CPU limit; p99 under 50 ms on a paid plan | API-1 |
| Page weight | script on first load 200 KB compressed, the whole first view 1 MB | PERF-1, PERF-3 |
| Core Web Vitals, throttled mid-range phone | LCP 2.5 s, INP 200 ms, CLS 0.1 | PERF-1 |

## Every machine, not just the developer's
The developer's machine is the best case. Budgets are written for a modest device and checked before each release:
- A 2020-era laptop, 8-16 GB RAM, integrated graphics, on Windows and macOS. Starting points for a desktop app: idle
  under 1 GB committed, under 2 GB while working, back near idle within a minute of finishing.
- A mid-range Android and an older iPhone for anything on a phone.
- Graceful on small machines: check free memory before big jobs; work in batches; fall back to CPU or a smaller model
  instead of failing; never grab memory because it's there.
- Quiet when idle or hidden: no polling loops or heavy timers while minimised or the tab is hidden; respect battery
  saver and reduced motion.
- Leaves nothing behind (EXIT-1/2): closing ends every process it started; no startup entry, service or scheduled task
  unless the user turned it on; uninstall removes them all.
- Field reporting, if any, is opt-in, numbers only (memory, timings, device class), never content or personal data,
  and disclosed in the privacy policy.

## Local processes (desktop apps, tray apps, local servers)
- **MEM-2** Measured, not guessed: commit (private bytes) and working set logged every 30 s for 10 minutes idle and 10
  minutes in use. Commit stays flat after warm-up. A large commit with a tiny working set means a reserved arena or
  an eager import, not a leak: still counts against the budget.
- **MEM-3** No unbounded caches: module-level dicts and lists, memoisation without a size, caches keyed by path or
  request. Each has a size or age limit.
- **MEM-5** ML runtimes: load models lazily, once, and release after an idle period; cap thread pools (each thread
  can reserve its own buffers) and runtime arenas; don't import heavy frameworks unless used; don't keep a second copy
  of weights made while loading.
- **MEM-4** Full-resolution images and arrays released after use; previews made one at a time; big files streamed in
  pieces; copies streamed and verified in pieces.
- **EXIT-1** Threads, timers and file handles closed; the process exits completely on close or Ctrl+C; idle servers
  stop themselves after a timeout.
- **MEM-6** A memory-ceiling test in the suite ("commit below X after processing N items") so a leak can't return unnoticed.
- **PLAT-1** Paths: long paths, spaces, non-ASCII, case-insensitive file systems, every supported OS.
- **MEM-7** Gives memory back and copes on a small machine. Test: run the heaviest job, wait 60 s, and compare commit
  with idle (within 15% or 100 MB). Before a big job the app reads free memory and picks a batch size or a smaller
  model; a test pretends only 1 GB is free and expects a smaller batch or a plain message, never a crash. Break: keep
  the job's results in a module-level list.
- **EXIT-7** See dev-habits.md: test runs and dev scripts stop everything they start.

## Servers and Workers
- No module-level state that grows across requests: isolates and processes are reused, so it leaks until restarted.
- Large bodies streamed, not buffered; never read a whole upload or download into memory.
- **API-1** CPU time per request checked on the heaviest routes; hot queries indexed; no N+1 loops; pagination on
  every list. As numbers: a test counts the queries the heaviest routes make (a wrapper around the database handle)
  and fails above the route's fixed number (10 unless written down) or when the count grows with the number of rows;
  `EXPLAIN QUERY PLAN` shows no full scan on a table that grows; every list has a maximum page size the server
  enforces. Break: fetch each row's detail inside the loop.
- **API-2** No request state at module scope; background work awaited or handed to the platform (security-abuse.md).
- **PERF-3** A speed-budget test in the suite, next to the memory one. Pick the heaviest request or the main action,
  give it a realistic amount of data, time it several times and compare the median with the written number (allow
  for a slow test machine by measuring the app's own time, not the network). For a page, the test adds up the
  compressed size of what the first load fetches. It has to fail when the number is passed: check that once by
  breaking it. Break: add a needless full read of the data, or a wait, inside the handler.

## Pages in the browser
Every check here that opens a browser (WEBMEM-1, WEBMEM-2, MEM-6 on a page, PERF-1's Web Vitals) starts it with the
project's one launch helper; `templates/browser-launch.mjs` is that helper, ready to copy (DEV-4, dev-habits.md).
- **WEBMEM-1** Listeners, intervals and observers removed when a view closes; object URLs revoked; long lists
  virtualised or paginated; images lazy-loaded and sized; animations on transform and opacity only, paused when hidden.
  Budget: 150 MB of JS heap after 10 minutes of real use, with no steady climb (a second snapshot 5 minutes later
  within 10% or 10 MB).
- **WEBMEM-2** Lists and pictures. A list past 200 rows is virtualised or paged. Every image has `loading="lazy"`
  (except the first screen's), a width and height or an aspect ratio so the page doesn't jump, and a source no more
  than twice its shown size (thumbnails, `srcset`). Object URLs are released. On a mid-range phone the page isn't
  thrown away and reloaded when you come back to it. Script proof: every `<img>` in the pages and templates has the
  attributes; a browser test, through the project's launch helper, opens a long list and counts the rows in the page.
  Break: drop the lazy attribute and the dimensions from the list's row template.

## Measuring
- Desktop and local: a logger script sampling the process tree's private bytes and working set every 30 s.
- Web: DevTools heap snapshots before and after 5-10 minutes of use, CPU throttling for the mid-range device.
- Write the numbers, the date and the device into the app's standing page or BASELINE notes.
