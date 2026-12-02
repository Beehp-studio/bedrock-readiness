# Python desktop, tray and local-server apps: how to meet the checks

- **LOC-1** Bind servers to `127.0.0.1`; refuse requests whose Host isn't `localhost`/`127.0.0.1` (DNS rebinding);
  require an Origin or a custom header for writes; cap request bodies. Anything exposed to the LAN needs pairing with a
  growing lock-out.
- **MEM-2** Measure the whole process tree: a small script sampling `psutil.Process(pid).memory_info()` (`private`
  on Windows, `rss`/`uss` elsewhere) for the process and its children every 30 s.
- **MEM-3** `functools.lru_cache(maxsize=N)`, never `maxsize=None` on anything keyed by path or request; module-level
  dicts get a cap or an expiry.
- **MEM-5** onnxruntime: `SessionOptions.intra_op_num_threads`, `enable_cpu_mem_arena=False` or
  `arena_extend_strategy="kSameAsRequested"`; torch: import lazily, `torch.set_num_threads`, free CUDA memory
  (`torch.cuda.empty_cache()`) after jobs; load weights without keeping a second copy; release the model after an idle timeout.
- **MEM-4** Pillow: `Image.MAX_IMAGE_PIXELS` set; open, thumbnail, close; stream file copies with `shutil.copyfileobj`
  in chunks and verify in chunks.
- **EXIT-1** Track every child (`subprocess.Popen`), terminate them on exit and on signals; on Windows put children in
  a Job Object with kill-on-close; idle servers stop after a timeout.
- **EXIT-2** Startup entries (Startup folder, Run key, LaunchAgent) only after the user opts in; the uninstaller removes them.
  Test the uninstall half only where `APPDATA` (or `HOME`) is a scratch folder: the test refuses to run otherwise, so
  running it by hand can't remove the owner's real shortcuts. Proofs never touch the real data folder or open windows.
- **EXIT-3** A `cleanup` command (or the installer's) removes everything the app ever registered, including names used
  by older versions; a script proof lists startup entries, scheduled tasks and Run keys and fails on any that point
  into the repo, a `.venv` or a retired name.
- **EXIT-4** Script proof: sample the app's processes for 10 minutes idle (tray only, window closed) and fail above
  0.5% average CPU or any GPU engine use. Typical cause: a loop with a short sleep, a progress timer left running, or an
  animated tray icon.
- **EXIT-5** Each folder the app writes to (logs, cache, backups, thumbnails, temp) has a written limit, pruned after
  each write. The test writes past the limit in a scratch folder and checks the oldest files are gone. A backup kept
  before every update keeps the newest 3.
- **EXIT-6** Start helpers inside a Windows job object with kill-on-close (or give each a parent-PID check every few
  seconds), so killing the main process in Task Manager ends them too. The test starts the app, kills it with
  `taskkill /F`, waits 5 s and fails if any child is still alive.
- **DIST-1** Windows names a startup entry and a process after the executable's own description. A bare `pythonw.exe`
  shows up as "Python" in Startup apps and Task Manager. Every shipped Python desktop app bundles its interpreter
  inside its own executable instead: PyInstaller or Nuitka (one `.exe` with an icon and a version resource: product
  name, company, version), or Briefcase. Set an AppUserModelID so taskbar and notifications use the app's name. This
  isn't disguise; it's how a finished app is shipped. Until it ships, a dev build may run from a `.venv`, but it
  doesn't register itself at login. Sign the executable by stage 3 (SmartScreen warns about unsigned downloads).
- **PLAT-1** `pathlib` everywhere; test long paths (>260 on Windows), spaces, non-ASCII, case-insensitive matches.
- **REL-2** Updates: signed manifest, size and hash checked, applied on next launch or when idle.
- **PLAT-2** Per-monitor DPI awareness on Windows; test 150% and 200% scaling.
- Tests that open a WebView or browser go through one launch helper and run one at a time (see dev-habits.md).

