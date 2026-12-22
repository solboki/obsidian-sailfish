"""Bridge to the Sailfish OS virtual keyboard (Maliit server, peer-to-peer D-Bus).

The Wayland relay uses it to show the keyboard and receive the typed text.
All the D-Bus traffic lives in a dedicated GLib thread.
"""
import sys
import threading
import time

SERVEUR = "/com/meego/inputmethod/uiserver1"
IFACE_SERVEUR = "com.meego.inputmethod.uiserver1"


class PontMaliit:
    def __init__(self, journal=lambda *a: None):
        import dbus
        import dbus.lowlevel
        import dbus.mainloop.glib
        from gi.repository import GLib

        self.dbus = dbus
        self.GLib = GLib
        self.journal = journal
        self.derniere = None
        self.cible = None  # object receiving the text (see SaisieTexte in the relay)
        self.visible = False
        dbus.mainloop.glib.threads_init()
        self.boucle_dbus = dbus.mainloop.glib.DBusGMainLoop()
        self.conn = None
        self.dernier_essai = 0
        self.boucle = GLib.MainLoop()
        # Connect BEFORE starting the loop: otherwise this thread and the
        # loop thread handle the same D-Bus connections at the same time,
        # which sometimes corrupts memory ("malloc_consolidate" crash at
        # startup). Afterwards only the loop thread touches D-Bus.
        self._connecter()
        threading.Thread(target=self.boucle.run, daemon=True).start()

    # ------------------------------------------------------------------
    def _connecter(self):
        dbus = self.dbus
        session = dbus.SessionBus(private=True)  # plain blocking call, no main loop
        session.set_exit_on_disconnect(False)
        adresse = session.get_object("org.maliit.server", "/org/maliit/server/address").Get(
            "org.maliit.Server.Address", "address", dbus_interface="org.freedesktop.DBus.Properties"
        )
        session.close()
        self.conn = dbus.connection.Connection(str(adresse), mainloop=self.boucle_dbus)
        self.conn.set_exit_on_disconnect(False)
        self.conn.add_message_filter(self._filtre)

    def _relie(self):
        """True when the keyboard server can be reached (loop thread only).

        The server restarts when a keyboard package is installed or updated,
        and after a crash: the connection we hold is then dead, and without a
        new one the keyboard would never open again until the application is
        restarted. At most one attempt per second: the new server takes a
        moment to come up."""
        if self.conn is not None and self.conn.get_is_connected():
            return True
        maintenant = time.monotonic()
        if maintenant - self.dernier_essai < 1:
            return False
        self.dernier_essai = maintenant
        ancienne, self.conn = self.conn, None
        try:
            if ancienne is not None:
                ancienne.close()
        except Exception:
            pass
        try:
            self._connecter()
        except Exception as e:
            print("[wl-relais] maliit: clavier injoignable :", repr(e), file=sys.stderr, flush=True)
            return False
        print("[wl-relais] maliit: clavier relié à nouveau", file=sys.stderr, flush=True)
        return True

    def _filtre(self, conn, msg):
        low = self.dbus.lowlevel
        if msg.get_type() != 1:  # not a method call
            return low.HANDLER_RESULT_NOT_YET_HANDLED
        nom = msg.get_member()
        args = msg.get_args_list()
        reponse = None
        try:
            reponse = self._appel_recu(nom, args)
        except Exception as e:  # never break the D-Bus loop
            print("[wl-relais] maliit:", nom, "a échoué :", repr(e), file=sys.stderr, flush=True)
        if not msg.get_no_reply():
            r = low.MethodReturnMessage(msg)
            if nom == "preeditRectangle":
                r.append(False, 0, 0, 0, 0, signature="biiii")
            elif nom == "selection":
                r.append(False, "", signature="bs")
            elif reponse is not None:
                r.append(*reponse)
            conn.send_message(r)
        return low.HANDLER_RESULT_HANDLED

    def _appel_recu(self, nom, args):
        c = self.cible or self.derniere
        if nom not in ("updateInputMethodArea",):
            self.journal("maliit ->", nom, [str(a)[:40] for a in args[:5]])
        if nom == "updateInputMethodArea":
            x, y, l, h = (int(v) for v in args[:4])
            self.journal("maliit -> zone du clavier", x, y, l, h)
            self.visible = l > 0 and h > 0
            if c:
                c.zone_clavier(x, y, l, h)
        elif self.cible is None:
            return None
        elif nom == "commitString":
            c.texte_valide(str(args[0]), int(args[1]), int(args[2]))
        elif nom == "updatePreedit":
            c.preedition(str(args[0]), int(args[2]), int(args[3]))
        elif nom == "keyEvent":
            c.touche(int(args[0]), int(args[1]), int(args[2]), str(args[3]))
        elif nom in ("imInitiatedHide", "activationLostEvent"):
            c.clavier_ferme()
        return None

    # ------------------------------------------------------------------
    def _envoyer(self, nom, signature=None, *args):
        def faire():
            try:
                if not self._relie():
                    return False
                m = self.dbus.lowlevel.MethodCallMessage(None, SERVEUR, IFACE_SERVEUR, nom)
                if signature:
                    m.append(*args, signature=signature)
                m.set_no_reply(True)
                self.conn.send_message(m)
            except Exception as e:
                print("[wl-relais] maliit: envoi de", nom, "échoué :", repr(e), file=sys.stderr, flush=True)
            return False

        self.GLib.idle_add(faire)

    def montrer(self, cible, infos):
        self.cible = self.derniere = cible
        self._envoyer("activateContext")
        self.informer(infos, True)
        self._envoyer("showInputMethod")

    def informer(self, infos, focus_change=False):
        d = self.dbus
        donnees = {
            "focusState": d.Boolean(infos.get("focus", True)),
            "contentType": d.Int32(infos.get("type", 0)),
            "surroundingText": d.String(infos.get("texte", "")),
            "cursorPosition": d.Int32(infos.get("curseur", 0)),
            "anchorPosition": d.Int32(infos.get("ancre", infos.get("curseur", 0))),
            "hasSelection": d.Boolean(infos.get("curseur", 0) != infos.get("ancre", infos.get("curseur", 0))),
            "hiddenText": d.Boolean(infos.get("cache", False)),
            "autocapitalizationEnabled": d.Boolean(infos.get("majuscules", True)),
            "predictionEnabled": d.Boolean(infos.get("prediction", False)),
            "correctionEnabled": d.Boolean(infos.get("prediction", False)),
        }
        self._envoyer("updateWidgetInformation", "a{sv}b", donnees, bool(focus_change))

    def cacher(self, cible=None):
        if cible is not None and self.cible is not cible:
            return
        self.informer({"focus": False}, True)
        self._envoyer("hideInputMethod")
        self.cible = None

    def reinitialiser(self):
        self._envoyer("reset")
