# btClone – Benutzerhandbuch

Mit btClone können Verbindungen zu Cloudspeichern, Servern und anderen
Speicherorten, welche rclone unterstützt, verwaltet werden. Sie können diese Speicherorte als Laufwerk
oder Ordner im Windows-Explorer einbinden, nachfolgend als **Einbindung** bezeichnet. Für Übertragungen können Sie lokale
Ordner und verbundene Speicherorte als Quelle und Ziel verwenden. Für
wiederkehrende Aufgaben speichern Sie die Ordner und Einstellungen in einem
Profil. Übertragungsprofile lassen sich nach einem Zeitplan ausführen.

## Inhalt

[TOC]

## Voraussetzungen

- Windows 11 (x64)
- Die btClone-Installationsdatei. Sie bringt die benötigte Python-Laufzeit mit.
- Eine kompatible Windows-x64-Version von rclone. rclone stellt die
  Verbindungen her und führt Einbindungen sowie Übertragungen aus.
- WinFsp für Einbindungen im Explorer. Für die Konfigurationsverwaltung und
  Übertragungen genügt rclone.

Richten Sie rclone und bei Bedarf WinFsp separat ein. Im Menü **Hilfe** finden
Sie die Befehle **Rclone-Anleitung** und **WinFsp-Anleitung**. Diese öffnen die
offiziellen Installationsanleitungen im Browser.

## Installation

1. Starten Sie `btClone-<Version>-setup-windows-x64.exe`.
2. Wählen Sie die Sprache des Installationsassistenten und bei Bedarf eine
   Desktopverknüpfung.
3. Falls btClone mit Windows starten soll, aktivieren Sie das entsprechende Kontrollfeld. Dies ermöglicht es, Verbindungen bei Bedarf  nach dem  Windows-Start automatisch als Laufwerk oder Ordner bereitzustellen.
4. Schließen Sie die Installation ab und starten Sie btClone über das Startmenü.

Die Installation gilt für den aktuellen Windows-Benutzer und benötigt keine
Administratorrechte. Der Standardordner ist
`%LOCALAPPDATA%\Programs\btClone`. Wählen Sie bei einer Neuinstallation einen
leeren Ordner. Für ein Update wählen Sie in btClone **Datei > Anwendung beenden**
und warten, bis die Anwendung geschlossen ist. Führen Sie dann die neue
Installationsdatei aus und verwenden Sie denselben Installationsordner.

## Erster Start

1. Wenn Sie rclone noch nicht ausgewählt haben oder die gespeicherte Auswahl
   nicht mehr verwendbar ist, öffnet btClone automatisch den Dialog
   **Installationen**. Markieren Sie die gewünschte Installation in der Liste
   und bestätigen Sie mit **Auswahl verwenden**. Ist Ihre Installation nicht
   in der Liste, wählen Sie die vorhandene Programmdatei über
   **rclone.exe auswählen**. Fehlt rclone noch, installieren Sie es separat und
   wählen Sie anschließend **Erneut suchen** oder geben Sie den Programmpfad
   direkt an.
2. Sobald rclone bereit ist und noch keine Konfigurationsdatei in btClone
   eingerichtet wurde, öffnet sich automatisch der Dialog **Konfiguration**.
   Wählen Sie **Konfiguration einrichten** und legen Sie fest, welche Datei
   btClone verwenden soll. Haben Sie den Dialog geschlossen, öffnen Sie ihn
   über **Extras > Konfiguration** erneut.
3. Sobald die Konfiguration bereit ist, werden in der Registerkarte **Verbindungen** eventuell bereits vorhandene Einträge angezeigt. Sie können dort einen Eintrag testen oder eine neue Verbindung hinzufügen.

### Konfiguration auswählen

| Auswahl | Verwendung |
| --- | --- |
| **rclone-Standarddatei verwenden** | rclone ermittelt den Speicherort seiner Standarddatei. Beim erstmaligen Einrichten können Sie eine neue Datei an diesem Ort anlegen, falls dort noch keine vorhanden ist. |
| **Vorhandene Datei auswählen** | Sie geben den Speicherort einer bestehenden Datei vor. |
| **Neue Datei erstellen** | Sie legen eine neue Konfiguration an und wählen deren Speicherort und Schutz. |
| **Datei als private Kopie importieren** | btClone übernimmt die vorhandenen Verbindungen in eine separate Datei und verwendet anschließend diese Kopie. |

Eine direkt geöffnete Datei bleibt an ihrem bisherigen Ort. Rclone speichert
Änderungen an Verbindungen und erneuerte Anmeldetokens in dieser Datei. Andere
Anwendungen, die dieselbe Datei verwenden, sehen die Änderungen beim nächsten
Einlesen. btClone liest die Datei beim Start ein und verwendet für neue
rclone-Vorgänge ihre aktuellen Inhalte. Wählen Sie **Verbindungen neu laden** im
Kontextmenü der Verbindungsliste oder drücken Sie **F5** oder **Strg+R**, um die
Anzeige nach externen Änderungen zu aktualisieren oder das Einlesen nach einem
Fehler erneut zu versuchen.

Wenn Sie die Konfigurationsverschlüsselung aktivieren oder entfernen, erstellt btClone eine Sicherung und rclone aktualisiert die
ausgewählte Datei. Dies gilt ebenfalls für eine Anpassung des optionalen Verschlüsselungspassworts.

Unter Windows kann rclone beim Speichern eine externe Konfigurationsdatei
durch eine neue Datei ersetzen. Die neue Datei kann vom Ordner weitergehende
Zugriffsrechte erben, als die ursprüngliche Datei hatte. Prüfen Sie daher die
Zugriffsrechte des Ordners, besonders bei einer unverschlüsselten Konfiguration.

Um zu einer anderen Konfiguration zu wechseln, stoppen Sie laufende
Einbindungen und Übertragungen. Wählen Sie dann
**Extras > Konfiguration > Datei wechseln**. Gespeicherte Einbindungs- und
Übertragungsprofile bleiben ihrer ursprünglichen Konfiguration zugeordnet.
Wenn nach einem Wechsel ein Profil nicht verfügbar ist, wechseln Sie zurück
oder bearbeiten Sie das Profil und wählen Sie die Verbindungen neu.

Bei der ersten Übernahme einer verschlüsselten Datei bestätigen Sie die
Verwendung und geben das **vorhandene Konfigurationspasswort** ein. btClone
hinterlegt es in der Windows-Anmeldeinformationsverwaltung für Ihr Konto auf
diesem Computer. Bewahren Sie das Passwort separat auf. Sie brauchen es etwa,
wenn Sie die Datei auf einem anderen Computer oder unter einem anderen
Windows-Konto verwenden möchten. Bei einer unverschlüsselten Datei bestätigen Sie die
Verwendung ohne Passwort. Behandeln Sie die Datei als vertraulich, da sie
Zugangsdaten und Schlüssel enthalten kann.

## Hauptfenster

| Bereich | Aufgaben |
| --- | --- |
| **Verbindungen** | Verbindungen der aktiven Konfiguration anlegen, bearbeiten, testen und prüfen. |
| **Einbindungen** | Profile verwalten, Speicherorte ein- und aushängen sowie Uploads prüfen. |
| **Übertragungsprofile** | Profile bearbeiten, Vorschauen erstellen und Übertragungen starten. |
| **Übertragungsverlauf** | Vorschauen und abgeschlossene Läufe prüfen. |
| **Übersicht** | Ausgewählte rclone-Installation, WinFsp und Zustand der Konfiguration prüfen. |
| **Aktivitäten** | Letzte Meldungen und Fehler nachlesen und bei Bedarf kopieren. |

Das Kontextmenü einer Liste öffnen Sie per Rechtsklick, `Umschalt+F10` oder
der Taste "Anwendungen". Die verfügbaren Befehle sind Kontextabhängig, hängen also vom ausgewählten Eintrag und vom
aktuellen Zustand ab. Die Menüleiste enthält **Datei**, **Extras** und
**Hilfe**. Unter **Extras** finden Sie Installationen, Konfiguration und
Einstellungen. **Hilfe > Benutzerhandbuch anzeigen** öffnet dieses
Handbuch im Standardbrowser, auch ohne Internetverbindung.
**Hilfe > Änderungsprotokoll anzeigen** öffnet die Versionshinweise.
Mit `F1` öffnen Sie das Benutzerhandbuch im Hauptfenster oder im Fenster
**Installationen**.

Unter **Datei > Neu** legen Sie eine Verbindung, eine Einbindung oder ein
Übertragungsprofil an.

## Verbindungen verwalten

Eine **Verbindung** ist ein benannter Zugang zu einem Speicherort. rclone nennt
ihn *Remote*. Eine Verbindung kann beispielsweise zu einem Cloudspeicher, einem
SFTP-Server oder einem verschlüsselten Ordner führen.

1. Wählen Sie **Datei > Neu > Verbindung** (`Strg+N`).
2. Geben Sie einen Namen ein und wählen Sie **Weiter**. Ein bereits
   vergebener Name wird vom Programm abgewiesen und kann im Anschluss korrigiert werden.
3. Suchen Sie anschließend nach dem Namen oder Kürzel des Anbieters, zu welchem Sie eine Verbindung herstellen möchten.
4. Füllen Sie die Felder im Einstellungsdialog aus. Mit **Typ ändern** wählen
   Sie bei Bedarf einen anderen Anbieter und behalten den Namen bei. Weitere
   Optionen finden Sie unter **Erweiterte Einstellungen anzeigen**.
5. Wählen Sie **Weiter**, um die Einrichtung zu starten. Beantworten Sie etwaige Fragen des Anbieters und prüfen Sie bei
   einer Browseranmeldung, welches Konto Sie verwenden. Bei Erfolg erscheint
   **Verbindung hinzugefügt**. Der Dialog **Verbindungseinrichtung fehlgeschlagen**
   zeigt den fehlgeschlagenen Schritt und die erkennbare Ursache. Mit
   **Details kopieren** übernehmen Sie die Diagnose für eine Fehlermeldung.
   Rclone kann Einstellungen bereits
   während der Einrichtung speichern. Prüfen Sie nach einem Fehler oder Abbruch
   unter **Verbindungen**, ob ein unvollständiger Eintrag vorhanden ist. Dort
   können Sie ihn bearbeiten oder entfernen.
6. Wählen Sie im Kontextmenü der Verbindung **Testen**, um ein Verzeichnis
   aufzulisten. Ein leeres Verzeichnis kann den Test bestehen. Schlägt der Test
   fehl, sehen Sie die rclone-Fehlermeldung im Original und, soweit verfügbar,
   einen Hinweis auf Deutsch. Das letzte Ergebnis finden Sie unter **Details**
   der Verbindung. **Details kopieren** übernimmt den Prüfschritt, den
   Verbindungstyp, die rclone-Version und gegebenenfalls einen aussagekräftigen
   Statuscode.

Die Originalmeldung können Sie im Dialog markieren und gezielt kopieren.
btClone hält sie für die laufende Sitzung im Arbeitsspeicher. Im Protokoll
und im Übertragungsverlauf bleiben die bisherigen technischen Angaben
gespeichert.

Sie können Verbindungen bearbeiten, umbenennen, duplizieren oder bei Bedarf
**Erneut autorisieren**. Wenn eine SFTP-Verbindung wegen eines unbekannten oder
geänderten Hostschlüssels scheitert, kann btClone den Schlüssel zur Prüfung
anzeigen. Wählen Sie dazu im Kontextmenü der Verbindung **SSH-Hostschlüssel
vertrauen**. Prüfen Sie Server und Port
und gleichen Sie den angezeigten Fingerabdruck über einen unabhängigen,
vertrauenswürdigen Weg mit Ihrem Serverbetreiber ab. Speichern Sie den Schlüssel erst nach dieser Prüfung.
Dabei ersetzt btClone die bisherige Einstellung für Hostschlüssel dieser
Verbindung. Testen Sie die Verbindung anschließend erneut. Bei SFTP gelten
die Hostschlüssel-Einstellungen von rclone. Sie können eine Datei mit
bekannten Hostschlüsseln angeben oder einen Hostschlüssel für die Verbindung
hinterlegen.

WebDAV erfordert HTTPS für Server außerhalb des eigenen Rechners. FTP
überträgt Zugangsdaten ohne Transportverschlüsselung, sofern Sie kein TLS
wählen.

Wählen Sie vor dem Umbenennen oder Entfernen im Kontextmenü **Abhängige
Verbindungen**, um Verweise auf den Namen zu prüfen, etwa aus einer
Crypt-Verbindung. Deren Verweise bleiben beim Umbenennen oder
Entfernen unverändert und können danach ins Leere zeigen. Gespeicherte Profile
folgen einer Umbenennung in btClone. Nach dem Entfernen müssen Sie die betroffene
Verbindung im Profil neu wählen. **Entfernen** im Kontextmenü löscht nur die
Definition aus der Konfigurationsdatei. Die Dateien am Speicherort bleiben
erhalten.

Eine laufende Einbindung verwendet weiterhin die beim Einhängen geladene
Konfiguration. Wählen Sie **Erneut einhängen**, um sie mit den aktuellen
Einstellungen zu starten.

Beim Bearbeiten einer WebDAV-Verbindung erscheint das geschützte Feld
für `headers` leer. Lassen Sie es leer, um gespeicherte HTTP-Header zu behalten.
Für einen Ersatz geben Sie Namen und Werte durch Kommas getrennt im
rclone-Format ein.

### Dateien mit Crypt verschlüsseln

Wählen Sie beim Hinzufügen den Typ **Crypt**, wenn rclone die über diese
Verbindung gespeicherten Dateien verschlüsseln soll. Wählen Sie eine vorhandene
Verbindung als Grundlage und verwenden Sie dafür möglichst einen eigenen leeren
Ordner. Bereits vorhandene Dateien werden durch das Einrichten der
Crypt-Verbindung nicht umgewandelt. Bewahren Sie die Crypt-Zugangsdaten sicher
auf, da Sie sie zum späteren Lesen der verschlüsselten Dateien benötigen.

Beachten Sie folgenden wichtigen Unterschied: Die Verschlüsselung der Konfigurationsdatei schützt die darin gespeicherten Verbindungsdaten, Passwörter und Tokens. Die Dateien auf den mit Rclone verwalteten Servern werden hiermit jedoch nicht verschlüsselt. Zur Dateiverschlüsselung dient ausschließlich eine Crypt-Verbindung.

## Speicherorte einbinden

1. Markieren Sie die gewünschte Verbindung und wählen Sie
   **Datei > Neu > Einbindung** (`Strg+M`). Sie können auch
   **Einbindung hinzufügen** im Kontextmenü der Einbindungsliste wählen und die
   Verbindung im Profil auswählen.
2. Geben Sie dem Profil einen Namen. Lassen Sie das Feld
   **Verbindungsverzeichnis (leer für Stammverzeichnis)** leer, um das
   Stammverzeichnis der Verbindung einzubinden.
3. Wählen Sie als **Zieltyp der Einbindung** einen automatischen oder einen
   bestimmten freien Laufwerksbuchstaben. Für eine Ordnereinbindung wählen
   Sie **Ordner (darf noch nicht vorhanden sein)**. Geben Sie unter
   **Übergeordneter Ordner** einen vorhandenen Ordner auf einem lokalen
   NTFS-Laufwerk an oder nutzen Sie **Übergeordneten Ordner wählen...**, um den Pfad nicht manuell eingeben zu müssen.
   Übernehmen Sie unter **Name des neuen Ordners** den Vorschlag aus dem
   Profilnamen oder geben Sie einen eigenen Namen ein. Der Zielordner darf noch
   nicht existieren. btClone verwendet für Ordnereinbindungen den Modus
   **Festplatte**. Beim Anlegen eines Profils zeigt **Status der Ordnereinbindung**
   an, wenn Windows das Ordnerziel blockiert oder ein sonstiger Fehler vorliegt. Wenn Ordner blockiert sind, wählen Sie einen automatischen oder
   einen freien Laufwerksbuchstaben.
4. Speichern Sie das Profil. Markieren Sie es auf der Registerkarte
   **Einbindungen** und wählen Sie im Kontextmenü **Einhängen**. Sobald der
   Status **Eingebunden** erscheint, können Sie **Im Explorer öffnen** wählen.

Beim nächsten Einhängen zeigt der Explorer den Profilnamen als
Laufwerksbezeichnung an. Zeichen wie Doppelpunkte und Schrägstriche werden
durch Leerzeichen ersetzt, lange Namen werden gekürzt. Bleibt kein nutzbarer
Name übrig, lautet die Bezeichnung **btClone**. Bei Netzlaufwerken zeigt der
Explorer zusätzlich den Servernamen an.

In den erweiterten Einstellungen können Sie eine VFS-Voreinstellung oder
einzelne Cache-Werte wählen.

- **Allgemeine Verwendung** ist die Vorgabe für neue Profile und puffert Lese- und Schreibzugriffe.
- **Konservativ** puffert Schreibzugriffe.
- **Schreibgeschützt** verhindert Schreibzugriffe.
- **Kein Cache (nicht empfohlen)** verwendet die rclone-Standardwerte, wenn der VFS-Cache dabei ausgeschaltet ist.

Des Weiteren verändern die Voreinstellungen auch Cachegrößen und andere Werte. Verändern Sie die erweiterten Einstellungen nur, wenn Sie sich der möglichen Probleme und Auswirkungen bewusst sind.

Damit btClone Einbindungen nach dem Windows-Start automatisch einhängt, aktivieren Sie das Kontrollfeld **Automatisch einhängen, wenn btClone mit Windows startet**. Beachten Sie, dass hierfür auch der automatische Start bei der Windows-Installation aktiviert sein muss. Wurde btClone ohne diese Einstellung installiert, können sie btClone beenden und die Installation mit der aktivierten Einstellung erneut durchführen. Eine vorherige Deinstallation ist nicht notwendig.

Aktivieren Sie das Kontrollfeld **Automatische Wiederherstellung**, falls btClone eine unterbrochene Einbindung automatisch fortsetzen soll.
Im Kontextmenü des Profils steht je nach Zustand **Automatische Wiederherstellung
aktivieren...** oder **Automatische Wiederherstellung deaktivieren**. Bei einem
ausgehängten Profil bestimmt die gespeicherte Einstellung den Eintrag.

### Aushängen und nach einer Unterbrechung fortsetzen

1. Speichern Sie Ihre Änderungen und schließen Sie Dateien und Programme, die
   auf die Einbindung zugreifen. Markieren Sie das Profil. Wählen Sie im
   Kontextmenü **Aushängen** und bestätigen Sie den Vorgang.
2. Während eines laufenden Uploads bleibt die Einbindung aktiv. Warten Sie auf
   das Ende des Uploads und versuchen Sie es erneut. Mit **Aushängen abbrechen**
   im Kontextmenü der Einbindungsliste können Sie den Vorgang abbrechen, bevor
   btClone die Stoppanforderung sendet.
3. Bei ausstehenden Schreibvorgängen oder unklarem Status kann btClone die
   Einbindung aushängen und den Cache samt Wiederherstellungseintrag behalten.
   Die **Einbindungsdetails** zeigen den zuletzt ermittelten Upload-Status.
   Frühere Fehler, etwa beim Löschen einer Datei während ihres Uploads, stehen
   unter **Fehlgeschlagen** und erfordern keine Benutzeraktion.

**Ausgehängt (Fortsetzen)** zeigt einen vorhandenen VFS-Cache an.
Wählen Sie **Einhängen**, um rclone mit der aktuellen Konfiguration und diesem
Cache zu starten. Das gilt auch beim erneuten Einhängen und beim aktivierten
Anmeldestart. Rclone kann ausstehende Uploads fortsetzen und neuere Dateien
überschreiben. Haben Sie den Speicherort der Verbindung geändert, können
ausstehende Uploads am neuen Speicherort landen.

**Stoppen erzwingen** ist eine separate Aktion. Bestätigen Sie nur, wenn Sie
den möglichen Verlust noch nicht hochgeladener Änderungen in Kauf nehmen.
btClone behält den Cache zur Wiederherstellung.

### Cache eines ausgehängten Profils löschen

Wenn Sie mit einem leeren Cache starten möchten, selektieren Sie das ausgehängte
Profil und wählen Sie im Kontextmenü **Cache löschen**. Mit Ihrer Bestätigung
werden die bekannten lokalen Cache-Dateien des Profils und alle darin enthaltenen, noch nicht hochgeladenen Änderungen
endgültig gelöscht. Nach erfolgreicher Bereinigung entfernt btClone den
Wiederherstellungseintrag. Über den Kontextmenüeintrag **Einhängen** starten Sie dasselbe Profil mit
seinen gespeicherten Einstellungen und einem leeren Cache.

Wenn Sie bei einem ausgehängten Profil mit Wiederherstellungseintrag auch das
Profil selbst entfernen möchten, wählen Sie im Kontextmenü **Problem beheben**
und im Dialog **Profil zwangsweise entfernen**. Bei beiden Befehlen bleiben
Cloud-Daten erhalten. Falls die Bereinigung unterbrochen wird oder eine Cache-Datei gesperrt
ist, schließen Sie Programme, die den Cache verwenden, und wiederholen Sie
denselben Befehl. Sobald die Bereinigung begonnen hat, ist die Wiederaufnahme
mit den ausstehenden Schreibvorgängen gesperrt.

### Eine laufende Einbindung prüfen

btClone prüft laufende Einbindungen im Hintergrund. Wählen Sie bei einer
Störung im Kontextmenü des Profils **Problem beheben** und im Dialog
den Schalter **Status prüfen**, um den Zustand zu aktualisieren. Kommt es hierbei zu Problemen oder einer Rclone spezifischen Sperre, wird der Vorgang automatisch mehrfach wiederholt. Schlägt dies mehrfach fehl, prüft
**Erneut prüfen und Versuche zurücksetzen** den laufenden Prozess sofort, auch wenn alle automatischen
Versuche aufgebraucht sind. Der Prozess läuft weiter. Die automatische
Wiederherstellung pausiert für diese Einbindung. Wählen Sie im Kontextmenü
des Profils **Automatische Wiederherstellung aktivieren**, um sie wieder einzuschalten.

Bei einer von rclone bestätigten Wiederholung zeigt die Spalte **Status**
**Wartet auf erneuten Upload** oder **Erneuter Upload läuft**. Die bisherigen
Fehler bleiben unter **Schreibvorgänge** sichtbar.

Bei deaktiviertem VFS-Cache zählt **wird hochgeladen** unter
**Schreibvorgänge** die direkten Uploads. **Ausstehend** bleibt bei null.

Die Spalte **Uploadfortschritt** zeigt an, wie weit laufende Uploads bereits abgeschlossen wurden. Der Prozentwert richtet sich nach der Gesamtgröße der wartenden, laufenden und
abgeschlossenen Uploads des aktuellen Durchlaufs. Er kann sinken, wenn neue Dateien
hinzukommen. Sobald alle Uploads vollständig abgeschlossen sind, steht dort **Keine**. Neben dem
Prozentwert steht die aktuelle Gesamtgeschwindigkeit der laufenden Uploads,
soweit sie messbar ist. Dieser Wert  kann auch erscheinen, wenn der Prozentwert
**Unbekannt** ist, etwa bei einem Streaming-Upload mit unbekannter Dateigröße.

**VFS-Warteschlange und Fähigkeiten** im Kontextmenü des Einbindungsprofils zeigt
die einzelnen Dateien in der Warteschlange an, sofern die Liste verfügbar ist.
Ansonsten finden Sie die Gesamtzahlen in den **Einbindungsdetails**. Mit
**Stammverzeichnis aktualisieren** lesen Sie den Inhalt des Stammverzeichnisses
erneut ein. Mit **Verzeichnis-Metadaten verwerfen** lassen Sie die gespeicherten
Verzeichnislisten neu einlesen. Schließen Sie vorher alle Programme, die die
Einbindung verwenden. btClone prüft, ob Schreibvorgänge abgeschlossen sind,
und behält zwischengespeicherte Dateiinhalte.

Öffnen Sie bei einem Problem die **Einbindungsdetails**. Dort sehen Sie den
betroffenen Schritt und eine eventuell von rclone gemeldete Ursache. Mit
**Details kopieren** übernehmen Sie die Diagnose ohne Einbindungspunkt oder
Cachepfad in die Zwischenablage.

## Dateien übertragen

Zum einmaligen Kopieren, Verschieben oder einseitigen Synchronisieren wählen
Sie **Datei > Neu > Temporäre Übertragung...** (`Strg+Umschalt+T`). Stellen Sie die
Übertragung ein und wählen Sie **OK**, um die Vorschau zu öffnen. Prüfen Sie die
Änderungen und wählen Sie **Diese Übertragung starten**. Unter den Tabs zeigt
der Bereich **Temporäre Übertragung** während des Laufs einen Fortschrittsbalken.
Die Messwertliste zeigt den aktuellen Fortschritt und das Ergebnis in den
Spalten **Angabe** und **Wert**.
Mit `Alt+M` springen Sie in die Liste der Messwerte. Lesen Sie die Zeilen mit
den Pfeiltasten. Auch die fokussierte Zeile wird live aktualisiert. Mit `Tab`
gelangen Sie zu den verfügbaren Aktionen.
Mit **Übertragung abbrechen** fordern Sie den Abbruch an. **Laufdetails** öffnet
die Details zu diesem Lauf. Sobald der Lauf beendet ist, können Sie den
**Bereich ausblenden**. Der Lauf bleibt im **Übertragungsverlauf**, ohne dass
ein Profil angelegt wird.
Verwenden Sie für Bisync ein Übertragungsprofil.

Wählen Sie **Datei > Neu > Übertragungsprofil** (`Strg+T`). Im Tab
**Übertragungsprofile** finden Sie **Übertragung hinzufügen** auch bei leerer
Liste im Kontextmenü. Es öffnet sich per Rechtsklick, `Umschalt+F10` oder
Menütaste. Legen Sie die Übertragungsart fest. Wählen Sie für Quelle und Ziel
jeweils einen lokalen Ordner oder eine Verbindung. Bei einer Verbindung geben Sie das
Verzeichnis relativ zu deren Stammverzeichnis an, beispielsweise `Rechnungen/2026`.
Lassen Sie das Verzeichnisfeld leer, um das Stammverzeichnis zu wählen.
rclone überträgt den Inhalt des Quellordners direkt in den Zielordner. Wenn in
`Rechnungen/2026` die Datei `Abrechnung.pdf` liegt und das Ziel `Archiv` ist, landet die
Datei unter `Archiv/Abrechnung.pdf`.

Unter der Profilliste stehen der Name und der Fortschrittsbalken des laufenden
Profils. Solange rclone keine verwertbare Gesamtgröße meldet, bewegen sich die
Balken ohne Prozentangabe.

| Typ | Wirkung |
| --- | --- |
| **Kopieren** | Überträgt fehlende und geänderte Dateien. Gleichnamige Dateien am Ziel können überschrieben werden. Zusätzliche Zieldateien bleiben erhalten. |
| **Verschieben (Quelldateien entfernen)** | Überträgt Dateien und entfernt sie nach erfolgreicher Übertragung aus der Quelle. Auch Quelldateien, die bereits identisch am Ziel liegen, werden entfernt. |
| **Einseitig synchronisieren (nur am Ziel vorhandene Dateien löschen)** | Gleicht das Ziel an die Quelle an. Dateien, die nur am Ziel vorhanden sind, können gelöscht werden. |
| **Bisync (bidirektionale Synchronisierung)** | Gleicht Änderungen in beide Richtungen ab. Änderungen und Löschungen können auf die jeweils andere Seite übertragen werden. |

Unter **Erweiterte Einstellungen anzeigen** können Sie Dateien über Filter
ein- oder ausschließen und einen Sicherungsordner für frühere Dateiversionen
angeben. Für Kopieren, Verschieben und einseitige Synchronisierung muss der
Sicherungsordner auf demselben Dateisystem wie das Ziel liegen, beispielsweise
auf derselben Verbindung. Er muss vom Quell- und Zielordner getrennt sein.
Bei Bisync können Sie je Seite einen separaten Sicherungsordner auf deren
Dateisystem angeben. Die Sicherungsordner müssen auch voneinander getrennt
sein. Lassen Sie das jeweilige Verzeichnisfeld leer, um die Versionssicherung
für diese Seite auszuschalten.

Bei **Einseitig synchronisieren** können Sie die Anzahl der erlaubten
Dateilöschungen am Ziel begrenzen. `0` blockiert Löschungen, `-1` erlaubt sie
ohne Mengenbegrenzung. Bisync hat eine eigene prozentuale Löschgrenze je Seite.
Ein leeres Feld übernimmt dort den Standard der ausgewählten rclone-Version.

### Übertragung ausführen oder anzeigen

Markieren Sie das gespeicherte Profil und wählen Sie im Kontextmenü
**Jetzt ausführen**. Der Lauf verwendet die aktuelle Konfiguration. Für eine
Vorschau verwenden Sie die folgenden Schritte.

1. Speichern und markieren Sie das Profil. Wählen Sie im Kontextmenü **Prüfen
   und starten**.
2. Prüfen Sie unter **Zusammenfassung** die Ordner und die Übertragungsart.
   Beim Kopieren, Verschieben und einseitigen Synchronisieren zeigt **Geplante
   Änderungen**, welche Dateien voraussichtlich angelegt, überschrieben oder
   entfernt werden. `Strg+F` öffnet dort die Suche nach Name oder Pfad. Bei
   Bisync finden Sie den **Testlaufbericht** in der **Zusammenfassung** und in
   einer eigenen Registerkarte. Prüfen Sie dabei beide Seiten.
3. Wählen Sie **Diese Übertragung starten**, wenn die Vorschau Ihren
   Erwartungen entspricht. Einbindungen und Übertragungen können gleichzeitig
   laufen. Geöffnete Dateien und ausstehende Uploads können die Übertragung
   beeinflussen.
4. Öffnen Sie im **Übertragungsverlauf** die **Laufdetails** des
   ausgewählten Übertragungslaufs, um Ergebnis und Meldungen zu prüfen.

btClone behält die neuesten 200 Einträge für Vorschauen und Übertragungen,
auch fehlgeschlagene. Mit **Ältere Läufe** und **Neuere Läufe** blättern Sie im
Verlauf. Ältere Einträge werden automatisch entfernt. Der jeweils letzte Eintrag
eines gespeicherten Profils bleibt erhalten.

Die Vorschau zeigt die erwarteten Änderungen vor der eigentlichen Übertragung.
Wenn Sie **Diese Übertragung starten** wählen und die Vorschau älter als fünf
Minuten ist, warnt btClone, dass die Vorschau möglicherweise nicht mehr stimmt.
Mit **Vorschau aktualisieren** starten Sie einen neuen Probelauf. Mit **Auftrag
trotzdem ausführen** fahren Sie fort. **Auftrag abbrechen** schließt die Vorschau.
Beim Start verwendet rclone die aktuelle Konfiguration und vergleicht beide
Seiten erneut. Wenn Sie nach
der Vorschau eine beteiligte Verbindung ändern, aktualisieren Sie die Vorschau.
Vermeiden Sie andere Änderungen an den beteiligten Ordnern während der Vorschau
und Übertragung. Wenn Sie eine laufende Übertragung abbrechen, bleiben die bis
dahin vorgenommenen Änderungen bestehen.

### Bisync einrichten und wiederherstellen

Für den ersten Lauf markieren Sie das gespeicherte Bisync-Profil und wählen
im Kontextmenü **Bisync initialisieren / Resync**. Legen Sie fest, welche
Dateiversion rclone bei Abweichungen bevorzugen soll. In den Bisync-Einstellungen
und im Bericht bezeichnet **Pfad1** die Quelle und **Pfad2** das Ziel. Beim
Resync führt rclone beide Ordner zusammen und legt den Vergleichsstand an.
Dabei können Dateien überschrieben und zuvor gelöschte Dateien von der anderen
Seite zurückgeholt werden. Sichern Sie wichtige Daten beider Seiten vorab und
lesen Sie den **Testlaufbericht** vor der Bestätigung. Im Bisync-Testlauf kann
rclone Änderungen auslassen oder offenlassen, welche Seite betroffen ist. Eine
im Testlauf übersprungene Kopie kann außerdem eine scheinbare Löschung im
Bericht erzeugen. Prüfen Sie die Pfade auf beiden Seiten, bevor Sie starten. Es handelt sich hierbei um Rclone-Limitierungen, welche momentan leider nicht in btClone lösbar sind.

Nach erfolgreicher Initialisierung wählen Sie **Jetzt ausführen** für normale
Läufe oder **Prüfen und starten** für eine Vorschau. btClone bewahrt den
Vergleichsstand je Profil auf. Geänderte Ordner oder Filter erfordern einen
neuen Vergleichsstand. Lesen Sie nach einer Unterbrechung zuerst die
**Laufdetails** und prüfen Sie beide Seiten, bevor Sie über die Wiederherstellung
entscheiden. Einen Resync starten Sie immer von Hand.

Wenn Sie **Zugriff anhand der Testdatei auf beiden Seiten prüfen** aktivieren,
legen Sie vor dem ersten Testlauf in beiden Ordnern eine Datei `RCLONE_TEST`
unter demselben relativen Pfad ab. Wenn Sie einen anderen Testdateinamen
eingetragen haben, verwenden Sie diesen. Achten Sie darauf, dass Ihre Filter
die Testdatei auf beiden Seiten zulassen.

## Zeitpläne einrichten

Markieren Sie ein gespeichertes Profil und wählen Sie im Kontextmenü **Zeitplan**.
Setzen Sie das Häkchen bei **Diesen Zeitplan aktivieren**, wählen Sie einen
Auslöser und speichern Sie mit **OK**.

| Auslöser | Zeitpunkt |
| --- | --- |
| **Intervall** | Wiederholt nach dem eingestellten Zeitabstand in Minuten. |
| **Täglich zur Ortszeit** | Zur angegebenen Uhrzeit (`HH:MM`) in der lokalen Windows-Zeitzone. |
| **Windows-Anmeldung** | Wenn btClone bei der Windows-Anmeldung startet. Wählen Sie im Installationsprogramm **btClone bei der Anmeldung automatisch starten**. |
| **Nach einer erfolgreichen Übertragung** | Wenn ein anderes ausgewähltes Profil eine tatsächliche Übertragung erfolgreich abgeschlossen hat. |

Mit **Übertragungen automatisch ohne Rückfrage ausführen** startet btClone
bei Fälligkeit das gespeicherte Profil direkt mit der aktuellen Konfiguration.
Eine Änderung des Speicherorts einer Verbindung kann sich auf den nächsten
Lauf auswirken. Der Zeitplan bleibt bei solchen Änderungen aktiv. Die
Übertragung kann Dateien überschreiben, verschieben oder löschen. Bei Bisync
können sich beide Seiten ändern. Initialisieren Sie Bisync vor dem ersten
geplanten Lauf. Ohne automatische Ausführung erstellt btClone einen Probelauf.
Den Bericht finden Sie im **Übertragungsverlauf**.

1. **Profil speichern.** Wenn Sie Änderungen an einem Übertragungsprofil
   speichern, pausiert btClone dessen aktiven Zeitplan.
2. **Zeitplan wieder aktivieren.** Öffnen Sie für das bereits gespeicherte Profil
   den Kontextmenüeintrag **Zeitplan**. Prüfen Sie die Einstellungen im Reiter
   **Profil**. Wählen Sie unter **Einstellungen** die Option **Diesen Zeitplan
   aktivieren** und bestätigen Sie mit **OK**. Wenn Übertragungen ohne
   Rückfrage starten sollen, wählen Sie vorher zusätzlich **Übertragungen
   automatisch ohne Rückfrage ausführen**.

btClone muss für Zeitpläne im Hintergrund weiterlaufen. Das ausgeblendete Fenster im Infobereich
reicht dafür aus. Während einer laufenden Übertragung wartet ein fälliger
Zeitplan. Mehrere verpasste Zeitpunkte eines täglichen oder wiederkehrenden
Zeitplans können zu einem Lauf zusammengefasst werden. Fehler können den
Zeitplan pausieren, etwa wenn eine benötigte Verbindung fehlt oder die Datei
sich nicht entsperren lässt. Prüfen Sie den Verlauf im Dialog **Zeitplan** und die
**Laufdetails** im **Übertragungsverlauf**. Fehlgeschlagene Vorschauen und
Übertragungen zeigen die erkennbare Ursache. Mit **Details kopieren** im
Fehlerdialog oder in den Laufdetails übernehmen Sie die Diagnose für eine
Fehlermeldung. Beheben Sie die Ursache und
aktivieren und speichern Sie den Zeitplan erneut.

## Einstellungen

Öffnen Sie **Extras > Einstellungen** (`Strg+,`).

- Im Bereich **Allgemein** stellen Sie Oberflächensprache, Größendarstellung und das
  Verhalten beim Schließen ein. Unter **Benachrichtigungen für Einbindungen und
  Übertragungen** wählen Sie, wann btClone Sie benachrichtigt. **Nur Fehler**
  zeigt auch Windows-Benachrichtigungen bei Einbindungsproblemen. **Abschluss
  und Fehler** meldet zusätzlich, wenn eine Einbindung bereit ist oder sicher
  ausgehängt wurde. Im Ruhemodus werden keine Benachrichtigungen ausgegeben.
- Unter **Design** wählen Sie eine helle oder dunkle Darstellung oder
  übernehmen die Windows-Einstellung.
- Unter **Einbindungen** geben Sie als **Standardordner für Einbindungen** den
  absoluten Pfad zu einem vorhandenen Ordner ein oder nutzen
  **Übergeordneten Ordner wählen...**. Nach dem Speichern schlägt btClone diesen
  Ordner bei neuen Profilen vor, sobald Sie als Zieltyp einen Ordner wählen.
  Sie können den Vorschlag im Profil ändern. Wenn Sie die Einstellung leeren,
  bleibt das Feld für den übergeordneten Ordner bei neuen Profilen leer.
  Bestehende Profile behalten ihr gespeichertes Ziel.
- Unter **Tastatur** ändern oder erfassen Sie das globale Tastenkürzel zum
  Ein- und Ausblenden des Hauptfensters von btClone. Die Vorgabe lautet `Strg+Alt+Umschalt+C`.

Mit **Übernehmen** speichern Sie die Einstellungen und lassen den Dialog
geöffnet. **OK** speichert und schließt den Dialog.
Für eine neue Oberflächensprache oder Darstellung beenden und öffnen Sie
btClone erneut.

## Infobereich und Programmende

Mit dem Menüpunkt **Datei > In den Infobereich ausblenden** verbergen Sie das Hauptfenster.
Wenn Sie die entsprechende Einstellung aktiviert haben, reicht  hierfür auch das
simple Schließen des Fensters, etwa mit `ALT+f4`. Laufende Einbindungen und Zeitpläne bleiben dabei
aktiv. Über das btClone-Symbol im Infobereich oder das globale Kürzel
können Sie das Hauptfenster wieder öffnen.

Der Menüpunkt **Datei > Anwendung beenden** (`Strg+Q`) beendet btClone vollständig.
Bei einer laufenden Übertragung fragt btClone, ob sie abgebrochen werden soll.
Mit **Ja** brechen Sie sie ab und btClone setzt das Beenden nach dem Abbruch fort.
Mit **Nein** bleibt btClone geöffnet und die Übertragung läuft weiter. Bei aktiven
Einbindungen fragt btClone vor dem Beenden und Aushängen nach. Wenn das sichere Aushängen blockiert ist, bleibt btClone geöffnet,
damit Sie den Upload- oder Dateistatus prüfen können.

Beim Herunterfahren, Neustart oder Abmelden setzt btClone den Start neuer
Übertragungen aus und versucht, aktive Einbindungen automatisch auszuhängen.
btClone hängt Einbindungen auch dann ohne Rückfrage aus, wenn es nicht
feststellen kann, ob noch Dateien zum Schreiben geöffnet sind. **Ohne VFS-Cache
oder im Cachemodus Minimal können dabei ungesicherte Änderungen verloren gehen.**
Speichern Sie Ihre Änderungen und schließen Sie geöffnete Dateien vor dem
Herunterfahren. Ein erkannter laufender Upload blockiert das Aushängen.
Beim manuellen Aushängen müssen Sie das Schließen der Dateien bestätigen.

Wenn Windows meldet, dass btClone seine Laufwerke aushängt, warten Sie bis zu
30 Sekunden. Wenn btClone Sie zum Abbrechen des Herunterfahrens auffordert,
wählen Sie **Abbrechen**.
Wenn Sie zum Desktop zurückkehren und noch eine Übertragung läuft, fragt der
Dialog **Herunterfahren angehalten** nach. Wählen Sie **Ja**, um die Übertragung
abzubrechen, oder **Nein**, um sie weiterlaufen zu lassen. Starten Sie das
Herunterfahren erneut, sobald die Übertragung beendet ist.

Eine geöffnete Übertragungsvorschau bleibt während des Herunterfahrens lesbar.
Wenn Sie das Windows-Herunterfahren abbrechen und die Vorschau geöffnet lassen,
können Sie sie aktualisieren oder die Übertragung ausdrücklich starten.

Speichern Sie bei einer blockierten Einbindung Ihre Änderungen, schließen Sie
die Dateien und Programme, die die Einbindung verwenden, und warten Sie auf
das Ende der Uploads. Wählen Sie **Erneut sicher aushängen** oder verwenden Sie
die Registerkarte **Einbindungen**. Wenn btClone die Einbindungen im Hintergrund
aushängt, zeigt der Status an, wann Sie das Herunterfahren erneut starten können.
Bei beschreibbaren Einbindungen mit VFS-Cache bleibt nach dem automatischen
Aushängen der Wiederherstellungseintrag erhalten, wenn Sie das Schließen der
Dateien nicht bestätigt haben.
Erzwungenes Herunterfahren kann Übertragungen und Uploads unterbrechen.

## Daten, Sicherungen und Deinstallation

btClone speichert Einstellungen, Profile und Verläufe standardmäßig im Ordner
`%LOCALAPPDATA%\btClone`. Von btClone privat verwaltete Konfigurationen können
unter `%APPDATA%\btClone` liegen. Den tatsächlichen Pfad der aktiven
rclone-Datei finden Sie unter **Extras > Konfiguration**.

Im Sicherungsdialog, erreichbar unter **Extras > Konfiguration > Sicherungen** können Sie die aktive
rclone-Konfiguration sichern, eine Kopie exportieren oder eine Sicherung dieser
Konfiguration wiederherstellen. Wenn Sie den bisherigen Stand vor Verbindungsänderungen behalten möchten, wählen Sie **Sicherung erstellen**. Vor
einer Änderung des Dateischutzes oder dem Einspielen einer Sicherung über eine
funktionsfähige Konfiguration sichert btClone die aktive Datei mit ihrem
bisherigen Schutz.

Für eine ältere verschlüsselte Sicherung kann eventuell ein älteres Passwort
erforderlich sein. Die Wiederherstellung setzt die Verbindungsdefinitionen und
Zugangsdaten auf den Stand der Sicherung zurück. Prüfen Sie vor der Bestätigung
den angezeigten Pfad und das Datum der Sicherung.

Über **Extras > Konfiguration > Verschlüsselung** können Sie den Schutz der
Konfigurationsdatei ändern. Schließen Sie dafür alle Dateien auf eingebundenen
Laufwerken und beenden Sie laufende Übertragungen. Aktive Einbindungen müssen
sich sicher aushängen lassen, bevor btClone den Schutz ändern kann.

### btClone deinstallieren

1. Prüfen Sie, ob alle Uploads abgeschlossen sind. Beenden Sie btClone über
   **Datei > Anwendung beenden** und warten Sie, bis es geschlossen ist.
2. Deinstallieren Sie btClone. Dabei wird auch die vom Installationsprogramm
   angelegte Autostart-Verknüpfung entfernt.

Standardmäßig bleiben die Nutzerdaten erhalten. Die optionale Bereinigung
entfernt Einstellungen, Profile, hinterlegte Konfigurationen in den btClone-
AppData-Ordnern, Sicherungen, gespeicherte Konfigurationspasswörter und die
btClone zugeordneten Caches. Dabei gehen ausstehende Schreibvorgänge in diesen
Caches verloren. Konfigurationen außerhalb dieser Ordner, rclone, WinFsp und
Ihre Dateien am Speicherort bleiben erhalten.

## Barrierefreie Bedienung

btClone verwendet native Windows-Menüs, Listen und Dialoge. Mit `Tab` und
`Umschalt+Tab` wechseln Sie zwischen Bedienelementen. Wenn die Registerleiste
den Fokus hat, wechseln Sie mit `Pfeil links` und `Pfeil rechts` zwischen den
Bereichen. Mit `Tab` wechseln Sie dann zu den Bedienelementen der ausgewählten
Registerkarte. In den Listen öffnen Sie mit `Eingabe` die Details zum
ausgewählten Eintrag. Meldungen in den Detailfenstern und unter **Aktivitäten**
lassen sich mit der Tastatur auswählen und kopieren.

| Taste | Aktion |
| --- | --- |
| `Umschalt+F10` oder Menütaste | Öffnet das Kontextmenü. |
| `Strg+N` | Fügt eine Verbindung hinzu. |
| `Strg+E` | Bearbeitet die ausgewählte Verbindung, Einbindung oder das ausgewählte Übertragungsprofil, wenn **Bearbeiten** verfügbar ist. Bei Einbindungen und Übertragungsprofilen muss der Fokus in der jeweiligen Liste stehen. |
| `F2` | Benennt die ausgewählte Verbindung um. |
| `Strg+M` | Fügt eine Einbindung hinzu. |
| `Strg+T` | Erstellt ein Übertragungsprofil. |
| `Strg+Umschalt+T` | Öffnet die Einstellungen für eine temporäre Übertragung. |
| `F5` oder `Strg+R` | Lädt die Konfiguration unter **Verbindungen** und im Dialog **Konfiguration** neu. Im Dialog **Installationen** startet das Kürzel die Suche erneut. |
| `Entf` | Entfernt den ausgewählten Eintrag nach Bestätigung, sofern die Aktion verfügbar ist. |
| `Strg+L` | Öffnet Aktivitäten bzw. Einstellungen. |
| `F1` | Öffnet das Benutzerhandbuch im Standardbrowser. |
| `Alt+F4` | Beendet oder minimiert das Hauptfenster in den Infobereich, gemäß der jeweiligen Einstellung. |
| `Strg+Q` | Beendet btClone vollständig |

## Fehlerbehebung

### rclone wird nicht gefunden

Öffnen Sie **Extras > Installationen** und wählen Sie **Erneut suchen** oder
geben Sie den Pfad über **rclone.exe auswählen** an. Wenn Sie rclone verschoben
oder ersetzt haben, prüfen Sie die angezeigte Version und bestätigen Sie die
richtige Auswahl. In der **Übersicht** finden Sie die Installationsdetails.

### Die Konfiguration ist gesperrt, fehlt oder wurde geändert

Öffnen Sie **Extras > Konfiguration** und vergleichen Sie den angezeigten Pfad
mit dem Speicherort Ihrer Datei. Der Dialog zeigt je nach Zustand eine passende
Aktion an.

- **Vorhandenes Passwort hinterlegen** prüft das bisherige Passwort und
  hinterlegt es erneut, wenn btClone die Datei damit öffnen kann.
- **Geänderte Datei prüfen** lässt Sie etwa einen geänderten Standardpfad
  überprüfen und die Datei ausdrücklich übernehmen. Für eine gewöhnliche
  Aktualisierung der Verbindungen in derselben Datei wählen Sie **Neu laden**.
- **Aus Sicherung wiederherstellen** bietet bei fehlender oder beschädigter
  Datei die Wiederherstellung an. Prüfen Sie den angegebenen Pfad und die
  verfügbaren Sicherungen, bevor Sie fortfahren.

Wurde eine Passwortänderung unterbrochen, geben Sie das Passwort ein, mit dem
sich die Datei aktuell öffnen lässt. Eine fertige Datei aus einer unterbrochenen
Erstellung oder einem Import können Sie als vorhandene Konfiguration auswählen.

Zur Prüfung verbliebener temporärer Konfigurationsdateien öffnen Sie
**Arbeitsdateien** in der Konfiguration. Mit **Nächste Seite** blättern Sie
weiter, mit **Aktualisieren** kehren Sie zur ersten Seite zurück. **Nur
löschbare Dateien anzeigen** filtert die Liste. Eine Seite kann leer sein,
auch wenn **Nächste Seite** verfügbar ist.

Wählen Sie unbenutzte Einträge auf der aktuellen Seite aus und verwenden Sie
**Ausgewählte Dateien entfernen** oberhalb der Liste. Die Auswahldetails
erklären, wenn das Entfernen nicht verfügbar ist. Nach der Bestätigung prüft
btClone jeden Eintrag erneut, zeigt das Ergebnis an und kehrt mit dem aktuellen
Filter zur ersten Seite zurück.

Erkennbare Arbeitsdateien mit fehlendem oder veraltetem Herkunftsnachweis
und leere Arbeitsordner lassen sich nach einem zusätzlichen Hinweis in der
Bestätigung entfernen. Bei aktiven Dateien, Wiederherstellungsdaten oder
unerwarteten Ordnerinhalten ist die Aktion gesperrt.

### Ein Laufwerk lässt sich nicht ein- oder aushängen

Prüfen Sie, ob WinFsp verfügbar ist, der Laufwerksbuchstabe frei ist und der
Verbindungstest gelingt. Starten Sie btClone mit normalen Benutzerrechten,
damit die Einbindung in derselben Sitzung wie der Explorer liegt. Öffnen Sie
bei einem blockierten Aushängen die **Einbindungsdetails** und prüfen Sie, ob
ein Upload läuft. Speichern und schließen Sie Dateien und Programme, die auf
die Einbindung zugreifen, bevor Sie es erneut versuchen. Bei fehlendem
Speicherplatz geben Sie Platz außerhalb des betroffenen Caches frei. Behalten
Sie den Cache, wenn Sie noch nicht hochgeladene Änderungen wiederherstellen
möchten. Prüfen Sie nach der Wiederherstellung die betroffenen Dateien am
Speicherort.

### Eine Vorschau oder Übertragung schlägt fehl

Markieren Sie im **Übertragungsverlauf** den Eintrag und öffnen Sie
die **Laufdetails** mit `Eingabe` oder über das Kontextmenü des Eintrags. Prüfen
Sie die gemeldeten Pfade, Zugriffsrechte, Filter und Löschgrenzen. Ist die
Übertragung selbst fehlgeschlagen, können bereits Änderungen erfolgt sein.
Beheben Sie die Ursache. Mit **Prüfen und starten** können Sie vor dem
erneuten Lauf eine frische Vorschau erstellen.

### Das Hauptfenster ist nicht sichtbar

Prüfen Sie den Windows-Infobereich, gegebenenfalls unter den ausgeblendeten
Symbolen. Verwenden Sie das btClone-Symbol oder das globale Tastenkürzel.
Ist das globale Kürzel bereits anderweitig belegt, können Sie btClone über
das Startmenü erneut aufrufen. Wählen Sie im geöffneten Fenster unter
**Extras > Einstellungen > Tastatur** eine andere Kombination.
