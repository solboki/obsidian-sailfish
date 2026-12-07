#!/usr/bin/env python3
"""Adapts Obsidian's windows to the phone while it runs.

Started by the launcher next to Obsidian, it watches the DevTools port:
- main window: switches on the phone interface (app.emulateMobile), once;
- vault chooser ("starter" window, a fixed 800x650 desktop window): makes it
  fill the screen and lays it out in one column (starter.css).

Usage: veilleur.py <pid to follow>
"""
import json
import os
import sys
import time

ICI = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, ICI)
import cdp  # noqa: E402

MOBILE = """(() => {
  if (!window.app || !app.emulateMobile) return "wait";
  if (document.head && !document.getElementById("sailfish-mobile")) {
    // Below 380 px wide, Obsidian makes the side panels as wide as the screen.
    // Keep its usual 84 %, as on Android: the note stays visible beside the
    // panel, and touching it closes the panel.
    const s = document.createElement("style");
    s.id = "sailfish-mobile";
    s.textContent = ".is-phone.is-mobile { --mobile-sidebar-width: 84vw; }";
    document.head.appendChild(s);
  }
  if (!window.__sailfishCoffres) {
    // Vault management. The desktop build shows a native menu on the vault
    // name, then opens the vault manager as a second window: neither suits
    // Lipstick. The manager replaces the window instead; picking a vault
    // there opens it again.
    window.__sailfishCoffres = true;
    app.openVaultChooser = () => {
      electron.ipcRenderer.sendSync("starter");
      window.close();
    };
    for (const type of ["click", "contextmenu"]) {
      document.addEventListener(type, (e) => {
        if (e.target.closest && e.target.closest(".workspace-drawer-header-name")) {
          e.preventDefault();
          e.stopImmediatePropagation();
          if (type === "click") app.openVaultChooser();
        }
      }, true);
    }
  }
  if (localStorage.EmulateMobile) return "ok";
  app.emulateMobile(true);
  return "set";
})()"""

STARTER = """(() => {
  if (!document.body || !document.querySelector(".starter-screen")) return "wait";
  if (document.getElementById("sailfish-starter")) return "ok";
  const s = document.createElement("style");
  s.id = "sailfish-starter";
  s.textContent = %s;
  document.head.appendChild(s);
  try {
    const w = electron.remote.getCurrentWindow();
    w.setResizable(true);
    w.setMinimumSize(200, 150);
    w.setMaximumSize(10000, 10000);
    // the screen is reported in landscape: take the short side as the width
    w.setBounds({x: 0, y: 0, width: Math.min(screen.width, screen.height),
                 height: Math.max(screen.width, screen.height)});
  } catch (e) { return "style only: " + e; }
  return "set";
})()"""


def evaluer(page, code):
    ws = cdp.WS(page["webSocketDebuggerUrl"])
    ws.s.settimeout(5)
    try:
        r = ws.appel("Runtime.evaluate", expression=code, returnByValue=True)
        return r.get("result", {}).get("value")
    finally:
        ws.s.close()


def processus_principal():
    """PID of Obsidian's main process (the one without --type=)."""
    for d in os.listdir("/proc"):
        if d.isdigit():
            try:
                c = open("/proc/%s/cmdline" % d, "rb").read()
            except OSError:
                continue
            # Chromium rewrites its command line as one string
            if c.startswith(b"/app/obsidian") and b"--type=" not in c:
                return int(d)
    return None


def debloquer():
    """Obsidian no longer answers (with hardware graphics its main thread can
    end up waiting for the graphics thread): record every thread's stack in
    the launcher's log, then kill it; the launcher starts it again."""
    import ctypes
    import signal

    pid = processus_principal()
    if not pid:
        return
    print("[veilleur] Obsidian is frozen: stacks, then restart", file=sys.stderr, flush=True)
    try:
        pont = "egl-pont" in open("/proc/%d/maps" % pid).read()
        if pont:  # the bridge installs the SIGUSR2 handler
            libc = ctypes.CDLL(None)
            for t in os.listdir("/proc/%d/task" % pid):
                nom = open("/proc/%d/task/%s/comm" % (pid, t)).read().strip()
                print("[veilleur] thread", t, nom, file=sys.stderr, flush=True)
                libc.syscall(131, pid, int(t), signal.SIGUSR2)  # tgkill (aarch64)
                time.sleep(0.05)
            time.sleep(1)
    except OSError:
        pass
    # keep the log of this freeze: the launcher only keeps its last two
    try:
        import shutil

        d = os.path.expanduser("~/obsidian-sailfish-logs/gel")
        os.makedirs(d, exist_ok=True)
        shutil.copy(os.path.expanduser("~/.cache/obsidian-sailfish/journal.log"),
                    os.path.join(d, time.strftime("gel-%Y%m%d-%H%M%S.log")))
    except OSError:
        pass
    open(os.path.expanduser("~/.cache/obsidian-sailfish/relancer"), "w").close()
    try:
        os.kill(pid, signal.SIGKILL)
    except OSError:
        pass


def main():
    pid = int(sys.argv[1])
    bureau = bool(os.environ.get("OBSIDIAN_SAILFISH_BUREAU"))
    starter = STARTER % json.dumps(open(os.path.join(ICI, "starter.css")).read())
    selecteur = open(os.path.join(ICI, "selecteur.js")).read()
    liens = open(os.path.join(ICI, "liens.js")).read()
    vu = None  # time of the last answer from the DevTools port
    while os.path.exists("/proc/%d" % pid):
        time.sleep(0.5)
        try:
            pages = [p for p in cdp.pages() if p.get("type") == "page"]
            vu = time.monotonic()
        except (OSError, ValueError):
            if vu and time.monotonic() - vu > 15:
                vu = None
                debloquer()
            continue
        for p in pages:
            url = p.get("url", "")
            try:
                if url.endswith("starter.html"):
                    evaluer(p, starter)
                    evaluer(p, selecteur)
                elif url.endswith("index.html") and not bureau:
                    evaluer(p, MOBILE)
                    evaluer(p, selecteur)
                    evaluer(p, liens)
            except (OSError, ValueError, KeyError):
                pass


if __name__ == "__main__":
    main()
