// The one way this project starts a test or automation browser (bedrock DEV-4).
//
// Copy this file into the project (for example tests/helpers/browser-launch.mjs), set APP below, and start every
// browser through it. The DEV-4 scanner then allows a browser launch in this file and nowhere else.
//
//   import { withBrowser } from './helpers/browser-launch.mjs';
//   await withBrowser({}, async (page) => {
//     await page.goto('http://localhost:8787/');
//     // measure, click, read the accessibility tree ...
//   });
//
// What it promises:
//   1. One kept profile. The browser always starts on the same profile folder, outside the repo, and this file never
//      deletes it. On Windows a Chromium browser asks the system whether the account's password is blank, by trying
//      to sign in with an empty one, whenever its profile doesn't already hold the answer. Each ask counts as a failed
//      sign-in, so a suite that makes a new profile per test can lock the account in minutes. This helper writes the
//      answer into the kept profile before every start, so the browser never asks: not even the first time.
//   2. One browser at a time, on the whole machine. A lock file shared by every project that uses this helper makes a
//      second run wait its turn, whichever project, terminal or account it comes from (a CI runner installed as a
//      service is another account). A lock left by a run that crashed clears itself.
//   3. Never a fresh profile by accident. A profile inside the system's temp folder is refused, and so is making more
//      than MAX_NEW_PROFILES new profiles within ten minutes (a typo or a random folder name can't start a storm).
//   4. No passkey prompt reaches the system. A page that asks for a passkey gets a software authenticator instead,
//      and Windows' own passkey window is switched off: with nobody there to answer, each prompt would fail, and on
//      Windows those failures count against the account too.
//   5. It closes what it starts: close() shuts the browser and frees the lock, also when the test throws.
//
// It needs Playwright in the project (`npm i -D playwright`) unless you pass your own `launch` function.
// Needs Node 18 or newer. No other dependency.

import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const APP = 'my-app'; // the profile folder's name: one per project

export const MAX_NEW_PROFILES = 3; // new profiles allowed on this machine within NEW_PROFILE_WINDOW_MS
export const NEW_PROFILE_WINDOW_MS = 10 * 60 * 1000;
const HEARTBEAT_MS = 15 * 1000; // how often a running browser says it still holds the lock
const STALE_MS = 2 * 60 * 1000; // a lock nobody has touched for this long was left behind by a crash

// Where the lock lives: one folder for the whole machine, so a run under another account (a CI runner installed as a
// service) waits its turn too. On Windows that is under ProgramData, which every account can read and write its own
// files in; elsewhere, and when a root is given by hand, it sits beside the profiles. BROWSER_LOCK_DIR moves it.
export function lockFolder(root = profileRoot()) {
  if (process.env.BROWSER_LOCK_DIR) return path.resolve(process.env.BROWSER_LOCK_DIR);
  if (process.platform === 'win32' && root === profileRoot() && !process.env.BROWSER_PROFILE_ROOT) {
    return path.join(process.env.ProgramData || 'C:\\ProgramData', 'test-browser-lock');
  }
  return root;
}

// Where this account's kept profiles live, one folder per project. A profile belongs to one account, so this is
// under the account's own folder. Set BROWSER_PROFILE_ROOT to move it (for example in CI, to a folder the runner
// keeps between jobs).
export function profileRoot() {
  if (process.env.BROWSER_PROFILE_ROOT) return path.resolve(process.env.BROWSER_PROFILE_ROOT);
  if (process.platform === 'win32') {
    return path.join(process.env.LOCALAPPDATA || path.join(os.homedir(), 'AppData', 'Local'), 'test-browser-profiles');
  }
  if (process.platform === 'darwin') return path.join(os.homedir(), 'Library', 'Application Support', 'test-browser-profiles');
  return path.join(process.env.XDG_STATE_HOME || path.join(os.homedir(), '.local', 'state'), 'test-browser-profiles');
}

// A path with every alias resolved (a symlinked temp folder, a Windows short name), also when its last parts don't
// exist yet: the nearest folder that does exist is resolved, and the rest is put back on.
const real = (p) => {
  let cur = path.resolve(p);
  const rest = [];
  for (;;) {
    try {
      return path.join(fs.realpathSync.native(cur), ...rest);
    } catch {
      const parent = path.dirname(cur);
      if (parent === cur) return path.resolve(p);
      rest.unshift(path.basename(cur));
      cur = parent;
    }
  }
};

const inside = (child, parent) => {
  const rel = path.relative(real(parent), real(child));
  return rel === '' || (!rel.startsWith('..') && !path.isAbsolute(rel));
};

// The kept profile folder for an app. Throws for a folder that would not be kept.
export function profileDir(app = APP, root = profileRoot()) {
  if (!/^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/.test(app)) {
    throw new Error(`browser-launch: "${app}" can't be a profile name (letters, digits, dot, dash, underscore)`);
  }
  if (inside(root, os.tmpdir())) {
    throw new Error(
      `browser-launch: ${root} is inside the system's temp folder, so the profile would not be kept. ` +
        'A browser on a fresh profile is what this helper exists to prevent. Set BROWSER_PROFILE_ROOT to a folder that stays.',
    );
  }
  return path.join(root, app);
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function alive(pid) {
  try {
    process.kill(pid, 0);
    return true;
  } catch (e) {
    return e.code === 'EPERM'; // it exists, but belongs to someone else
  }
}

function holder(lockFile) {
  try {
    const info = JSON.parse(fs.readFileSync(lockFile, 'utf8'));
    return { ...info, touched: fs.statSync(lockFile).mtimeMs };
  } catch {
    return null; // unreadable or just removed: try again
  }
}

// Wait for the machine-wide turn. Returns a function that gives the turn back.
async function takeTurn(lockDir, fallbackDir, app, { waitMs, staleMs, heartbeatMs, log }) {
  let lockFile = path.join(lockDir, 'one-browser.lock');
  const token = `${process.pid}-${Date.now()}-${Math.random().toString(36).slice(2)}`;
  const deadline = Date.now() + waitMs;
  let said = false;
  let unreadableSince = 0;
  // The shared folder can't be written from this account: keep the turn among this account's own runs instead.
  const useOwnFolder = (e) => {
    const own = path.join(fallbackDir, 'one-browser.lock');
    if (lockFile === own) throw e;
    log(`browser-launch: can't use the shared lock folder ${lockDir} (${e.code}); using ${fallbackDir}`);
    lockFile = own;
  };
  for (;;) {
    try {
      fs.mkdirSync(path.dirname(lockFile), { recursive: true });
    } catch (e) {
      useOwnFolder(e);
      continue;
    }
    try {
      fs.writeFileSync(lockFile, JSON.stringify({ pid: process.pid, app, token, since: new Date().toISOString() }), { flag: 'wx' });
      break;
    } catch (e) {
      if (e.code !== 'EEXIST') {
        useOwnFolder(e);
        continue;
      }
    }
    const h = holder(lockFile);
    // Left behind: its process is gone, it stopped saying it is alive, or it has been unreadable for ten seconds
    // (cut short while being written). Ten seconds by this process's own clock, not the file's.
    unreadableSince = h ? 0 : unreadableSince || Date.now();
    const leftBehind = h ? !alive(h.pid) || Date.now() - h.touched > staleMs : Date.now() - unreadableSince > 10_000;
    if (leftBehind) {
      const again = holder(lockFile);
      if (h && (!again || again.token !== h.token)) continue; // someone else already took it over
      try {
        fs.rmSync(lockFile, { force: true });
        continue;
      } catch {
        // another account's file, which this one may not remove. Its run is over, so nothing is running: go ahead.
        log(`browser-launch: a finished run left its lock behind and it can't be cleared from this account (${lockFile}); starting`);
        return () => {};
      }
    }
    if (Date.now() > deadline) {
      throw new Error(
        `browser-launch: another browser run has had the turn for too long (${h ? `${h.app}, process ${h.pid}, since ${h.since}` : 'unknown'}). ` +
          'Only one runs at a time. Wait for it, or stop that process; the lock clears itself once it is gone.',
      );
    }
    if (!said && h) {
      log(`browser-launch: waiting for ${h.app} (process ${h.pid}) to finish; one browser at a time`);
      said = true;
    }
    await sleep(250);
  }
  const beat = setInterval(() => {
    try {
      const now = new Date();
      fs.utimesSync(lockFile, now, now);
    } catch {
      /* the lock is gone; release() will notice */
    }
  }, heartbeatMs);
  beat.unref();
  let released = false;
  const release = () => {
    if (released) return;
    released = true;
    clearInterval(beat);
    process.removeListener('exit', release);
    const h = holder(lockFile);
    if (h && h.token === token) fs.rmSync(lockFile, { force: true });
  };
  process.once('exit', release);
  return release;
}

// Make the profile folder if it isn't there yet. A new one is counted, and too many in a short time is refused.
function keepProfile(root, dir, log) {
  if (fs.existsSync(dir) && fs.readdirSync(dir).length > 0) return false;
  const book = path.join(root, 'new-profiles.log');
  const now = Date.now();
  let recent = [];
  try {
    recent = fs
      .readFileSync(book, 'utf8')
      .split('\n')
      .map((line) => Date.parse(line.split(' ')[0]))
      .filter((t) => Number.isFinite(t) && now - t < NEW_PROFILE_WINDOW_MS);
  } catch {
    /* no book yet */
  }
  if (recent.length >= MAX_NEW_PROFILES) {
    throw new Error(
      `browser-launch: ${recent.length} new browser profiles were made on this machine in the last ten minutes; refusing to make another. ` +
        'Each new profile can count as a failed sign-in on Windows. Use the kept profile, or wait ten minutes.',
    );
  }
  fs.mkdirSync(dir, { recursive: true });
  fs.appendFileSync(book, `${new Date(now).toISOString()} ${path.basename(dir)}\n`);
  log(`browser-launch: first run on this machine for this project; made the kept profile ${dir}`);
  return true;
}

// Chromium keeps the answer to "is the account's password blank?" in the profile's Local State file, and asks the
// system again only when it isn't there or is older than the password. Writing it before each start means it never
// asks. Chromium stores the time as microseconds since 1 January 1601.
function holdTheAnswer(dir) {
  if (process.platform !== 'win32') return;
  const file = path.join(dir, 'Local State');
  let state = {};
  try {
    state = JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch {
    /* a new profile, or a file the browser will rewrite anyway */
  }
  if (typeof state !== 'object' || state === null || Array.isArray(state)) state = {};
  const had = typeof state.password_manager === 'object' && state.password_manager ? state.password_manager : {};
  state.password_manager = {
    ...had,
    os_password_blank: false,
    os_password_last_changed: String((Date.now() + 11644473600000) * 1000),
  };
  fs.writeFileSync(file, JSON.stringify(state));
}

// Windows' own passkey window is switched off by a browser flag. An args list that already switches features off
// keeps its own and gains this one (the browser reads only the last such flag).
const NO_SYSTEM_PASSKEYS = 'WebAuthenticationUseNativeWinApi';
const FLAG = '--disable-features=';
function withoutSystemPasskeys(args = []) {
  if (process.platform !== 'win32') return args;
  const others = args.filter((a) => !a.startsWith(FLAG));
  const off = args.filter((a) => a.startsWith(FLAG)).flatMap((a) => a.slice(FLAG.length).split(',')).filter(Boolean);
  return [...others, FLAG + [...new Set([...off, NO_SYSTEM_PASSKEYS])].join(',')];
}

// Every page, as it opens, gets a software authenticator, so a passkey request is answered inside the browser.
// Works on Chromium (it uses the DevTools protocol); on another browser it does nothing.
async function softwarePasskeys(context) {
  if (typeof context.newCDPSession !== 'function') return;
  const guard = async (page) => {
    try {
      const cdp = await context.newCDPSession(page);
      await cdp.send('WebAuthn.enable');
      await cdp.send('WebAuthn.addVirtualAuthenticator', {
        options: {
          protocol: 'ctap2',
          transport: 'internal',
          hasResidentKey: true,
          hasUserVerification: true,
          isUserVerified: true,
          automaticPresenceSimulation: true,
        },
      });
    } catch {
      /* not Chromium, or the page closed first */
    }
  };
  context.on?.('page', (page) => void guard(page));
  for (const page of context.pages?.() ?? []) await guard(page);
}

async function playwrightLaunch(dir, options) {
  let chromium;
  try {
    ({ chromium } = await import('playwright'));
  } catch {
    throw new Error('browser-launch: Playwright is not installed here (npm i -D playwright), and no `launch` function was given');
  }
  return chromium.launchPersistentContext(dir, options);
}

// Start the browser. Options:
//   app        profile name (default: APP above)
//   headless   default true
//   options    passed to the launch (viewport, channel: 'chrome', args ...)
//   waitMs     how long to wait for another run to finish (default 10 minutes)
//   launch     (profileDir, options) => a Playwright BrowserContext; default: Playwright's Chromium, kept profile
//   log        where the two status lines go (default console.error)
// Returns { context, page, profile, firstRun, close }. Always call close(), or use withBrowser().
export async function launchBrowser({
  app = APP,
  headless = true,
  options = {},
  waitMs = 10 * 60 * 1000,
  launch = playwrightLaunch,
  log = (line) => console.error(line),
  root = profileRoot(),
  lockDir = lockFolder(root),
  staleMs = STALE_MS,
  heartbeatMs = HEARTBEAT_MS,
} = {}) {
  const dir = profileDir(app, root);
  fs.mkdirSync(root, { recursive: true });
  const release = await takeTurn(lockDir, root, app, { waitMs, staleMs, heartbeatMs, log });
  let context;
  try {
    const firstRun = keepProfile(root, dir, log);
    holdTheAnswer(dir);
    context = await launch(dir, { headless, ...options, args: withoutSystemPasskeys(options.args) });
    await softwarePasskeys(context);
    const page = context.pages?.()[0] ?? (await context.newPage());
    let closed = false;
    const close = async () => {
      if (closed) return;
      closed = true;
      try {
        await context.close(); // closes the browser; the profile folder stays
      } finally {
        release();
      }
    };
    return { context, page, profile: dir, firstRun, close };
  } catch (e) {
    try {
      await context?.close();
    } catch {
      /* nothing more to close */
    }
    release();
    throw e;
  }
}

// Start the browser, run fn(page, context), and close it whatever happens.
export async function withBrowser(opts, fn) {
  const b = await launchBrowser(opts);
  try {
    return await fn(b.page, b.context, b);
  } finally {
    await b.close();
  }
}
