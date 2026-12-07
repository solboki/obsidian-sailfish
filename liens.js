// Links meant for other applications (web pages, mail, phone numbers...).
//
// In a Flatpak, Obsidian hands them to the desktop portal, which Sailfish
// does not have: nothing happens. They are given to Sailfish's own opening
// service instead (org.sailfishos.fileservice, reached through gdbus, which
// the Flatpak runtime has), which also knows the Android applications.
(() => {
  if (window.__sailfishLiens) return "ok";
  if (typeof require !== "function" || !window.electron) return "wait";
  window.__sailfishLiens = true;
  const { execFile } = require("child_process");
  const externe = (u) => /^(https?|mailto|tel|sms|geo):/i.test(String(u));
  window.__sailfishService = (methode, adresse, suite) => execFile("gdbus",
    ["call", "--session", "--dest", "org.sailfishos.fileservice", "--object-path", "/",
     "--method", "org.sailfishos.fileservice." + methode, String(adresse)],
    (erreur, sortie) => suite && suite(erreur ? String(erreur.message || erreur) : sortie));
  const ouvrir = (u) => window.__sailfishService("openUrl", u);

  const natif = window.open;
  window.open = function (u, ...reste) {
    if (externe(u)) { ouvrir(u); return null; }
    return natif.call(window, u, ...reste);
  };
  for (const shell of [electron.shell, electron.remote && electron.remote.shell]) {
    if (!shell || !shell.openExternal) continue;
    const avant = shell.openExternal;
    try {
      Object.defineProperty(shell, "openExternal", { configurable: true, value: (u, ...reste) => {
        if (externe(u)) { ouvrir(u); return Promise.resolve(); }
        return avant.call(shell, u, ...reste);
      } });
    } catch (e) { /* read-only on this object: window.open still covers ordinary links */ }
  }
  return "set";
})()
