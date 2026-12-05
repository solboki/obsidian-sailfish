// First start of the RPM package: Obsidian is fetched from Flathub for the
// user (several hundred megabytes), which takes a few minutes. This screen
// shows the progress, then closes and lets the launcher start Obsidian.
import QtQuick 2.0
import Sailfish.Silica 1.0
import io.thp.pyotherside 1.5

ApplicationWindow {
    id: fenetre
    property bool fr: Qt.locale().name.substring(0, 2) === "fr"
    property bool echec: false
    property string ligne: ""

    initialPage: Component {
        Page {
            SilicaFlickable {
                anchors.fill: parent
                contentHeight: colonne.height
                Column {
                    id: colonne
                    width: parent.width
                    spacing: Theme.paddingLarge
                    PageHeader { title: "Obsidian" }
                    Label {
                        x: Theme.horizontalPageMargin
                        width: parent.width - 2 * x
                        wrapMode: Text.Wrap
                        color: Theme.highlightColor
                        text: fenetre.echec
                            ? (fenetre.fr ? "L'installation a échoué. Vérifiez la connexion et l'espace libre, puis relancez Obsidian."
                                          : "The installation failed. Check the connection and the free space, then start Obsidian again.")
                            : (fenetre.fr ? "Premier lancement : installation d'Obsidian depuis Flathub. Cela prend quelques minutes, gardez cette fenêtre ouverte."
                                          : "First start: installing Obsidian from Flathub. This takes a few minutes, keep this window open.")
                    }
                    BusyIndicator {
                        anchors.horizontalCenter: parent.horizontalCenter
                        size: BusyIndicatorSize.Large
                        running: !fenetre.echec
                        visible: running
                    }
                    Label {
                        x: Theme.horizontalPageMargin
                        width: parent.width - 2 * x
                        wrapMode: Text.Wrap
                        font.pixelSize: Theme.fontSizeSmall
                        color: Theme.secondaryColor
                        text: fenetre.ligne
                    }
                    Button {
                        anchors.horizontalCenter: parent.horizontalCenter
                        visible: fenetre.echec
                        text: fenetre.fr ? "Fermer" : "Close"
                        onClicked: Qt.quit()
                    }
                }
            }
        }
    }

    Python {
        Component.onCompleted: {
            addImportPath(Qt.resolvedUrl("."))
            setHandler("ligne", function (l) { fenetre.ligne = l })
            setHandler("fin", function (code) { if (code === 0) Qt.quit(); else fenetre.echec = true })
            importModule("premier", function () { call("premier.lancer", []) })
        }
        onError: { fenetre.ligne = traceback; fenetre.echec = true }
    }
}
