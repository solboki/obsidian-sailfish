#!/usr/bin/env python3
"""Wayland relay between a recent application and Lipstick (Sailfish OS).

Lipstick only exposes wl_compositor v3; GTK/Firefox require v4
(wl_surface.damage_buffer). This relay advertises v4 to the client, binds v3
on the Lipstick side and translates damage_buffer into a whole-surface damage.
It also plays the roles Lipstick lacks: touch and keyboard broadcast, text
input (Maliit), popups shown as subsurfaces, flattening of the content
subsurface. Everything else (file descriptors included) passes through as is.

Usage: wl-relais.py <listening-socket> [lipstick-socket]
"""
import array
import collections
import os
import socket
import struct
import sys
import threading

VERBEUX = bool(os.environ.get("WL_RELAIS_DEBUG"))
APLATIR = not os.environ.get("WL_RELAIS_SANS_APLAT")
VERSION_REELLE = 3
VERSION_ANNONCEE = 4
TOUT = 0x7FFFFFFF
TAILLE_FDS = socket.CMSG_SPACE(4 * 64)


import time

DEBUT = time.monotonic()


def journal(*a):
    if VERBEUX:
        print("[wl-relais %6.2f]" % (time.monotonic() - DEBUT), *a, file=sys.stderr, flush=True)


def recevoir(sock):
    donnees, anc, _, _ = sock.recvmsg(65536, TAILLE_FDS)
    fds = []
    for niveau, typ, contenu in anc:
        if niveau == socket.SOL_SOCKET and typ == socket.SCM_RIGHTS:
            a = array.array("i")
            a.frombytes(contenu[: len(contenu) - (len(contenu) % a.itemsize)])
            fds.extend(a)
    return donnees, fds


def envoyer(sock, donnees, fds):
    if not donnees:
        return
    vue = memoryview(donnees)
    if fds:
        anc = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", fds))]
        n = sock.sendmsg([vue], anc)
        for fd in fds:
            os.close(fd)
        vue = vue[n:]
    if len(vue):
        sock.sendall(vue)


PONT = None  # PontMaliit, when the Sailfish keyboard is reachable
FAUX_NOM = 0x7F000001  # "name" of the simulated zwp_text_input_manager_v3 global

# Qt::Key -> evdev code, for the special keys sent by the keyboard
TOUCHES = {
    0x01000000: 1,  # Escape
    0x01000001: 15,  # Tab
    0x01000003: 14,  # Backspace
    0x01000004: 28,  # Enter
    0x01000005: 28,
    0x01000007: 111,  # Delete
    0x01000010: 102,  # Home
    0x01000011: 107,  # End
    0x01000012: 105,  # Left
    0x01000013: 103,  # Up
    0x01000014: 106,  # Right
    0x01000015: 108,  # Down
}


def chaine(texte):
    b = texte.encode() + b"\0"
    return struct.pack("<I", len(b)) + b.ljust((len(b) + 3) & ~3, b"\0")


def message(oid, op, corps=b""):
    return struct.pack("<IHH", oid, op, 8 + len(corps)) + corps


class SaisieTexte:
    """A zwp_text_input_v3 object simulated by the relay and wired to Maliit."""

    def __init__(self, session, oid):
        self.session = session
        self.oid = oid
        self.serie = 0
        self.actif = False
        self.attente = {}
        self.texte = b""
        self.curseur = self.ancre = 0  # in UTF-8 bytes
        self.but = 0

    def infos(self):
        avant = self.texte[: self.curseur].decode(errors="ignore")
        ancre = self.texte[: self.ancre].decode(errors="ignore")
        # zwp_text_input_v3.content_purpose -> Maliit content type
        type_maliit = {2: 1, 3: 1, 9: 1, 4: 2, 6: 3, 5: 4}.get(self.but, 0)
        return {
            "focus": True,
            "type": type_maliit,
            "texte": self.texte.decode(errors="ignore"),
            "curseur": len(avant),
            "ancre": len(ancre),
            "cache": self.but in (8, 9),
            "majuscules": self.but in (0, 7),
            # Word suggestions in ordinary text only (not URLs, numbers,
            # passwords...). WL_RELAIS_PREDICTION=0 turns them off.
            "prediction": self.but == 0 and os.environ.get("WL_RELAIS_PREDICTION", "1") != "0",
        }

    # client requests (session lock held); returns the bytes to forward
    # to Lipstick, always empty: the object does not exist there.
    def requete(self, op, msg, apres):
        if op == 0:  # destroy
            self.session.saisies.pop(self.oid, None)
            apres.append(lambda: self.session.vers_client(message(1, 1, struct.pack("<I", self.oid))))
            apres.append(lambda: PONT.cacher(self))
        elif op == 1:  # enable
            self.attente = {"actif": True}
            self.texte, self.curseur, self.ancre, self.but = b"", 0, 0, 0
            self.en_cours = ""
        elif op == 2:  # disable
            self.attente["actif"] = False
        elif op == 3:  # set_surrounding_text
            lg = struct.unpack_from("<I", msg, 8)[0]
            self.texte = bytes(msg[12 : 12 + max(lg - 1, 0)])
            self.curseur, self.ancre = struct.unpack_from("<ii", msg, 12 + ((lg + 3) & ~3))
        elif op == 5:  # set_content_type(hint, purpose)
            self.but = struct.unpack_from("<II", msg, 8)[1]
        elif op == 7:  # commit
            self.serie += 1
            if "actif" in self.attente:
                self.actif = self.attente["actif"]
                journal("saisie", "activée" if self.actif else "désactivée", "but", self.but)
                if self.actif:
                    infos = self.infos()
                    apres.append(lambda: PONT.montrer(self, infos))
                else:
                    apres.append(lambda: PONT.cacher(self))
            elif self.actif:
                infos = self.infos()
                journal("saisie : texte autour", repr(infos["texte"][-40:]), "curseur", infos["curseur"], "ancre", infos["ancre"])
                apres.append(lambda: PONT.informer(infos))
            self.attente = {}
        return b""

    # --- calls coming from Maliit (GLib thread) -----------------------
    def _fin(self):
        return message(self.oid, 5, struct.pack("<I", self.serie))

    def _rafraichir(self):
        """Chromium reports the text around the cursor as it was BEFORE applying
        what we just sent, and the keyboard would then work on outdated text
        (after a backspace it would take back the wrong word). An empty "done"
        a moment later makes Chromium report the up-to-date text."""
        def faire():
            if not self.actif or self.session.saisies.get(self.oid) is not self:
                return
            if getattr(self, "en_cours", ""):
                return  # a "done" alone would clear the word being composed; its updates report the text anyway
            self.session.vers_client(self._fin())
        for delai in (0.08, 0.3):
            t = threading.Timer(delai, faire)
            t.daemon = True
            t.start()

    def _effacer(self, debut, longueur):
        """Removes the `longueur` characters starting `debut` characters from
        the cursor (negative: before it). Chromium does not act on
        zwp_text_input_v3.delete_surrounding_text here, so the characters are
        removed with Backspace and Delete key presses."""
        if longueur <= 0:
            return
        n_avant = min(max(-debut, 0), longueur)
        n_apres = longueur - n_avant
        journal("saisie : effacer", n_avant, "avant,", n_apres, "après le curseur")
        if getattr(self, "en_cours", ""):
            # the key presses would eat the word being composed instead
            self.en_cours = ""
            self.session.vers_client(message(self.oid, 2, chaine("") + struct.pack("<ii", 0, 0)) + self._fin())
        for code, n in ((14, n_avant), (111, n_apres)):  # Backspace, Delete
            for _ in range(min(n, 64)):
                self.session.injecter_touche(code, True)
                self.session.injecter_touche(code, False)

    def texte_valide(self, texte, debut, longueur):
        self._effacer(debut, longueur)
        self.en_cours = ""
        if texte or longueur <= 0:
            self.session.vers_client(message(self.oid, 3, chaine(texte)) + self._fin())
        self._rafraichir()

    def preedition(self, texte, debut, longueur):
        # With word prediction, the keyboard takes a word already in the text
        # back into composition (after a backspace, for instance): that word
        # must be removed from the text, or it appears twice.
        self._effacer(debut, longueur)
        self.en_cours = texte
        n = len(texte.encode())
        self.session.vers_client(message(self.oid, 2, chaine(texte) + struct.pack("<ii", n, n)) + self._fin())

    def touche(self, type_qt, touche, modificateurs, texte):
        code = TOUCHES.get(touche)
        if code is not None:
            self.session.injecter_touche(code, type_qt == 6)
            if type_qt == 7:
                self._rafraichir()
        elif type_qt == 6 and texte:
            self.texte_valide(texte, 0, 0)

    def zone_clavier(self, x, y, l, h):
        pass  # Lipstick resizes the window itself when the keyboard opens

    def clavier_ferme(self):
        pass


class Session:
    def __init__(self, client, serveur):
        self.client = client
        self.serveur = serveur
        self.verrou = threading.Lock()
        self.registres = set()
        self.compositeurs = set()
        self.surfaces = set()
        self.sous_compositeurs = set()
        self.sous_surfaces = {}  # wl_subsurface id -> wl_surface id
        self.parents = {}  # child wl_surface -> [parent, x, y]
        self.regions = {}  # wl_region id -> non-empty?
        self.entree_vide = set()  # surfaces whose input region is empty
        self.sieges = set()
        self.xdg_bases = set()
        self.xdg_surfaces = set()
        self.xdg_fenetres = set()
        self.surface_de_xdg = {}
        self.surfaces_fenetres = []
        self.verrou_client = threading.Lock()
        self.derniere_serie = 1000
        self.dernier_temps = 0
        self.tactiles = set()
        self.tactiles_reels = set()  # channels Lipstick sends on
        self.pointeurs = {}  # wl_pointer id -> (dx, dy)
        self.decalages = {}  # (wl_touch, touch point id) -> (dx, dy)
        self.claviers = set()
        self.claviers_reels = set()
        self.focus_clavier = None
        self.surface_de_fenetre = {}  # xdg_toplevel -> wl_surface
        self.xdg_de_fenetre = {}  # xdg_toplevel -> xdg_surface
        self.conf_reelle = {}  # xdg_toplevel -> (width, height, states) wanted by Lipstick
        self.fantomes = set()  # ids known to the client only (dummy callback on the Lipstick side)
        self.gestionnaires_saisie = set()
        self.saisies = {}  # zwp_text_input_v3 id -> SaisieTexte
        # Popups (menus, panels): Lipstick does not deliver touches to
        # them; we present them to it as plain subsurfaces and play the
        # xdg_popup role ourselves towards the client.
        self.compte = {}
        # Firefox draws in a subsurface of its window; Lipstick only shows
        # the main surface in the app switcher thumbnails.
        # We "flatten": the content of that subsurface is sent to the
        # window surface, and what GTK drew there is discarded.
        self.aplaties = {}  # content surface -> window surface
        self.parents_aplatis = {}  # window surface -> content surface
        self.tampons_ecartes = {}  # window -> attached GTK buffer, to release on commit
        self.ss_aplaties = set()  # wl_subsurfaces known to the client only
        self.viewporters = set()
        self.positionneurs = {}  # xdg_positioner id -> settings
        self.popups = {}  # xdg_popup id (a wl_subsurface for Lipstick) -> description
        self.xdg_popups = {}  # xdg_surface id (known to the client only) -> xdg_popup id
        self.xs_detruits = set()  # xdg_surfaces destroyed on the Lipstick side without the client knowing
        self.geometries = {}  # xdg_surface id -> (x, y) of the window geometry
        # Diagnostics: last messages in both directions, printed when the
        # client leaves a compositor ping unanswered (frozen application).
        self.derniers = collections.deque(maxlen=600)
        self.ping = None  # (serial, time) of the xdg_wm_base.ping awaiting its pong
        self.ping_signale = False
        self.dernier_toucher = 0

    def vers_client(self, donnees):
        try:
            with self.verrou_client:
                self.client.sendall(donnees)
        except OSError:
            pass

    def _fantome(self, nouvel_id):
        """The client creates an object Lipstick does not know: we occupy
        the id on the Lipstick side with a wl_display.sync, whose reply we
        swallow, to keep ids contiguous."""
        self.fantomes.add(nouvel_id)
        return message(1, 0, struct.pack("<I", nouvel_id))

    def injecter_touche(self, code, appuyee):
        import time

        with self.verrou:
            claviers = list(self.claviers)
            self.derniere_serie += 1
            serie = self.derniere_serie
        t = int(time.monotonic() * 1000) & 0xFFFFFFFF
        self.vers_client(
            b"".join(message(c, 3, struct.pack("<IIII", serie, t, code, 1 if appuyee else 0)) for c in claviers)
        )

    # --- popups ----------------------------------------------------------
    def origine(self, surface):
        """Position of a surface in the coordinates of its main window."""
        x = y = 0
        vu = 0
        while surface in self.parents and vu < 16:
            surface, dx, dy = self.parents[surface]
            x += dx
            y += dy
            vu += 1
        return x, y

    def _placer(self, p, pos):
        """Computes the popup position (relative to the parent geometry)."""
        l, h = pos.get("taille", (p.get("l", 1), p.get("h", 1)))
        ax, ay, al, ah = pos.get("rect", (0, 0, 0, 0))
        ancre, gravite = pos.get("ancre", 0), pos.get("gravite", 0)
        dx, dy = pos.get("decalage", (0, 0))
        gauche, droite, haut, bas = (3, 5, 6), (4, 7, 8), (1, 5, 7), (2, 6, 8)

        def en_x(ancre, gravite, dx):
            x = ax if ancre in gauche else ax + al if ancre in droite else ax + al // 2
            return x + dx - (l if gravite in gauche else 0 if gravite in droite else l // 2)

        def en_y(ancre, gravite, dy):
            y = ay if ancre in haut else ay + ah if ancre in bas else ay + ah // 2
            return y + dy - (h if gravite in haut else 0 if gravite in bas else h // 2)

        x, y = en_x(ancre, gravite, dx), en_y(ancre, gravite, dy)
        # keep the popup inside the main window
        fl, fh = 1032, 2186
        for conf in self.conf_reelle.values():
            if conf[0] > 0 and conf[1] > 0:
                fl, fh = conf[0], conf[1]
        ox, oy = self.origine(p["parent"])
        gx, gy = self.geometries.get(p["parent_xs"], (0, 0))
        ox, oy = ox + gx, oy + gy
        # flip around the anchor if the popup overflows (flip_x = 4, flip_y = 8)
        ajust = pos.get("ajustement", 0)
        miroir = {1: 2, 2: 1, 5: 6, 6: 5, 7: 8, 8: 7}
        if ajust & 8 and not 0 <= oy + y <= fh - h:
            y2 = en_y(miroir.get(ancre, ancre), miroir.get(gravite, gravite), -dy)
            if 0 <= oy + y2 <= fh - h:
                y = y2
        miroir = {3: 4, 4: 3, 5: 7, 7: 5, 6: 8, 8: 6}
        if ajust & 4 and not 0 <= ox + x <= fl - l:
            x2 = en_x(miroir.get(ancre, ancre), miroir.get(gravite, gravite), -dx)
            if 0 <= ox + x2 <= fl - l:
                x = x2
        l, h = min(l, fl), min(h, fh)
        x = max(0, min(ox + x, fl - l)) - ox
        y = max(0, min(oy + y, fh - h)) - oy
        p.update(x=x, y=y, l=l, h=h)
        journal("popup placé en", ox + x, oy + y, "taille", l, h)

    def _position_sous_surface(self, pid):
        p = self.popups[pid]
        gx, gy = self.geometries.get(p["xs"], (0, 0))
        px, py = self.geometries.get(p["parent_xs"], (0, 0))
        sx, sy = px + p["x"] - gx, py + p["y"] - gy
        self.parents[p["surface"]] = [p["parent"], sx, sy]
        return message(pid, 1, struct.pack("<ii", sx, sy)) + message(p["parent"], 6)

    def _configurer_popup(self, pid, apres, avant=b""):
        p = self.popups[pid]
        self.derniere_serie += 1
        conf = (
            avant
            + message(pid, 0, struct.pack("<iiii", p["x"], p["y"], p["l"], p["h"]))
            + message(p["xs"], 0, struct.pack("<I", self.derniere_serie))
        )
        apres.append(lambda: self.vers_client(conf))

    def _creer_popup(self, xs, msg, apres):
        pid, parent_xs, pos_id = struct.unpack_from("<III", msg, 8)
        surface = self.surface_de_xdg.get(xs)
        parent = self.surface_de_xdg.get(parent_xs)
        sc = next(iter(self.sous_compositeurs), None)
        if not (surface and parent and sc):
            journal("popup laissé à Lipstick (parent inconnu)")
            return None
        self.xdg_surfaces.discard(xs)
        self.xs_detruits.add(xs)
        p = self.popups[pid] = {"xs": xs, "surface": surface, "parent": parent, "parent_xs": parent_xs}
        self.xdg_popups[xs] = pid
        self._placer(p, self.positionneurs.get(pos_id, {}))
        self._configurer_popup(pid, apres)
        return (
            message(xs, 0)  # xdg_surface.destroy: Lipstick will only see a subsurface
            + message(sc, 1, struct.pack("<III", pid, surface, parent))
            + message(pid, 5)  # set_desync
            + self._position_sous_surface(pid)
        )

    def _requete_popup(self, pid, op, msg, apres):
        p = self.popups[pid]
        if op == 0:  # destroy (same opcode as wl_subsurface.destroy)
            del self.popups[pid]
            self.parents.pop(p["surface"], None)
            journal("popup fermé")
            return bytes(msg) + message(p["parent"], 6)
        if op == 2:  # reposition(positioner, token)
            pos_id, jeton = struct.unpack_from("<II", msg, 8)
            self._placer(p, self.positionneurs.get(pos_id, {}))
            self._configurer_popup(pid, apres, message(pid, 2, struct.pack("<I", jeton)))
            return self._position_sous_surface(pid)
        return b""  # grab

    def _requete_xdg_popup(self, xs, op, msg, apres):
        pid = self.xdg_popups[xs]
        if op == 0:  # destroy
            del self.xdg_popups[xs]
            self.surface_de_xdg.pop(xs, None)
            self.geometries.pop(xs, None)
            apres.append(lambda: self.vers_client(message(1, 1, struct.pack("<I", xs))))
        elif op == 3 and pid in self.popups and self.popups[pid]["xs"] == xs:
            return self._position_sous_surface(pid)
        return b""

    def requete(self, msg):
        oid, op, taille = struct.unpack_from("<IHH", msg, 0)
        self.derniers.append((time.monotonic() - DEBUT, ">", oid, op, taille))
        if oid in self.xdg_bases and op == 3:  # pong
            self.ping = None
            self.ping_signale = False
        apres = []
        resultat = None
        with self.verrou:
            if op == 3 and (oid in self.xdg_surfaces or oid in self.xdg_popups):
                self.geometries[oid] = struct.unpack_from("<ii", msg, 8)
            if oid in self.aplaties:
                if op == 0:
                    self.parents_aplatis.pop(self.aplaties.pop(oid), None)
                elif op == 1 and struct.unpack_from("<I", msg, 8)[0] == 0:
                    resultat = b""  # do not remove the window content
                elif op in (1, 2, 3, 4, 6, 7, 8, 9):
                    oid = self.aplaties[oid]
                    struct.pack_into("<I", msg, 0, oid)
            elif oid in self.parents_aplatis and op in (1, 2, 4, 7, 8, 9):
                # GTK drawing on the window: discarded. The buffer is only released
                # on commit, as a compositor would: released earlier, GTK destroys
                # it while still using it and Firefox crashes (cairo assertion)
                # when the window comes back to the foreground.
                if op == 1:
                    self.tampons_ecartes[oid] = struct.unpack_from("<I", msg, 8)[0]
                resultat = b""
            elif oid in self.parents_aplatis and op == 6:
                tampon = self.tampons_ecartes.pop(oid, 0)
                if tampon:
                    apres.append(lambda: self.vers_client(message(tampon, 0)))
            if resultat is not None:
                pass
            elif oid in self.ss_aplaties:
                if op == 0:
                    self.ss_aplaties.discard(oid)
                    apres.append(lambda: self.vers_client(message(1, 1, struct.pack("<I", oid))))
                resultat = b""
            elif (
                oid in self.sous_compositeurs
                and op == 1
                and APLATIR
                and struct.unpack_from("<I", msg, 16)[0] in self.surfaces_fenetres
                and struct.unpack_from("<I", msg, 16)[0] not in self.parents_aplatis
            ):
                sid, enfant, parent = struct.unpack_from("<III", msg, 8)
                journal("sous-surface", enfant, "aplatie sur la fenêtre", parent)
                self.aplaties[enfant] = parent
                self.parents_aplatis[parent] = enfant
                self.ss_aplaties.add(sid)
                self.parents[enfant] = [parent, 0, 0]
                resultat = self._fantome(sid)
            elif oid in self.viewporters and op == 1:  # get_viewport(new_id, surface)
                surface = struct.unpack_from("<I", msg, 12)[0]
                journal("viewport pour la surface", surface)
                if surface in self.aplaties:
                    struct.pack_into("<I", msg, 12, self.aplaties[surface])
            elif oid in self.popups:
                resultat = self._requete_popup(oid, op, msg, apres)
            elif oid in self.xdg_popups:
                resultat = self._requete_xdg_popup(oid, op, msg, apres)
            elif oid in self.xdg_surfaces and op == 2:  # get_popup
                resultat = self._creer_popup(oid, msg, apres)
            elif oid in self.xdg_bases and op == 1:  # create_positioner
                self.positionneurs[struct.unpack_from("<I", msg, 8)[0]] = {}
            elif oid in self.positionneurs:
                pos = self.positionneurs[oid]
                if op == 0:
                    del self.positionneurs[oid]
                elif op == 1:
                    pos["taille"] = struct.unpack_from("<ii", msg, 8)
                elif op == 2:
                    pos["rect"] = struct.unpack_from("<iiii", msg, 8)
                elif op == 3:
                    pos["ancre"] = struct.unpack_from("<I", msg, 8)[0]
                elif op == 4:
                    pos["gravite"] = struct.unpack_from("<I", msg, 8)[0]
                elif op == 5:
                    pos["ajustement"] = struct.unpack_from("<I", msg, 8)[0]
                elif op == 6:
                    pos["decalage"] = struct.unpack_from("<ii", msg, 8)
            elif oid in self.saisies:
                resultat = self.saisies[oid].requete(op, msg, apres)
            elif oid in self.gestionnaires_saisie:
                if op == 0:  # destroy
                    self.gestionnaires_saisie.discard(oid)
                    apres.append(lambda: self.vers_client(message(1, 1, struct.pack("<I", oid))))
                    resultat = b""
                else:  # get_text_input(new_id, seat)
                    nid = struct.unpack_from("<I", msg, 8)[0]
                    saisie = self.saisies[nid] = SaisieTexte(self, nid)
                    journal("objet de saisie créé", nid, "focus", self.focus_clavier)
                    if self.focus_clavier:
                        focus = self.focus_clavier
                        apres.append(lambda: self.vers_client(message(nid, 0, struct.pack("<I", focus))))
                    resultat = self._fantome(nid)
            elif oid in self.registres and op == 0 and struct.unpack_from("<I", msg, 8)[0] == FAUX_NOM:
                nid = struct.unpack_from("<I", msg, taille - 4)[0]
                journal("bind zwp_text_input_manager_v3 (simulé)")
                self.gestionnaires_saisie.add(nid)
                resultat = self._fantome(nid)
            elif oid in self.xdg_surfaces and op == 1:  # get_toplevel
                self.xdg_de_fenetre[struct.unpack_from("<I", msg, 8)[0]] = oid
            elif oid in self.sieges and op == 1:  # get_keyboard
                kid = struct.unpack_from("<I", msg, 8)[0]
                self.claviers.add(kid)
                if self.focus_clavier and not self.claviers_reels:
                    self.derniere_serie += 1
                    entree = message(kid, 1, struct.pack("<III", self.derniere_serie, self.focus_clavier, 0))
                    apres.append(lambda: self.vers_client(entree))
        for f in apres:
            f()
        if resultat is not None:
            return resultat
        return self._requete_base(msg)

    def evenement(self, msg):
        oid, op, taille = struct.unpack_from("<IHH", msg, 0)
        self.derniers.append((time.monotonic() - DEBUT, "<", oid, op, taille))
        if oid in self.xdg_bases and op == 0 and self.ping is None:  # ping
            self.ping = (struct.unpack_from("<I", msg, 8)[0], time.monotonic())
        apres = []
        resultat = None
        with self.verrou:
            if oid in self.fantomes and oid != 1:
                resultat = b""  # wl_callback.done of the dummy callback
            elif oid == 1 and op == 1:  # wl_display.delete_id
                i = struct.unpack_from("<I", msg, 8)[0]
                if i in self.fantomes:
                    self.fantomes.discard(i)
                    resultat = b""
                elif i in self.xs_detruits:
                    self.xs_detruits.discard(i)
                    resultat = b""
                else:
                    self.claviers.discard(i)
                    self.claviers_reels.discard(i)
            elif oid in self.claviers:
                if op == 0:
                    journal("clavier : table de touches reçue, objet", oid)
                if op in (1, 2):  # enter / leave (serial, surface, ...)
                    serie, surface = struct.unpack_from("<II", msg, 8)
                    self.derniere_serie = serie
                    journal("clavier", "entre dans" if op == 1 else "quitte", "la surface", surface, "objet", oid)
                if 1 <= op <= 4:
                    # same flaw as for touch: only one wl_keyboard is served
                    self.claviers_reels.add(oid)
                    if len(self.claviers_reels) == 1:
                        base = bytes(msg)
                        for autre in self.claviers:
                            if autre != oid:
                                copie = bytearray(base)
                                struct.pack_into("<I", copie, 0, autre)
                                msg = msg + copie
                if op == 1:
                    self.focus_clavier = surface
                    for s in self.saisies.values():
                        msg = msg + message(s.oid, 0, struct.pack("<I", surface))
                elif op == 2:
                    self.focus_clavier = None
                    for s in self.saisies.values():
                        msg = msg + message(s.oid, 1, struct.pack("<I", surface))
                    if PONT:
                        apres.append(lambda: PONT.cacher())
                resultat = msg
        for f in apres:
            f()
        if resultat is not None:
            return resultat
        msg = self._evenement_base(msg)
        if oid in self.xdg_fenetres and op == 0:
            l, h, n = struct.unpack_from("<iiI", msg, 8)
            with self.verrou:
                self.conf_reelle[oid] = (l, h, bytes(msg[20 : 20 + n]))
            if 4 not in struct.unpack_from("<%dI" % (n // 4), msg, 20) and time.monotonic() - self.dernier_toucher < 7:
                self.dernier_toucher = 0
                threading.Thread(target=self.vider_anneau, args=("fenêtre désactivée juste après un appui",), daemon=True).start()
        if oid in self.xdg_fenetres and op == 0 and not self.claviers_reels:
            # Lipstick does not send wl_keyboard.enter: keyboard focus is
            # inferred from the window's "activated" state.
            n = struct.unpack_from("<I", msg, 16)[0]
            active = 4 in struct.unpack_from("<%dI" % (n // 4), msg, 20)
            if os.environ.get("WL_RELAIS_TOUJOURS_ACTIF"):  # diagnostics with the window in the background
                active = True
            surface = self.surface_de_fenetre.get(oid)
            with self.verrou:
                if surface and active != (self.focus_clavier == surface):
                    self.derniere_serie += 1
                    serie = self.derniere_serie
                    journal("focus clavier simulé :", "entre" if active else "quitte", surface)
                    if active:
                        self.focus_clavier = surface
                        for c in self.claviers:
                            msg = msg + message(c, 1, struct.pack("<III", serie, surface, 0))
                        for t in self.saisies.values():
                            msg = msg + message(t.oid, 0, struct.pack("<I", surface))
                    else:
                        self.focus_clavier = None
                        for t in self.saisies.values():
                            msg = msg + message(t.oid, 1, struct.pack("<I", surface))
                        for c in self.claviers:
                            msg = msg + message(c, 2, struct.pack("<II", serie, surface))
                        if PONT:
                            PONT.cacher()
        if PONT and oid in self.registres and op == 0:
            lg = struct.unpack_from("<I", msg, 12)[0]
            if bytes(msg[16 : 16 + lg - 1]) == b"wl_seat":
                msg = msg + message(
                    oid, 0, struct.pack("<I", FAUX_NOM) + chaine("zwp_text_input_manager_v3") + struct.pack("<I", 1)
                )
        return msg

    def racine(self, surface):
        """Surface that must receive input: Lipstick ignores the empty input
        regions of subsurfaces, so we walk up to the parent."""
        dx = dy = 0
        vu = 0
        while surface in self.entree_vide and surface in self.parents and vu < 16:
            parent, x, y = self.parents[surface]
            dx += x
            dy += y
            surface = parent
            vu += 1
        return surface, dx, dy

    # --- client -> Lipstick -------------------------------------------
    def _requete_base(self, msg):
        oid, op, taille = struct.unpack_from("<IHH", msg, 0)
        with self.verrou:
            if oid == 1 and op == 1:  # wl_display.get_registry
                self.registres.add(struct.unpack_from("<I", msg, 8)[0])
            elif oid in self.registres and op == 0:  # wl_registry.bind
                lg = struct.unpack_from("<I", msg, 12)[0]
                iface = bytes(msg[16 : 16 + lg - 1]).decode()
                pos = 16 + ((lg + 3) & ~3)
                version, nouvel_id = struct.unpack_from("<II", msg, pos)
                journal("bind", iface, "v%d" % version)
                if iface == "wl_compositor":
                    if version > VERSION_REELLE:
                        struct.pack_into("<I", msg, pos, VERSION_REELLE)
                    self.compositeurs.add(nouvel_id)
                elif iface == "wl_subcompositor":
                    self.sous_compositeurs.add(nouvel_id)
                elif iface == "wl_seat":
                    self.sieges.add(nouvel_id)
                elif iface == "xdg_wm_base":
                    self.xdg_bases.add(nouvel_id)
                elif iface == "wp_viewporter":
                    self.viewporters.add(nouvel_id)
            elif oid in self.xdg_bases and op == 2:  # get_xdg_surface
                xs, surf = struct.unpack_from("<II", msg, 8)
                self.xdg_surfaces.add(xs)
                self.surface_de_xdg[xs] = surf
            elif oid in self.xdg_surfaces and op == 1:  # get_toplevel
                self.xdg_fenetres.add(struct.unpack_from("<I", msg, 8)[0])
                self.surfaces_fenetres.append(self.surface_de_xdg.get(oid))
                self.surface_de_fenetre[struct.unpack_from("<I", msg, 8)[0]] = self.surface_de_xdg.get(oid)
            elif oid in self.xdg_fenetres and VERBEUX:
                noms = {2: "set_title", 7: "set_max_size", 8: "set_min_size", 9: "set_maximized", 11: "set_fullscreen"}
                if op in (7, 8):
                    journal("fenêtre", noms[op], struct.unpack_from("<ii", msg, 8))
                elif op in noms and op != 2:
                    journal("fenêtre", noms[op])
                elif op == 2:
                    n = struct.unpack_from("<I", msg, 8)[0]
                    journal("titre de la fenêtre :", bytes(msg[12 : 12 + n - 1]).decode(errors="replace"))
            elif oid in self.xdg_surfaces and op == 3 and VERBEUX:  # set_window_geometry
                journal("géométrie de fenêtre", struct.unpack_from("<iiii", msg, 8))
            elif oid in self.compositeurs and op == 0:  # create_surface
                self.surfaces.add(struct.unpack_from("<I", msg, 8)[0])
            elif oid in self.compositeurs and op == 1:  # create_region
                self.regions[struct.unpack_from("<I", msg, 8)[0]] = False
            elif oid in self.regions and op == 1:  # wl_region.add
                x, y, l, h = struct.unpack_from("<iiii", msg, 8)
                journal("région", oid, "add", x, y, l, h)
                if l > 0 and h > 0:
                    self.regions[oid] = True
            elif oid in self.sous_compositeurs and op == 1:  # get_subsurface
                sid, enfant, parent = struct.unpack_from("<III", msg, 8)
                self.sous_surfaces[sid] = enfant
                self.parents[enfant] = [parent, 0, 0]
                journal("sous-surface", enfant, "de", parent)
            elif oid in self.sous_surfaces:
                enfant = self.sous_surfaces[oid]
                if op == 0:  # destroy
                    self.parents.pop(enfant, None)
                    del self.sous_surfaces[oid]
                if VERBEUX:
                    journal("sous-surface de", enfant, "requête", op, list(struct.unpack_from("<%dI" % ((taille - 8) // 4), msg, 8)))
                elif op == 1 and enfant in self.parents:  # set_position
                    x, y = struct.unpack_from("<ii", msg, 8)
                    self.parents[enfant][1:] = [x, y]
            elif oid in self.sieges and op == 0:  # get_pointer
                self.pointeurs[struct.unpack_from("<I", msg, 8)[0]] = (0, 0)
            elif oid in self.sieges and op == 2:  # get_touch
                self.tactiles.add(struct.unpack_from("<I", msg, 8)[0])
            elif oid in self.surfaces:
                if VERBEUX and op in (1, 6):
                    c = self.compte.setdefault((oid, op), [0, 0.0])
                    c[0] += 1
                    # at most two lines a second for each surface
                    if c[0] <= 3 or time.monotonic() - c[1] > 0.5:
                        c[1] = time.monotonic()
                        journal("surface", oid, "attach" if op == 1 else "commit", "n°", c[0], list(struct.unpack_from("<Iii", msg, 8)) if op == 1 else "")
                if op == 0:  # destroy
                    self.surfaces.discard(oid)
                    self.entree_vide.discard(oid)
                    self.parents.pop(oid, None)
                elif op == 5:  # set_input_region
                    region = struct.unpack_from("<I", msg, 8)[0]
                    journal("surface", oid, "set_input_region", region)
                    if region and oid in self.surfaces_fenetres and self.regions.get(region, True):
                        # With a forced scale factor, Chromium gives the window's
                        # input region in its own units (375 wide), not in pixels:
                        # Lipstick then drops every touch outside the top-left
                        # third of the screen. A window takes input everywhere.
                        struct.pack_into("<I", msg, 8, 0)
                        region = 0
                    if region and not self.regions.get(region, True):
                        self.entree_vide.add(oid)
                    else:
                        self.entree_vide.discard(oid)
                elif op == 8:  # set_buffer_scale
                    # Chromium, when it draws through EGL, announces a buffer
                    # scale of 3 (its 2.75 rounded up). Lipstick then takes the
                    # surface to be a third of the screen for input and drops
                    # every touch outside that top-left area, while Chromium
                    # expects touch positions in pixels anyway: always 1.
                    journal("surface", oid, "set_buffer_scale", struct.unpack_from("<i", msg, 8)[0], "-> 1")
                    struct.pack_into("<i", msg, 8, 1)
                elif op == 9:  # damage_buffer -> damage (whole surface)
                    struct.pack_into("<IHH", msg, 0, oid, 2, taille)
                    struct.pack_into("<iiii", msg, 8, 0, 0, TOUT, TOUT)
        return msg

    # --- Lipstick -> client -------------------------------------------
    def _evenement_base(self, msg):
        oid, op, taille = struct.unpack_from("<IHH", msg, 0)
        with self.verrou:
            if oid in self.registres and op == 0:  # wl_registry.global
                lg = struct.unpack_from("<I", msg, 12)[0]
                iface = bytes(msg[16 : 16 + lg - 1]).decode()
                if iface == "wl_compositor":
                    pos = 16 + ((lg + 3) & ~3)
                    struct.pack_into("<I", msg, pos, VERSION_ANNONCEE)
            elif oid == 1 and op == 1:  # wl_display.delete_id
                i = struct.unpack_from("<I", msg, 8)[0]
                self.registres.discard(i)
                self.compositeurs.discard(i)
                self.surfaces.discard(i)
                self.sous_compositeurs.discard(i)
                self.xdg_bases.discard(i)
                self.xdg_surfaces.discard(i)
                self.xdg_fenetres.discard(i)
                self.sieges.discard(i)
                self.tactiles.discard(i)
                self.tactiles_reels.discard(i)
                self.regions.pop(i, None)
                self.pointeurs.pop(i, None)
                self.sous_surfaces.pop(i, None)
            elif oid in self.xdg_fenetres and op == 0:  # configure
                l, h, n = struct.unpack_from("<iiI", msg, 8)
                journal("Lipstick configure la fenêtre", l, h, "états", list(struct.unpack_from("<%dI" % (n // 4), msg, 20)))
            elif oid in self.tactiles:
                if op == 0:  # down(serial, time, surface, id, x, y)
                    serie, t, surface, doigt, x, y = struct.unpack_from("<IIIiii", msg, 8)
                    self.derniere_serie, self.dernier_temps = serie, t
                    self.dernier_toucher = time.monotonic()
                    cible, dx, dy = self.racine(surface)
                    # If Lipstick already targeted a client surface other than the
                    # window (a panel in a subsurface), we trust it.
                    if self.popups and cible in self.surfaces_fenetres:
                        # A touch outside the menus goes to the window: Firefox then
                        # closes its menus itself.
                        ox, oy = self.origine(surface)
                        ax, ay = x / 256 + ox, y / 256 + oy
                        for pid in reversed(list(self.popups)):
                            p = self.popups[pid]
                            px, py = self.origine(p["surface"])
                            gx, gy = self.geometries.get(p["xs"], (0, 0))
                            if px + gx <= ax < px + gx + p["l"] and py + gy <= ay < py + gy + p["h"]:
                                cible, dx, dy = p["surface"], ox - px, oy - py
                                break
                    journal("toucher objet", oid, "surface", surface, "->", cible, "à", x / 256, y / 256, "décalage", dx, dy)
                    self.decalages[(oid, doigt)] = (dx, dy)
                    struct.pack_into("<IIIiii", msg, 8, serie, t, cible, doigt, x + dx * 256, y + dy * 256)
                elif VERBEUX and op != 2:
                    journal("tactile", {1: "up", 3: "frame", 4: "cancel"}.get(op, op), list(struct.unpack_from("<%dI" % ((taille - 8) // 4), msg, 8)))
                if op == 2:  # motion(time, id, x, y)
                    t, doigt, x, y = struct.unpack_from("<Iiii", msg, 8)
                    dx, dy = self.decalages.get((oid, doigt), (0, 0))
                    if dx or dy:
                        struct.pack_into("<Iiii", msg, 8, t, doigt, x + dx * 256, y + dy * 256)
                # Lipstick (QtWayland 5.6) only sends on one wl_touch per client;
                # GTK and Firefox each have their own: we broadcast.
                self.tactiles_reels.add(oid)
                if len(self.tactiles_reels) == 1:
                    for autre in self.tactiles:
                        if autre != oid:
                            copie = bytearray(msg[: struct.unpack_from("<H", msg, 6)[0]])
                            struct.pack_into("<I", copie, 0, autre)
                            msg = msg + copie
            elif oid in self.pointeurs:
                if op == 0:  # enter(serial, surface, x, y)
                    serie, surface, x, y = struct.unpack_from("<IIii", msg, 8)
                    cible, dx, dy = self.racine(surface)
                    journal("pointeur entre surface", surface, "->", cible)
                    self.pointeurs[oid] = (dx, dy)
                    struct.pack_into("<IIii", msg, 8, serie, cible, x + dx * 256, y + dy * 256)
                elif VERBEUX and op not in (1, 2):
                    journal("pointeur", {3: "button", 4: "axis"}.get(op, op), list(struct.unpack_from("<%dI" % ((taille - 8) // 4), msg, 8)))
                if op == 1:  # leave(serial, surface)
                    serie, surface = struct.unpack_from("<II", msg, 8)
                    struct.pack_into("<II", msg, 8, serie, self.racine(surface)[0])
                elif op == 2:  # motion(time, x, y)
                    t, x, y = struct.unpack_from("<Iii", msg, 8)
                    dx, dy = self.pointeurs[oid]
                    if dx or dy:
                        struct.pack_into("<Iii", msg, 8, t, x + dx * 256, y + dy * 256)
            elif oid == 1 and op == 0:  # wl_display.error
                lg = struct.unpack_from("<I", msg, 16)[0]
                print(
                    "[wl-relais] erreur de protocole : objet %d code %d : %s"
                    % (
                        struct.unpack_from("<I", msg, 8)[0],
                        struct.unpack_from("<I", msg, 12)[0],
                        bytes(msg[20 : 20 + lg - 1]).decode(errors="replace"),
                    ),
                    file=sys.stderr,
                    flush=True,
                )
        return msg

    def injecter_appui(self, x, y, seul=None, vers=None):
        """Diagnostics: simulates a short tap at (x, y) on the last window."""
        import time

        with self.verrou:
            tactiles = [t for t in self.tactiles if seul in (None, t)]
            fenetres = [f for f in self.surfaces_fenetres if f in self.surfaces]
            if not tactiles or not fenetres:
                return False
            surface = fenetres[-1]
            self.derniere_serie += 2
            serie = self.derniere_serie
            self.dernier_temps += 500
            t = self.dernier_temps
        reel = next(iter(self.tactiles_reels), None)
        tactile = seul or reel or tactiles[0]
        bas = struct.pack("<IHHIIIiii", tactile, 0, 32, serie, t, surface, 0, int(x * 256), int(y * 256))
        trame = struct.pack("<IHH", tactile, 3, 8)
        haut = struct.pack("<IHHIIi", tactile, 1, 20, serie + 1, t + 80, 0)
        suite = [bas, trame, None]
        if vers:  # swipe up to "vers" in about ten steps
            for i in range(1, 11):
                gx, gy = x + (vers[0] - x) * i / 10, y + (vers[1] - y) * i / 10
                suite += [struct.pack("<IHHIiii", tactile, 2, 24, t + 20 * i, 0, int(gx * 256), int(gy * 256)), trame, None]
        suite += [haut, trame]
        for m in suite:
            if m is None:
                time.sleep(0.03 if vers else 0.08)
            else:
                self.vers_client(bytes(self._evenement_base(bytearray(m))))
        if reel is None:
            with self.verrou:
                self.tactiles_reels.discard(tactile)
        journal("appui injecté", x, y, "surface", surface, "tactiles", tactiles)
        return True

    def injecter_activation(self, x, y, taille=None):
        """Diagnostics: plays what Lipstick sends when the window comes back to
        the foreground: activated configure, keyboard focus, pointer entering."""
        with self.verrou:
            fenetres = dict(self.conf_reelle)
            xdg = dict(self.xdg_de_fenetre)
            pointeurs = list(self.pointeurs)
            surfaces = dict(self.surface_de_fenetre)
            self.derniere_serie += 3
            serie = self.derniere_serie
        for f, (l, h, _) in fenetres.items():
            if taille:
                l, h = taille
            m = message(f, 0, struct.pack("<iiI", l, h, 8) + struct.pack("<II", 1, 4))
            m = bytes(self.evenement(bytearray(m)))
            if f in xdg:
                m += message(xdg[f], 0, struct.pack("<I", serie))
            self.vers_client(m)
            for p in pointeurs:
                self.vers_client(message(p, 0, struct.pack("<IIii", serie + 1, surfaces[f], int(x * 256), int(y * 256))))
            for k in list(self.claviers):  # wl_keyboard.enter(serial, surface, no keys)
                self.vers_client(message(k, 1, struct.pack("<III", serie + 2, surfaces[f], 0)))
        journal("activation injectée", fenetres, pointeurs)

    def pompe(self, source, dest, traiter):
        tampon = bytearray()
        fds = []
        try:
            while True:
                donnees, nouveaux = recevoir(source)
                fds.extend(nouveaux)
                if not donnees:
                    break
                tampon += donnees
                sortie = bytearray()
                pos = 0
                while len(tampon) - pos >= 8:
                    taille = struct.unpack_from("<H", tampon, pos + 6)[0]
                    if taille < 8:
                        raise ValueError("message Wayland invalide")
                    if len(tampon) - pos < taille:
                        break
                    sortie += traiter(bytearray(tampon[pos : pos + taille]))
                    pos += taille
                del tampon[:pos]
                if sortie:
                    if dest is self.client:
                        with self.verrou_client:
                            envoyer(dest, sortie, fds)
                    else:
                        envoyer(dest, sortie, fds)
                    fds = []
        except (OSError, ValueError) as e:
            journal("fin de pompe :", e)
        finally:
            for s in (source, dest):
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def nature(self, oid):
        for nom, ens in (("wl_surface", self.surfaces), ("xdg_wm_base", self.xdg_bases), ("xdg_surface", self.xdg_surfaces),
                         ("xdg_toplevel", self.xdg_fenetres), ("wl_touch", self.tactiles), ("wl_pointer", self.pointeurs),
                         ("wl_keyboard", self.claviers), ("wl_seat", self.sieges), ("wl_registry", self.registres),
                         ("wl_compositor", self.compositeurs), ("text_input", self.saisies), ("fantome", self.fantomes)):
            if oid in ens:
                return nom
        return "wl_display" if oid == 1 else "?"

    def vider_anneau(self, raison):
        lignes = ["[wl-relais] %s ; derniers messages (> client, < Lipstick) :" % raison]
        for t, sens, oid, op, taille in list(self.derniers)[-400:]:
            lignes.append("[wl-relais]   %9.3f %s %s#%d op %d (%d)" % (t, sens, self.nature(oid), oid, op, taille))
        try:
            d = os.path.expanduser("~/obsidian-sailfish-logs/gel")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, time.strftime("trafic-%Y%m%d-%H%M%S.log")), "w") as f:
                f.write("\n".join(lignes) + "\n")
        except OSError:
            pass

    def surveiller_ping(self):
        """Prints the recent traffic once when a ping stays unanswered."""
        while self.client.fileno() >= 0:
            time.sleep(1)
            p = self.ping
            if p and not self.ping_signale and time.monotonic() - p[1] > 3:
                self.ping_signale = True
                lignes = ["[wl-relais] ping %d sans réponse depuis 3 s ; derniers messages (> client, < Lipstick) :" % p[0]]
                for t, sens, oid, op, taille in list(self.derniers)[-250:]:
                    lignes.append("[wl-relais]   %8.2f %s %s#%d op %d (%d)" % (t, sens, self.nature(oid), oid, op, taille))
                print("\n".join(lignes), file=sys.stderr, flush=True)
                try:  # kept apart: the launcher's log is overwritten at the second next start
                    d = os.path.expanduser("~/obsidian-sailfish-logs/gel")
                    os.makedirs(d, exist_ok=True)
                    with open(os.path.join(d, time.strftime("ping-%Y%m%d-%H%M%S.log")), "w") as f:
                        f.write("\n".join(lignes) + "\n")
                except OSError:
                    pass

    def lancer(self):
        threading.Thread(target=self.surveiller_ping, daemon=True).start()
        a = threading.Thread(
            target=self.pompe, args=(self.client, self.serveur, self.requete), daemon=True
        )
        b = threading.Thread(
            target=self.pompe, args=(self.serveur, self.client, self.evenement), daemon=True
        )
        a.start()
        b.start()

        def fermer():
            a.join()
            b.join()
            self.client.close()
            self.serveur.close()

        threading.Thread(target=fermer, daemon=True).start()


SESSIONS = []


def commande_diagnostic(ecoute):
    """In debug mode: SIGUSR1 reads "x y" from <socket>.appui and injects it."""
    import signal

    def traiter(*_):
        try:
            v = open(ecoute + ".appui").read().split()
            if v[0] == "trafic":  # write the recent traffic to gel/trafic-*.log
                # the busiest connection: the one that draws the window
                max(SESSIONS, key=lambda s: len(s.derniers)).vider_anneau("relevé demandé")
                return
            if v[0] == "saisie":  # plays keyboard calls: saisie [["p","word",-4,4],["c","text",0,0],["k",16777219]]
                import json
                etapes = json.loads(open(ecoute + ".appui").read().split(None, 1)[1])
                def jouer():
                    for e in etapes:
                        for s in list(SESSIONS):
                            for c in list(s.saisies.values()):
                                if c.actif:
                                    if e[0] == "p": c.preedition(e[1], e[2], e[3])
                                    elif e[0] == "c": c.texte_valide(e[1], e[2], e[3])
                                    elif e[0] == "k": c.touche(6, e[1], 0, ""); c.touche(7, e[1], 0, "")
                                    elif e[0] == "d": c.session.vers_client(c._fin())  # bare done
                        time.sleep(0.3)
                threading.Thread(target=jouer, daemon=True).start()
                return
            if v[0] == "activer":
                for s in list(SESSIONS):
                    s.injecter_activation(float(v[1]), float(v[2]), (int(v[3]), int(v[4])) if len(v) > 4 else None)
                return
            x, y = float(v[0]), float(v[1])
            seul = int(v[2]) if len(v) == 3 else None
            vers = (float(v[2]), float(v[3])) if len(v) == 4 else None
        except (OSError, ValueError) as e:
            journal("appui illisible :", e)
            return
        def faire():
            for s in list(SESSIONS):
                try:
                    s.injecter_appui(x, y, seul, vers)
                except OSError:
                    pass
        threading.Thread(target=faire, daemon=True).start()

    signal.signal(signal.SIGUSR1, traiter)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    ecoute = sys.argv[1]
    lipstick = sys.argv[2] if len(sys.argv) > 2 else "/run/display/wayland-0"
    try:
        os.unlink(ecoute)
    except FileNotFoundError:
        pass
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(ecoute)
    os.chmod(ecoute, 0o600)
    srv.listen(8)
    global PONT
    if not os.environ.get("WL_RELAIS_SANS_CLAVIER"):
        try:
            sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
            from maliit_pont import PontMaliit

            PONT = PontMaliit(journal)
            journal("clavier Maliit relié")
        except Exception as e:
            print("[wl-relais] clavier Sailfish indisponible :", repr(e), file=sys.stderr, flush=True)
    if VERBEUX:
        commande_diagnostic(ecoute)
    try:
        while True:
            client, _ = srv.accept()
            serveur = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                serveur.connect(lipstick)
            except OSError as e:
                print("[wl-relais] Lipstick injoignable :", e, file=sys.stderr)
                client.close()
                continue
            journal("nouveau client")
            session = Session(client, serveur)
            if VERBEUX:
                SESSIONS.append(session)
            session.lancer()
    except KeyboardInterrupt:
        pass
    finally:
        srv.close()
        try:
            os.unlink(ecoute)
        except OSError:
            pass


if __name__ == "__main__":
    main()
