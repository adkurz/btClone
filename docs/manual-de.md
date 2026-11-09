# btClone – Benutzerhandbuch

Mit btClone verwalten Sie Verbindungen zu Cloudspeichern, Servern und anderen
von rclone unterstützten Speicherorten. Sie können diese Speicherorte im
Windows-Explorer öffnen, Dateien zwischen Ordnern übertragen und Übertragungen
zeitgesteuert ausführen. Gespeicherte Profile halten fest, welche Ordner und
Einstellungen Sie für wiederkehrende Aufgaben verwenden.

Dieses Handbuch beschreibt die installierbare und die portable Windows-Version.
Die Bezeichnungen in den Anleitungen entsprechen der deutschen Oberfläche.

## Inhalt

- [Voraussetzungen](#voraussetzungen)
- [Installation](#installation)
- [Erster Start](#erster-start)
- [Hauptfenster](#hauptfenster)
- [Verbindungen verwalten](#verbindungen-verwalten)
- [Speicherorte einbinden](#speicherorte-einbinden)
- [Dateien übertragen](#dateien-übertragen)
- [Zeitpläne einrichten](#zeitpläne-einrichten)
- [Einstellungen](#einstellungen)
- [Infobereich und Programmende](#infobereich-und-programmende)
- [Daten, Sicherungen und Deinstallation](#daten-sicherungen-und-deinstallation)
- [Barrierefreie Bedienung](#barrierefreie-bedienung)
- [Fehlerbehebung](#fehlerbehebung)

## Voraussetzungen

- Windows 11 auf einem x64-PC.
- Die btClone-Installationsdatei oder das portable ZIP-Archiv. Beide Pakete
  enthalten die benötigte Laufzeit. Eine separate Python-Installation ist
  überflüssig.
- Eine kompatible Windows-x64-Version von rclone. rclone stellt die
  Verbindungen her und führt Einbindungen sowie Übertragungen aus.
- WinFsp für Einbindungen im Explorer. Für die Konfigurationsverwaltung und
  Übertragungen genügt rclone.

Richten Sie rclone und bei Bedarf WinFsp separat ein. Die offiziellen
Anleitungen finden Sie in btClone unter **Hilfe > Rclone-Anleitung** und
**Hilfe > WinFsp-Anleitung**. Starten Sie btClone mit Ihrem normalen
Windows-Benutzerkonto.

## Installation

### Installierbare Version

1. Starten Sie `btClone-<Version>-setup-windows-x64.exe`.
2. Wählen Sie die Sprache des Installationsassistenten und bei Bedarf eine
   Desktopverknüpfung.
3. Schließen Sie die Installation ab und starten Sie btClone über das Startmenü.

Die Installation gilt für den aktuellen Windows-Benutzer und benötigt keine
Administratorrechte. Der Standardordner ist
`%LOCALAPPDATA%\Programs\btClone`. Wählen Sie bei einer Neuinstallation einen
leeren Ordner. Für ein Update beenden Sie btClone vollständig und verwenden
anschließend das bestehende Installationsverzeichnis.

### Portable Version

1. Entpacken Sie `btClone-<Version>-windows-x64.zip` in einen eigenen Ordner.
2. Starten Sie `btClone.exe` aus dem entpackten btClone-Ordner.

Lassen Sie den Ordner `_internal` neben der Programmdatei. Für ein Update
entpacken Sie das neue Archiv nach dem Beenden von btClone in einen neuen
Ordner. Falls Sie den Start bei der Windows-Anmeldung verwenden, speichern Sie
diese Einstellung aus dem neuen Ordner erneut, damit Windows den neuen
Programmstandort verwendet.

Die portable Ausgabe verwendet dieselben benutzerbezogenen Speicherorte wie die
installierte Ausgabe. Beim Kopieren des Programmordners auf einen anderen
Rechner bleiben Einstellungen, Profile und gespeicherte Passwörter auf dem
bisherigen Rechner.

## Erster Start

1. Wählen Sie unter **Extras > Installationen** eine gefundene
   rclone-Installation und übernehmen Sie die Auswahl. Über
   **rclone.exe auswählen** können Sie direkt zu einer vorhandenen Datei
   wechseln. Wenn Sie rclone oder WinFsp gerade eingerichtet haben, wählen Sie
   **Erneut suchen**.
2. Öffnen Sie **Extras > Konfiguration**, falls der Dialog noch nicht geöffnet
   ist. Wählen Sie, welche rclone-Konfigurationsdatei btClone verwenden soll.
3. Sobald die Konfiguration bereit ist, zeigt **Verbindungen** die vorhandenen
   Einträge an. Sie können dort einen Eintrag testen oder eine neue Verbindung
   hinzufügen.

### Konfiguration auswählen

| Auswahl | Verwendung |
| --- | --- |
| **rclone-Standarddatei verwenden** | rclone ermittelt den Speicherort seiner Standarddatei. |
| **Vorhandene Datei auswählen** | Sie geben den Speicherort einer bestehenden Datei vor. |
| **Neue Datei erstellen** | Sie richten eine neue Konfiguration ein und wählen ihren Schutz. |
| **Datei als private Kopie importieren** | btClone verwendet eine separate Kopie. Spätere Änderungen an der Kopie betreffen die ursprüngliche Datei nicht. |

Eine direkt geöffnete Datei bleibt an ihrem bisherigen Ort. Wenn Sie später eine
Verbindung ändern, sehen auch andere rclone-Anwendungen diese Änderung, sofern
sie dieselbe Datei verwenden. Gespeicherte Einbindungs- und Übertragungsprofile
bleiben ihrer ursprünglichen Konfiguration zugeordnet. Wenn nach einem Wechsel
ein Profil nicht verfügbar ist, wählen Sie wieder seine Konfiguration oder
bearbeiten Sie das Profil und wählen Sie die Verbindungen ausdrücklich neu.

Bei einer verschlüsselten Datei geben Sie das **vorhandene Konfigurationspasswort**
ein und stimmen der Registrierung zu. btClone speichert das Passwort in der
Windows-Anmeldeinformationsverwaltung für dieses Benutzerkonto auf diesem
Computer. Auf einem anderen Computer oder unter einem anderen Windows-Konto
müssen Sie das Passwort erneut registrieren. Eine unverschlüsselte Datei können
Sie direkt ohne Konfigurationspasswort öffnen.

## Hauptfenster

| Bereich | Aufgaben |
| --- | --- |
| **Verbindungen** | Verbindungen der aktiven Konfiguration anlegen, bearbeiten, testen und prüfen. |
| **Einbindungen** | Profile verwalten, Speicherorte ein- und aushängen sowie Uploads prüfen. |
| **Übertragungen** | Profile bearbeiten, Vorschauen erstellen, Übertragungen starten und den Verlauf lesen. |
| **Übersicht** | Ausgewählte rclone-Installation, WinFsp und Zustand der Konfiguration prüfen. |
| **Aktivitäten** | Letzte Meldungen und Fehler nachlesen und bei Bedarf kopieren. |

Die Menüs **Verbindung**, **Einbindung** und **Übertragung** enthalten die
Aktionen für den jeweiligen Bereich. Häufige Aktionen finden Sie auch im
Kontextmenü des ausgewählten Eintrags. **Extras** enthält Installationen,
Konfiguration und Einstellungen. **Hilfe > Benutzerhandbuch** öffnet dieses
Handbuch im Browser, auch ohne Internetverbindung. `F1` zeigt die Hilfe zum
aktuellen Bereich an.

## Verbindungen verwalten

Eine **Verbindung** ist ein benannter Zugang zu einem Speicherort. rclone nennt
ihn *Remote*. Eine Verbindung kann beispielsweise zu einem Cloudkonto, einem
SFTP-Server oder einem verschlüsselten Ordner führen.

1. Öffnen Sie **Verbindungen** und wählen Sie **Verbindung hinzufügen**
   (`Strg+N`).
2. Suchen Sie nach dem Namen oder Kürzel des Anbieters. Welche Typen und
   Einstellungen zur Verfügung stehen, hängt von der gewählten rclone-Version
   ab.
3. Geben Sie der Verbindung einen Namen und füllen Sie die angezeigten Felder
   aus. Weitere Optionen finden Sie unter **Erweiterte Einstellungen anzeigen**.
   Wenn der Anbieter eine Anmeldung im Browser verlangt, folgen Sie dem
   Assistenten und prüfen Sie dabei das gewählte Konto.
4. Prüfen und speichern Sie die Angaben. Markieren Sie anschließend die
   Verbindung und wählen Sie **Testen**. Der Test liest ein Verzeichnis, ohne
   Dateien zu verändern. Auch ein leeres Verzeichnis kann den Test bestehen.

Sie können Verbindungen bearbeiten, umbenennen, duplizieren oder bei Bedarf
**Erneut autorisieren**. Bei SFTP vergleichen Sie vor dem Bestätigen eines neuen
oder geänderten SSH-Hostschlüssels den angezeigten Fingerabdruck mit der Angabe
Ihres Serverbetreibers. Beim Entfernen einer Verbindung wird ihre Definition aus
der Konfiguration gelöscht. Die Dateien am Speicherort bleiben erhalten.
Abhängige Verbindungen oder Profile müssen Sie gegebenenfalls zuerst prüfen
und ändern.

### Dateien mit Crypt verschlüsseln

Wählen Sie beim Hinzufügen den Typ **Crypt**, wenn rclone die über diese
Verbindung gespeicherten Dateien verschlüsseln soll. Wählen Sie eine vorhandene
Verbindung als Grundlage und verwenden Sie dafür möglichst einen eigenen leeren
Ordner. Bereits vorhandene Dateien werden durch das Einrichten der
Crypt-Verbindung nicht umgewandelt. Bewahren Sie die Crypt-Zugangsdaten sicher
auf, da Sie sie zum späteren Lesen der verschlüsselten Dateien benötigen.

Die Verschlüsselung der Konfigurationsdatei schützt die darin gespeicherten
Verbindungsdaten. Die Verschlüsselung der Dateien am Speicherort richten Sie
gesondert über Crypt ein.

## Speicherorte einbinden

1. Markieren Sie die gewünschte Verbindung und wählen Sie
   **Einbindung > Einbindung hinzufügen** (`Strg+M`).
2. Geben Sie dem Profil einen Namen. Wenn Sie das Verbindungsverzeichnis leer
   lassen, binden Sie das Stammverzeichnis der Verbindung ein.
3. Wählen Sie einen automatischen oder freien Laufwerksbuchstaben. Für eine
   Ordnereinbindung wählen Sie den Modus **Festplatte** und geben einen neuen
   Ordner unter einem bestehenden lokalen NTFS-Ordner an. Falls Windows
   Ordnereinbindungen blockiert, verwenden Sie für ein neues Profil einen
   Laufwerksbuchstaben.
4. Speichern Sie das Profil. Markieren Sie es unter **Einbindungen** und wählen
   Sie **Einhängen**. Sobald es als **Eingebunden** angezeigt wird, können Sie
   **Im Explorer öffnen** wählen.

Der **VFS-Cache** puffert Dateizugriffe auf dem lokalen Datenträger. Neue
Profile verwenden die Voreinstellung **Allgemeine Verwendung**, die Lese- und
Schreibzugriffe zwischenspeichert. **Konservativ** puffert vor allem
Schreibzugriffe. Mit **Schreibgeschützt** verhindern Sie Änderungen über die
Einbindung. Der Cache ersetzt keine Offline-Synchronisierung.

### Aushängen und nach einer Unterbrechung fortsetzen

Speichern und schließen Sie Dateien und Programme, die auf die Einbindung
zugreifen. Prüfen Sie bei Bedarf **Einbindung > VFS-Warteschlange und
Fähigkeiten** und warten Sie auf ausstehende Uploads. Wählen Sie dann
**Aushängen**. btClone blockiert das normale Aushängen, solange noch offene
Dateien, ausstehende oder fehlgeschlagene Uploads vorliegen oder sich der
Zustand nicht zuverlässig prüfen lässt.

**Stoppen erzwingen** kann laufende Schreibvorgänge unterbrechen. btClone
behält den Cache für die Wiederherstellung. Prüfen Sie nach einem Absturz oder
erzwungenen Stopp das betroffene Profil und folgen Sie beim erneuten Einhängen
dem Wiederherstellungsdialog. Verwenden Sie den ursprünglichen Einbindungspunkt
und Cache. Prüfen Sie, ob Verbindung und Speicherort noch stimmen, da
zurückgebliebene Schreibvorgänge neuere Dateien überschreiben können.

### Automatisch einhängen

Aktivieren Sie unter **Extras > Einstellungen** die Option **btClone bei der
Windows-Anmeldung starten** und im gewünschten Profil **Automatisch einhängen,
wenn btClone mit Windows startet**. Die **Automatische Wiederherstellung** ist
eine eigene Option je Profil für bestimmte Störungen während des Betriebs.
Nach einem Neustart von btClone prüfen und bestätigen Sie das Fortsetzen einer
unterbrochenen Einbindung selbst.

## Dateien übertragen

Öffnen Sie **Übertragungen > Profile** und wählen Sie im Menü **Übertragung**
den Befehl **Übertragung hinzufügen**. Wählen Sie den Übertragungstyp und
geben Sie für beide Seiten einen lokalen Ordner oder eine vorhandene Verbindung
mit einem Verzeichnis an. Bei einer Verbindung steht ein leeres
Verzeichnisfeld für deren Stammverzeichnis. Übertragen wird der Inhalt des
gewählten Verzeichnisses.

| Typ | Wirkung |
| --- | --- |
| **Kopieren** | Überträgt fehlende und geänderte Dateien. Gleichnamige Dateien am Ziel können überschrieben werden. Zusätzliche Zieldateien bleiben erhalten. |
| **Verschieben** | Entfernt Quelldateien, sobald sie am Ziel vorhanden sind. Das gilt auch für Dateien, die dort bereits identisch vorliegen. |
| **Einseitig synchronisieren** | Gleicht das Ziel an die Quelle an. Dateien, die nur am Ziel vorhanden sind, können gelöscht werden. |
| **Bisync** | Gleicht Änderungen in beide Richtungen ab. Änderungen und Löschungen können auf die jeweils andere Seite übertragen werden. |

Beginnen Sie bei neuen Profilen mit überschaubaren Testordnern. Im Profil
können Sie Dateien über Filter ein- oder ausschließen, einen separaten
Sicherungsordner für frühere Dateiversionen angeben und bei einseitiger
Synchronisierung die Anzahl erlaubter Löschungen begrenzen. Ein Löschlimit
von `0` blockiert Löschungen, `-1` erlaubt sie ohne Mengenbegrenzung.
Ein Sicherungsordner für frühere Dateiversionen ist optional und muss vom
Übertragungsbereich getrennt sein. Er ersetzt keine vollständige Datensicherung.

### Vorschau prüfen und Übertragung starten

1. Speichern und markieren Sie das Profil. Wählen Sie **Prüfen und starten**.
2. Lesen Sie nach Abschluss der Vorschau die geplanten Änderungen. Achten Sie
   auf die Ordner und auf Dateien, die überschrieben oder gelöscht werden.
3. Bestätigen Sie den Start erst nach der Prüfung. Falls Einbindungen laufen,
   fragt btClone zusätzlich nach. Offene Dateien und ausstehende Uploads können
   mit einer Übertragung kollidieren.
4. Prüfen Sie das Ergebnis unter **Verlauf**. In den **Laufdetails** können Sie
   Meldungen zu einem einzelnen Lauf nachlesen.

Eine Vorschau ändert die Dateien in den Übertragungsordnern nicht. Sie gilt
fünf Minuten. Wenn Sie die Vorschau oder den Prüfdialog abbrechen, startet
keine Übertragung. Beim tatsächlichen Start vergleicht rclone beide Seiten
erneut. Halten Sie die Ordner während der Prüfung und der Übertragung möglichst
frei von anderen Änderungen. Wenn Sie einen bereits laufenden Auftrag
abbrechen, bleiben abgeschlossene Änderungen bestehen.

### Bisync einrichten und wiederherstellen

Für den ersten Lauf wählen Sie **Übertragung > Bisync initialisieren / Resync**.
Prüfen Sie im Trockenlaufbericht die geplanten Änderungen und bei abweichenden
Dateien die gewählte Regel für Konflikte. Ein Resync kann Dateien überschreiben
und zuvor gelöschte Dateien von der anderen Seite zurückholen. Erstellen Sie
vorher bei wichtigen Daten eine unabhängige Sicherung beider Seiten.

Nach der erfolgreichen Initialisierung verwenden Sie für normale Läufe
**Prüfen und starten**. btClone bewahrt den Vergleichsstand je Profil auf.
Wenn Sie Ordner oder Filter ändern oder ein Lauf unterbrochen wurde, lesen Sie
die Laufdetails und prüfen Sie beide Seiten, bevor Sie einen neuen Vergleich
einrichten. Zeitpläne führen niemals selbstständig einen Resync aus.

## Zeitpläne einrichten

Markieren Sie ein gespeichertes Profil und wählen Sie **Übertragung > Zeitplan**.
Aktivieren Sie den Zeitplan und wählen Sie einen Auslöser.

| Auslöser | Zeitpunkt |
| --- | --- |
| **Intervall** | Wiederholt nach dem eingestellten Zeitabstand. |
| **Täglich** | Zur angegebenen Uhrzeit in der lokalen Windows-Zeitzone. |
| **Windows-Anmeldung** | Wenn btClone mit Windows startet. Aktivieren Sie dafür zusätzlich den Start bei der Windows-Anmeldung in den Einstellungen. |
| **Nach einer erfolgreichen Übertragung** | Sobald ein anderes ausgewähltes Profil einen neuen Lauf erfolgreich abgeschlossen hat. |

Ohne **Übertragungen automatisch ohne Rückfrage ausführen** bereitet btClone
eine Vorschau vor und wartet auf Ihre Prüfung. Mit der Option darf btClone das
gespeicherte Profil unbeaufsichtigt ausführen, auch bei laufenden Einbindungen.
Das schließt die für den jeweiligen Typ möglichen Überschreibungen und
Löschungen ein. Prüfen Sie vor der Aktivierung beide Ordner, die Filter und
eventuelle Sicherungen.

btClone muss für Zeitpläne laufen. Das ausgeblendete Fenster im Infobereich
reicht dafür aus. Bei Fehlern, Unterbrechungen oder relevanten Änderungen an
Profil und Verbindungen kann der Zeitplan pausieren. Sehen Sie unter **Zeitplan**
und **Verlauf** nach, beheben Sie die Ursache und aktivieren Sie den Zeitplan
erneut.

## Einstellungen

Öffnen Sie **Extras > Einstellungen** mit `Strg+,`.

- Unter **Allgemein** stellen Sie Oberflächensprache, Größendarstellung,
  Programmstart bei der Windows-Anmeldung, Verhalten beim Schließen und
  Übertragungsbenachrichtigungen ein. Im Ruhemodus können Sie Ergebnisse
  weiterhin im Verlauf nachlesen.
- Unter **Design** wählen Sie eine helle oder dunkle Darstellung oder
  übernehmen die Windows-Einstellung.
- Unter **Tastenkürzel** ändern oder erfassen Sie das globale Kürzel zum
  Ein- und Ausblenden. Die Vorgabe lautet `Strg+Alt+Umschalt+C`.

**Übernehmen** speichert bei geöffnetem Dialog, **OK** speichert und schließt.
Für eine neue Oberflächensprache oder Darstellung beenden und öffnen Sie
btClone erneut.

## Infobereich und Programmende

Mit **Ansicht > In den Infobereich ausblenden** verbergen Sie das Hauptfenster.
Wenn Sie die entsprechende Einstellung aktiviert haben, funktioniert auch das
Schließen des Fensters so. Laufende Einbindungen und Zeitpläne bleiben dabei
aktiv. Über das btClone-Symbol im Windows-Infobereich oder das globale Kürzel
können Sie das Hauptfenster wieder öffnen.

Mit **Datei > Anwendung beenden** (`Strg+Q`) beenden Sie btClone vollständig.
Lassen Sie eine laufende Übertragung zuerst fertig werden oder brechen Sie sie
gezielt ab. Bei aktiven Einbindungen fragt btClone vor dem Aushängen nach. Wenn
das sichere Aushängen blockiert ist, bleibt btClone geöffnet, damit Sie den
Upload- oder Dateistatus prüfen können.

## Daten, Sicherungen und Deinstallation

btClone speichert Einstellungen, Profile und Verläufe normalerweise unter
`%LOCALAPPDATA%\btClone`. Von btClone privat verwaltete Konfigurationen können
unter `%APPDATA%\btClone` liegen. Den tatsächlichen Pfad der aktiven
rclone-Datei finden Sie unter **Extras > Konfiguration**.

Unter **Sicherungen** können Sie die aktive Konfiguration sichern, eine Kopie
exportieren oder eine passende Sicherung wiederherstellen. btClone sichert die
Datei auch vor eigenen Konfigurationsänderungen. Die Sicherungen behalten den
jeweiligen Schutz der Datei. Behandeln Sie unverschlüsselte Konfigurationen und
Kopien als vertraulich. Für ältere verschlüsselte Sicherungen kann das damals
verwendete Passwort erforderlich sein. Die Wiederherstellung betrifft die
Verbindungsdefinitionen und Zugangsdaten, nicht die Dateien in der Cloud.

Über **Verschlüsselung** können Sie den Schutz der Konfigurationsdatei ändern.
Schließen Sie dafür zuerst alle Dateien auf eingebundenen Laufwerken und
beenden Sie laufende Übertragungen. Prüfen Sie bei Wiederherstellungen den
angezeigten Dateipfad und den Stand der Sicherung, bevor Sie die aktuelle Datei
ersetzen.

### Installierte Version deinstallieren

1. Wenn Sie die Nutzerdaten behalten möchten, deaktivieren Sie gegebenenfalls
   den Start bei der Windows-Anmeldung in btClone.
2. Beenden Sie btClone vollständig. Prüfen Sie zuvor, ob alle Uploads
   abgeschlossen sind.
3. Öffnen Sie in Windows **Einstellungen > Apps > Installierte Apps** und
   deinstallieren Sie btClone.

Standardmäßig bleiben die Nutzerdaten erhalten. Die freiwillige vollständige
Bereinigung entfernt auch Einstellungen, Profile, private Konfigurationen,
Sicherungen, gespeicherte Konfigurationspasswörter und die btClone zugeordneten
Caches. Dabei gehen auch noch ausstehende Schreibvorgänge in diesen Caches
verloren. Externe rclone-Konfigurationen, rclone, WinFsp und Ihre Dateien am
Speicherort bleiben erhalten.

### Portable Version entfernen

Deaktivieren Sie bei Bedarf den Start bei der Windows-Anmeldung und beenden Sie
btClone vollständig. Anschließend können Sie den entpackten Programmordner
entfernen. Die separat gespeicherten Nutzerdaten bleiben dabei erhalten.

## Barrierefreie Bedienung

btClone verwendet native Windows-Menüs, Listen und Dialoge. Mit `Tab` und
`Umschalt+Tab` wechseln Sie zwischen Bedienelementen. Auf der Registerleiste
wechseln Sie mit den Pfeiltasten zwischen den Bereichen. In den Listen öffnen
Sie mit `Eingabe` die Details zum ausgewählten Eintrag. Meldungen in den
Detailfenstern und unter **Aktivitäten** lassen sich mit der Tastatur auswählen
und kopieren.

| Taste | Aktion |
| --- | --- |
| `Umschalt+F10` oder Menütaste | Öffnet dasselbe Kontextmenü wie ein Rechtsklick. |
| `Strg+N` / `Strg+E` / `F2` | Fügt eine Verbindung hinzu, bearbeitet oder benennt sie um. |
| `Strg+M` | Fügt eine Einbindung hinzu. |
| `F5` oder `Strg+R` | Aktualisiert den aktuellen Bereich. |
| `Entf` | Entfernt den ausgewählten Eintrag nach Bestätigung, sofern die Aktion verfügbar ist. |
| `Strg+L` / `Strg+,` | Öffnet Aktivitäten bzw. Einstellungen. |
| `F1` | Öffnet die Hilfe zum aktuellen Bereich. |
| `Alt+F4` / `Strg+Q` | Schließt das Fenster gemäß Einstellung bzw. beendet btClone. |

## Fehlerbehebung

### rclone wird nicht gefunden

Öffnen Sie **Extras > Installationen** und wählen Sie **Erneut suchen** oder
geben Sie den Pfad über **rclone.exe auswählen** an. Wenn Sie rclone verschoben
oder ersetzt haben, prüfen Sie die angezeigte Version und bestätigen Sie die
richtige Auswahl. In der **Übersicht** finden Sie die Installationsdetails.

### Die Konfiguration ist gesperrt, fehlt oder wurde geändert

Öffnen Sie **Extras > Konfiguration** und vergleichen Sie den angezeigten Pfad
mit dem Speicherort Ihrer Datei. Geben Sie bei einer verschlüsselten Datei das
bisherige Passwort ein, wenn btClone zum Entsperren auffordert. Wurde die Datei
außerhalb von btClone geändert, prüfen Sie die Änderung und laden Sie die
Konfiguration neu. Ist die Datei beschädigt, bewahren Sie sie auf und prüfen
Sie die vorhandenen Sicherungen.

### Ein Laufwerk lässt sich nicht ein- oder aushängen

Prüfen Sie, ob WinFsp verfügbar ist, der Laufwerksbuchstabe frei ist und der
Verbindungstest gelingt. Öffnen Sie bei einem blockierten Aushängen die
**Einbindungsdetails**, prüfen Sie die Uploads und schließen Sie geöffnete
Dateien. Bei fehlendem Speicherplatz geben Sie Platz außerhalb des betroffenen
Caches frei. Bewahren Sie bei einer Unterbrechung den Cache für die
Wiederherstellung auf.

### Eine Vorschau oder Übertragung schlägt fehl

Öffnen Sie **Verlauf > Laufdetails** über die ausgewählte Zeile oder das Menü
**Übertragung**. Prüfen Sie die gemeldeten Pfade, Zugriffsrechte, Filter und
Löschgrenzen. Eine fehlgeschlagene Vorschau hat keine Übertragung gestartet.
Ist die Übertragung selbst fehlgeschlagen, können bereits Änderungen erfolgt
sein. Beheben Sie die Ursache und erstellen Sie eine neue Vorschau, bevor Sie
den Auftrag erneut starten.

### Das Hauptfenster ist nicht sichtbar

Prüfen Sie den Windows-Infobereich, gegebenenfalls unter den ausgeblendeten
Symbolen. Verwenden Sie das btClone-Symbol oder das globale Tastenkürzel.
Wenn Windows das Kürzel bereits anderweitig verwendet, wählen Sie unter
**Extras > Einstellungen > Tastenkürzel** eine andere Kombination.
