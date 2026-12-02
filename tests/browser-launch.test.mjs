// Tests for templates/browser-launch.mjs. No browser is ever started: every launch goes to a stand-in.
// Run by tests/test_bedrock.py (which points BROWSER_TEST_ROOT at a folder outside the system's temp folder as this
// process sees it), or by hand: BROWSER_TEST_ROOT=<a new folder> node --test tests/browser-launch.test.mjs
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const TEMPLATE = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'templates', 'browser-launch.mjs');
const { launchBrowser, withBrowser, profileDir, lockFolder, MAX_NEW_PROFILES } = await import(new URL(`file://${TEMPLATE.replace(/\\/g, '/')}`));

const BASE = process.env.BROWSER_TEST_ROOT;
assert.ok(BASE, 'set BROWSER_TEST_ROOT to an empty folder that is not inside the temp folder');
let n = 0;
const newRoot = () => {
  const dir = path.join(BASE, `root-${++n}`);
  fs.mkdirSync(dir, { recursive: true });
  return dir;
};

// A stand-in for Playwright's launchPersistentContext: records what it was asked, starts nothing.
function standIn() {
  const calls = [];
  const launch = async (dir, options) => {
    const state = path.join(dir, 'Local State');
    const ctx = {
      dir,
      options,
      closed: false,
      sent: [],
      before: fs.existsSync(state) ? fs.readFileSync(state, 'utf8') : null, // what the profile held when the browser started
      pages: () => [{ name: 'page' }],
      on: (event, fn) => void (ctx[`on_${event}`] = fn),
      newCDPSession: async (page) => ({ send: async (method, params) => void ctx.sent.push([page.name, method, params]) }),
      close: async () => void (ctx.closed = true),
    };
    fs.writeFileSync(path.join(dir, 'Preferences'), '{}'); // what a browser leaves in its profile
    calls.push(ctx);
    return ctx;
  };
  return { calls, launch };
}
const quiet = { log: () => {} };

test('the profile is one kept folder: made once, reused, never deleted', async () => {
  const root = newRoot();
  const s = standIn();
  const first = await launchBrowser({ app: 'toy', root, launch: s.launch, ...quiet });
  assert.equal(first.profile, path.join(root, 'toy'));
  assert.equal(first.firstRun, true);
  assert.equal(s.calls[0].dir, first.profile); // the launch got the kept folder, not one of its own
  assert.equal(s.calls[0].options.headless, true);
  await first.close();
  assert.ok(s.calls[0].closed);
  assert.ok(fs.existsSync(path.join(first.profile, 'Preferences')), 'the profile is still there after close');
  const second = await launchBrowser({ app: 'toy', root, launch: s.launch, ...quiet });
  assert.equal(second.profile, first.profile);
  assert.equal(second.firstRun, false);
  await second.close();
  assert.ok(fs.existsSync(first.profile));
  assert.equal(fs.readFileSync(path.join(root, 'new-profiles.log'), 'utf8').trim().split('\n').length, 1);
});

test('a profile in the temp folder is refused, and so is a name that could leave the root', async () => {
  const s = standIn();
  const tmpRoot = path.join(os.tmpdir(), 'would-be-fresh');
  await assert.rejects(launchBrowser({ app: 'toy', root: tmpRoot, launch: s.launch, ...quiet }), /temp folder/);
  assert.throws(() => profileDir('toy', os.tmpdir()), /temp folder/);
  assert.throws(() => profileDir('../elsewhere', newRoot()), /profile name/);
  assert.throws(() => profileDir('', newRoot()), /profile name/);
  assert.equal(s.calls.length, 0);
  assert.ok(!fs.existsSync(tmpRoot));
  // The temp folder is often known by two names (a symlink on macOS, a short name on Windows). A profile folder that
  // doesn't exist yet is refused under either name.
  const target = path.join(newRoot(), 'temp-by-its-real-name');
  const alias = path.join(newRoot(), 'temp-by-another-name');
  fs.mkdirSync(target);
  fs.symlinkSync(target, alias, 'junction');
  const before = { ...process.env };
  try {
    for (const k of ['TEMP', 'TMP', 'TMPDIR']) process.env[k] = alias;
    assert.equal(path.resolve(os.tmpdir()), alias);
    assert.throws(() => profileDir('toy', path.join(target, 'not', 'made', 'yet')), /temp folder/);
    assert.throws(() => profileDir('toy', path.join(alias, 'not-made-yet')), /temp folder/);
    for (const k of ['TEMP', 'TMP', 'TMPDIR']) process.env[k] = target;
    assert.throws(() => profileDir('toy', path.join(alias, 'not-made-yet')), /temp folder/);
    assert.equal(profileDir('toy', path.join(BASE, 'kept', 'not-made-yet')), path.join(BASE, 'kept', 'not-made-yet', 'toy'));
  } finally {
    for (const k of ['TEMP', 'TMP', 'TMPDIR']) {
      if (k in before) process.env[k] = before[k];
      else delete process.env[k];
    }
  }
});

test('one browser at a time: a second run waits, then gets its turn', async () => {
  const root = newRoot();
  const s = standIn();
  const first = await launchBrowser({ app: 'one', root, launch: s.launch, ...quiet });
  await assert.rejects(launchBrowser({ app: 'two', root, launch: s.launch, waitMs: 400, ...quiet }), /one runs at a time/i);
  assert.equal(s.calls.length, 1, 'the second browser was never started');
  const waiting = launchBrowser({ app: 'two', root, launch: s.launch, waitMs: 5000, ...quiet });
  await new Promise((r) => setTimeout(r, 300));
  assert.equal(s.calls.length, 1);
  await first.close();
  const second = await waiting;
  assert.equal(s.calls.length, 2);
  await second.close();
  assert.ok(!fs.existsSync(path.join(root, 'one-browser.lock')));
});

test('a lock left by a run that died is taken over; one still held is not', async () => {
  const root = newRoot();
  const s = standIn();
  const dead = spawnSync(process.execPath, ['-e', '']).pid; // a process that has already ended
  const lock = path.join(root, 'one-browser.lock');
  fs.writeFileSync(lock, JSON.stringify({ pid: dead, app: 'crashed', token: 'x', since: 'earlier' }));
  const b = await launchBrowser({ app: 'toy', root, launch: s.launch, waitMs: 2000, ...quiet });
  await b.close();
  // a live process that stopped touching its lock (hung, or its number was reused): stale after staleMs
  fs.writeFileSync(lock, JSON.stringify({ pid: process.pid, app: 'hung', token: 'y', since: 'earlier' }));
  const old = new Date(Date.now() - 60_000);
  fs.utimesSync(lock, old, old);
  const c = await launchBrowser({ app: 'toy', root, launch: s.launch, waitMs: 2000, staleMs: 30_000, ...quiet });
  await c.close();
  assert.equal(s.calls.length, 2);
});

test('the lock can live in a folder every account shares; if that folder is closed to this account, its own is used', async () => {
  const root = newRoot();
  const shared = path.join(newRoot(), 'shared');
  const s = standIn();
  const first = await launchBrowser({ app: 'toy', root, lockDir: shared, launch: s.launch, ...quiet });
  assert.ok(fs.existsSync(path.join(shared, 'one-browser.lock')), 'the lock is in the shared folder');
  assert.ok(!fs.existsSync(path.join(root, 'one-browser.lock')));
  assert.equal(first.profile, path.join(root, 'toy')); // the profile stays with the account
  await assert.rejects(launchBrowser({ app: 'two', root: newRoot(), lockDir: shared, launch: s.launch, waitMs: 300, ...quiet }), /one runs at a time/i);
  await first.close();
  assert.ok(!fs.existsSync(path.join(shared, 'one-browser.lock')));
  // a shared folder this account can't make or write (here: a file is in the way)
  const blocked = path.join(newRoot(), 'not-a-folder');
  fs.writeFileSync(blocked, '');
  const said = [];
  const b = await launchBrowser({ app: 'toy', root, lockDir: blocked, launch: s.launch, log: (line) => said.push(line) });
  assert.ok(fs.existsSync(path.join(root, 'one-browser.lock')), 'the lock fell back to the account\'s own folder');
  assert.match(said.join('\n'), /can't use the shared lock folder/);
  await b.close();
  // where it lives by default: beside the profiles when a root is given by hand, or wherever BROWSER_LOCK_DIR says
  assert.equal(lockFolder(root), process.env.BROWSER_LOCK_DIR ? path.resolve(process.env.BROWSER_LOCK_DIR) : root);
});

test('a run that holds the turn keeps saying so, so a long run is not taken over', async () => {
  const root = newRoot();
  const s = standIn();
  const first = await launchBrowser({ app: 'long', root, launch: s.launch, heartbeatMs: 50, staleMs: 400, ...quiet });
  await new Promise((r) => setTimeout(r, 700)); // longer than staleMs
  await assert.rejects(launchBrowser({ app: 'other', root, launch: s.launch, waitMs: 300, staleMs: 400, ...quiet }), /one runs at a time/i);
  await first.close();
});

test('the turn is given back when the launch fails or the test throws', async () => {
  const root = newRoot();
  const s = standIn();
  await assert.rejects(
    launchBrowser({ app: 'toy', root, launch: async () => Promise.reject(new Error('no browser here')), ...quiet }),
    /no browser here/,
  );
  assert.ok(!fs.existsSync(path.join(root, 'one-browser.lock')));
  await assert.rejects(
    withBrowser({ app: 'toy', root, launch: s.launch, ...quiet }, async () => {
      throw new Error('the test failed');
    }),
    /the test failed/,
  );
  assert.ok(s.calls[0].closed, 'the browser was closed');
  assert.ok(!fs.existsSync(path.join(root, 'one-browser.lock')));
  assert.equal(await withBrowser({ app: 'toy', root, launch: s.launch, ...quiet }, async (page) => page.name), 'page');
});

test('a storm of new profiles is stopped; the kept one still works', async () => {
  const root = newRoot();
  const s = standIn();
  for (let i = 0; i < MAX_NEW_PROFILES; i++) {
    await (await launchBrowser({ app: `app-${i}`, root, launch: s.launch, ...quiet })).close();
  }
  await assert.rejects(launchBrowser({ app: 'one-too-many', root, launch: s.launch, ...quiet }), /refusing to make another/);
  assert.ok(!fs.existsSync(path.join(root, 'one-too-many')));
  assert.ok(!fs.existsSync(path.join(root, 'one-browser.lock')), 'the refusal gave the turn back');
  await (await launchBrowser({ app: 'app-0', root, launch: s.launch, ...quiet })).close(); // an existing profile is fine
  assert.equal(s.calls.length, MAX_NEW_PROFILES + 1);
});

test('the browser never has to ask the system about the password, and no passkey prompt leaves it', async () => {
  const root = newRoot();
  const s = standIn();
  const args = ['--lang=en', '--disable-features=Translate'];
  const first = await launchBrowser({ app: 'toy', root, launch: s.launch, options: { args }, ...quiet });
  const ctx = s.calls[0];
  // every page gets a software authenticator: the one already open, and any opened later
  assert.deepEqual(ctx.sent.map((x) => x[1]), ['WebAuthn.enable', 'WebAuthn.addVirtualAuthenticator']);
  assert.equal(ctx.sent[1][2].options.automaticPresenceSimulation, true);
  ctx.on_page({ name: 'popup' });
  await new Promise((r) => setTimeout(r, 20));
  assert.deepEqual(ctx.sent.slice(2).map((x) => [x[0], x[1]]), [['popup', 'WebAuthn.enable'], ['popup', 'WebAuthn.addVirtualAuthenticator']]);
  if (process.platform === 'win32') {
    // the answer was in the profile before the browser started, on the very first run
    const held = JSON.parse(ctx.before).password_manager;
    assert.equal(held.os_password_blank, false);
    assert.ok(Number(held.os_password_last_changed) > 13_000_000_000_000_000); // microseconds since 1601: after 2012
    // the system's own passkey window is off, and the caller's own switched-off feature is kept in the one flag
    assert.deepEqual(ctx.options.args, ['--lang=en', '--disable-features=Translate,WebAuthenticationUseNativeWinApi']);
  } else {
    assert.equal(ctx.before, null);
    assert.deepEqual(ctx.options.args, args);
  }
  await first.close();
  // what the browser wrote into Local State is kept; the answer is written again before the next start
  const file = path.join(first.profile, 'Local State');
  fs.writeFileSync(file, JSON.stringify({ browser: { kept: 1 }, password_manager: { os_password_last_changed: '1', other: 2 } }));
  const second = await launchBrowser({ app: 'toy', root, launch: s.launch, ...quiet });
  const again = JSON.parse(s.calls[1].before);
  assert.equal(again.browser.kept, 1);
  assert.equal(again.password_manager.other, 2);
  if (process.platform === 'win32') {
    assert.equal(again.password_manager.os_password_blank, false);
    assert.notEqual(again.password_manager.os_password_last_changed, '1');
  }
  await second.close();
});

test('the file itself never deletes a profile, makes a temp one, or launches without one', () => {
  const src = fs.readFileSync(TEMPLATE, 'utf8').replace(/\/\/.*$/gm, '');
  assert.ok(!/mkdtemp/.test(src), 'no temporary profile');
  assert.ok(!/\.launch\(/.test(src), 'no launch without a profile folder');
  assert.equal((src.match(/launchPersistentContext\(/g) || []).length, 1);
  // the only things it ever removes are its own lock file
  for (const m of src.matchAll(/\b(?:rmSync|rm|unlinkSync|unlink|rmdirSync|rmdir)\(([^)]*)\)/g)) {
    assert.match(m[1], /^lockFile\b/, `it removes something other than its lock: ${m[0]}`);
  }
});
