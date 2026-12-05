// Folder and file chooser for Obsidian and its plugins (vault manager,
// settings, PDF and image export), drawn in the page.
//
// The desktop build asks GTK for a folder or a file: a desktop dialog, tiny on a phone,
// whose popovers Lipstick shows as separate windows. Obsidian calls it
// synchronously, which a chooser drawn in the page cannot answer; so the first
// call opens this chooser and answers "cancelled", and once a folder is picked
// the same Obsidian button is pressed again and gets the folder as its answer.
// The asynchronous calls (showOpenDialog, showSaveDialog) are simply answered
// once the choice is made.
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
        fichier: "Choisir un fichier", rien: "Rien à choisir ici", enregistrer: "Enregistrer",
        sous: "Enregistrer sous", remplacer: "Remplacer ?", nomFichier: "Nom du fichier" }
    : { choisir: "Choose this folder", annuler: "Cancel", nouveau: "New folder", creer: "Create",
        nom: "Folder name", vide: "No subfolder", parent: "Parent folder", titre: "Choose a folder",
        fichier: "Choose a file", rien: "Nothing to choose here", enregistrer: "Save",
        sous: "Save as", remplacer: "Replace?", nomFichier: "File name" };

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
    const ext = p.includes("openDirectory") ? null : extensions(o.filters);
    ouvrir({ titre: o.title, depart: o.defaultPath, ext, rendre: (chemin) => {
      choisi = chemin;
      if (bouton && bouton.isConnected) bouton.click();
      choisi = null;  // not asked for after all: forget it
    } });
    return undefined;
  } });

  // file mode: the extensions accepted, "*" for any
  function extensions(filtres) {
    const ext = [];
    for (const f of filtres || []) ext.push(...(f.extensions || []).map((x) => x.toLowerCase()));
    return !ext.length || ext.includes("*") ? "*" : ext;
  }
  const natifOuvrir = dialog.showOpenDialog;
  Object.defineProperty(dialog, "showOpenDialog", { configurable: true, value: (...args) => {
    const o = args[args.length - 1] || {};
    const p = o.properties || [];
    if (p.includes("multiSelections") || (!p.includes("openDirectory") && !p.includes("openFile"))) return natifOuvrir.apply(dialog, args);
    return new Promise((resolve) => ouvrir({
      titre: o.title, depart: o.defaultPath, ext: p.includes("openDirectory") ? null : extensions(o.filters),
      rendre: (chemin) => resolve({ canceled: false, filePaths: [chemin] }),
      annuler: () => resolve({ canceled: true, filePaths: [] }) }));
  } });
  let dernier = null;  // folder of the last file saved
  Object.defineProperty(dialog, "showSaveDialog", { configurable: true, value: (...args) => {
    const o = args[args.length - 1] || {};
    const d = o.defaultPath || "";
    // the files shown are those of the first filter, the kind being saved
    const premier = (o.filters || [])[0];
    return new Promise((resolve) => ouvrir({
      titre: o.title || T.sous, depart: path.isAbsolute(d) ? path.dirname(d) : dernier,
      ext: extensions(premier ? [premier] : []), enregistrer: path.basename(d),
      rendre: (chemin) => { dernier = path.dirname(chemin); resolve({ canceled: false, filePath: chemin }); },
      annuler: () => resolve({ canceled: true, filePath: "" }) }));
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
    #sailfish-dossier .sd-nouveau, #sailfish-dossier .sd-nom { display: flex; gap: 8px; padding: 8px 16px; }
    #sailfish-dossier .sd-nom { padding: 10px 0 0; }`;
  document.head.appendChild(style);

  function el(type, classe, texte, parent) {
    const e = document.createElement(type);
    if (classe) e.className = classe;
    if (texte) e.textContent = texte;
    if (parent) parent.appendChild(e);
    return e;
  }

  let abandon = null;  // tells the pending request that nothing was chosen

  // d.ext: null to choose a folder, otherwise the file extensions accepted
  // ("*" for any); d.enregistrer: default file name, to choose where to save;
  // d.rendre(path) and d.annuler() give the answer
  function ouvrir(d) {
    fermer();
    abandon = d.annuler || null;
    const titre = d.titre, depart = d.depart, ext = d.ext;
    const sauver = typeof d.enregistrer === "string";
    let ici = depart && fs.existsSync(depart) ? depart : path.join(os.homedir(), "Documents");
    if (!fs.existsSync(ici)) ici = os.homedir();
    const boite = el("div", "", "", document.body);
    boite.id = "sailfish-dossier";
    const tete = el("div", "sd-tete", "", boite);
    el("div", "sd-titre", titre || (ext ? T.fichier : T.titre), tete);
    const chemin = el("div", "sd-chemin", "", tete);
    // the file name sits at the top, clear of the on-screen keyboard
    let fichier = null;
    if (sauver) {
      fichier = el("input", "", "", el("div", "sd-nom", "", tete));
      fichier.type = "text";
      fichier.placeholder = T.nomFichier;
      fichier.value = d.enregistrer;
      fichier.oninput = () => { bChoisir.textContent = T.enregistrer; };
    }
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
    const bChoisir = el("button", "mod-cta", sauver ? T.enregistrer : T.choisir, pied);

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
        // when saving, touching a file takes its name
        el("div", "sd-ligne " + (sauver ? "sd-discret" : "sd-fichier"), f, liste).onclick = sauver
          ? () => { fichier.value = f; bChoisir.textContent = T.enregistrer; }
          : () => rendre(path.join(ici, f));
      }
      if (sauver) bChoisir.textContent = T.enregistrer;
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
      abandon = null;
      fermer();
      d.rendre(chemin);
    }
    bChoisir.onclick = () => {
      if (!sauver) return rendre(ici);
      const n = fichier.value.trim();
      if (!n || n.includes("/")) return fichier.focus();
      // an existing file asks for a second press
      if (fs.existsSync(path.join(ici, n)) && bChoisir.textContent !== T.remplacer) { bChoisir.textContent = T.remplacer; return; }
      rendre(path.join(ici, n));
    };
    if (ext && !sauver) { bChoisir.style.display = "none"; bNouveau.style.display = "none"; }
    montrer();
  }

  function fermer() {
    const b = document.getElementById("sailfish-dossier");
    if (b) b.remove();
    const a = abandon;
    abandon = null;
    if (a) a();
  }
  return "set";
})()
