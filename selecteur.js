// Folder and file chooser for Obsidian (vault manager, settings), drawn in
// the page.
//
// The desktop build asks GTK for a folder or a file: a desktop dialog, tiny on a phone,
// whose popovers Lipstick shows as separate windows. Obsidian calls it
// synchronously, which a chooser drawn in the page cannot answer; so the first
// call opens this chooser and answers "cancelled", and once a folder is picked
// the same Obsidian button is pressed again and gets the folder as its answer.
(() => {
  if (window.__sailfishDossier) return "ok";
  if (!document.body || typeof require !== "function" || !window.electron) return "wait";
  window.__sailfishDossier = true;
  const fs = require("fs"), path = require("path"), os = require("os");
  const langue = (typeof i18next !== "undefined" && i18next.language) || (window.moment && moment.locale()) || "";
  const fr = String(langue).startsWith("fr");
  const T = fr
    ? { choisir: "Choisir ce dossier", annuler: "Annuler", nouveau: "Nouveau dossier", creer: "Créer",
        nom: "Nom du dossier", vide: "Aucun sous-dossier", parent: "Dossier parent", titre: "Choisir un dossier",
        fichier: "Choisir un fichier", rien: "Rien à choisir ici" }
    : { choisir: "Choose this folder", annuler: "Cancel", nouveau: "New folder", creer: "Create",
        nom: "Folder name", vide: "No subfolder", parent: "Parent folder", titre: "Choose a folder",
        fichier: "Choose a file", rien: "Nothing to choose here" };

  let choisi = null;  // folder picked, waiting for Obsidian to ask again
  let bouton = null;  // the Obsidian button that asked
  document.addEventListener("click", (e) => {
    const b = e.target.closest && e.target.closest("button");
    if (b && !b.closest("#sailfish-dossier")) bouton = b;
  }, true);

  const dialog = electron.remote.dialog;
  const natif = dialog.showOpenDialogSync;
  Object.defineProperty(dialog, "showOpenDialogSync", { configurable: true, value: (...args) => {
    const o = args[args.length - 1] || {};
    const p = o.properties || [];
    if (!p.includes("openDirectory") && !p.includes("openFile")) return natif.apply(dialog, args);
    if (choisi !== null) { const c = choisi; choisi = null; return [c]; }
    // file mode: the extensions accepted, null for any
    let ext = null;
    if (!p.includes("openDirectory")) {
      ext = [];
      for (const f of o.filters || []) ext.push(...(f.extensions || []).map((x) => x.toLowerCase()));
      if (!ext.length || ext.includes("*")) ext = "*";
    }
    ouvrir(o.title, o.defaultPath, ext);
    return undefined;
  } });

  const style = document.createElement("style");
  style.textContent = `
    #sailfish-dossier { position: fixed; inset: 0; z-index: 10000; display: flex; flex-direction: column;
      background: var(--background-primary, #1c1c1c); color: var(--text-normal, #ddd); font-size: 16px; }
    #sailfish-dossier .sd-tete { padding: 28px 16px 8px; }
    #sailfish-dossier .sd-titre { font-weight: 600; font-size: 18px; }
    #sailfish-dossier .sd-chemin { color: var(--text-accent, #a78bfa); word-break: break-all; margin-top: 6px; }
    #sailfish-dossier .sd-liste { flex: 1; overflow-y: auto; border-top: 1px solid var(--background-modifier-border, #333);
      border-bottom: 1px solid var(--background-modifier-border, #333); }
    #sailfish-dossier .sd-ligne { padding: 14px 16px; min-height: 48px; box-sizing: border-box; }
    #sailfish-dossier .sd-ligne:active { background: var(--background-modifier-hover, #333); }
    #sailfish-dossier .sd-discret { color: var(--text-muted, #999); }
    #sailfish-dossier .sd-fichier { color: var(--text-accent, #a78bfa); }
    #sailfish-dossier .sd-pied { display: flex; flex-wrap: wrap; gap: 8px; padding: 12px 16px 20px; justify-content: flex-end; }
    #sailfish-dossier button { min-height: 44px; padding: 0 16px; font-size: 16px; }
    #sailfish-dossier input { flex: 1; min-width: 0; min-height: 44px; font-size: 16px; }
    #sailfish-dossier .sd-nouveau { display: flex; gap: 8px; padding: 8px 16px; }`;
  document.head.appendChild(style);

  function el(type, classe, texte, parent) {
    const e = document.createElement(type);
    if (classe) e.className = classe;
    if (texte) e.textContent = texte;
    if (parent) parent.appendChild(e);
    return e;
  }

  // ext: null to choose a folder, otherwise the file extensions accepted ("*" for any)
  function ouvrir(titre, depart, ext) {
    fermer();
    let ici = depart && fs.existsSync(depart) ? depart : path.join(os.homedir(), "Documents");
    if (!fs.existsSync(ici)) ici = os.homedir();
    const boite = el("div", "", "", document.body);
    boite.id = "sailfish-dossier";
    const tete = el("div", "sd-tete", "", boite);
    el("div", "sd-titre", titre || (ext ? T.fichier : T.titre), tete);
    const chemin = el("div", "sd-chemin", "", tete);
    const liste = el("div", "sd-liste", "", boite);
    const nouveau = el("div", "sd-nouveau", "", boite);
    nouveau.style.display = "none";
    const nom = el("input", "", "", nouveau);
    nom.type = "text";
    nom.placeholder = T.nom;
    const creer = el("button", "mod-cta", T.creer, nouveau);
    const pied = el("div", "sd-pied", "", boite);
    const bAnnuler = el("button", "", T.annuler, pied);
    const bNouveau = el("button", "", T.nouveau, pied);
    const bChoisir = el("button", "mod-cta", T.choisir, pied);

    function montrer() {
      chemin.textContent = ici;
      liste.textContent = "";
      if (path.dirname(ici) !== ici) {
        el("div", "sd-ligne sd-discret", "↑  " + T.parent, liste).onclick = () => { ici = path.dirname(ici); montrer(); };
      }
      const dossiers = [], fichiers = [];
      try {
        for (const d of fs.readdirSync(ici, { withFileTypes: true })) {
          if (d.name.startsWith(".")) continue;
          let dossier = d.isDirectory();
          if (d.isSymbolicLink()) { try { dossier = fs.statSync(path.join(ici, d.name)).isDirectory(); } catch (e) { continue; } }
          if (dossier) dossiers.push(d.name);
          else if (ext && (ext === "*" || ext.includes(path.extname(d.name).slice(1).toLowerCase()))) fichiers.push(d.name);
        }
      } catch (e) { el("div", "sd-ligne sd-discret", String(e.message || e), liste); }
      const tri = (a, b) => a.localeCompare(b);
      for (const d of dossiers.sort(tri)) {
        el("div", "sd-ligne", d + (ext ? " /" : ""), liste).onclick = () => { ici = path.join(ici, d); montrer(); };
      }
      for (const f of fichiers.sort(tri)) {
        el("div", "sd-ligne sd-fichier", f, liste).onclick = () => rendre(path.join(ici, f));
      }
      if (!dossiers.length && !fichiers.length) el("div", "sd-ligne sd-discret", ext ? T.rien : T.vide, liste);
      liste.scrollTop = 0;
    }
    bAnnuler.onclick = fermer;
    bNouveau.onclick = () => { nouveau.style.display = nouveau.style.display === "none" ? "flex" : "none"; if (nouveau.style.display !== "none") nom.focus(); };
    creer.onclick = () => {
      const n = nom.value.trim();
      if (!n || n.includes("/")) return;
      try { fs.mkdirSync(path.join(ici, n)); } catch (e) { nom.value = ""; nom.placeholder = String(e.message || e); return; }
      ici = path.join(ici, n); nom.value = ""; nouveau.style.display = "none"; montrer();
    };
    function rendre(chemin) {
      fermer();
      choisi = chemin;
      if (bouton && bouton.isConnected) bouton.click();
      choisi = null;  // not asked for after all: forget it
    }
    bChoisir.onclick = () => rendre(ici);
    if (ext) { bChoisir.style.display = "none"; bNouveau.style.display = "none"; }
    montrer();
  }

  function fermer() {
    const b = document.getElementById("sailfish-dossier");
    if (b) b.remove();
  }
  return "set";
})()
