# btClone – Benutzerhandbuch

btClone ist eine Windows-Anwendung zur einfachen Verwendung des Programms **rclone**. Es ermöglicht den Zugriff auf Cloudspeicher und
Server. Die Anwendung kann deren Verzeichnisse als Laufwerke oder Ordner
im Windows-Explorer einbinden. Auf diese Weise lassen sich die dort
gespeicherten Dateien mit den gewohnten Windows-Anwendungen öffnen und
bei vorhandenen Schreibrechten auch bearbeiten.

btClone kann auch Dateien kopieren, verschieben oder synchronisieren.
Als Quelle und Ziel kommen sowohl lokale Ordner als auch Verzeichnisse
in einem Cloudspeicher oder auf einem Server infrage. Beim
Synchronisieren wird der Dateibestand in einer Richtung oder in beiden
Richtungen abgeglichen. Übertragungen können bei Bedarf oder nach einem
Zeitplan gestartet werden. So lassen sich etwa die Dateien eines lokalen
Projektordners jeden Abend in einen Archivordner im Cloudspeicher
kopieren.

Eine **Verbindung** enthält die Einstellungen für den Zugang zu einem
Speicherort. Dieselbe Verbindung kann in mehreren Profilen verwendet
werden. Ein **Einbindungsprofil** legt fest, welches Verzeichnis unter
welchem Laufwerksbuchstaben oder Ordnerpfad im Explorer erscheint. Ein
**Übertragungsprofil** hält Quelle, Ziel und die gewünschte
Übertragungsart fest, damit dieselbe Aufgabe erneut ausgeführt werden
kann. Für einmalige Vorgänge bietet btClone eine **temporäre Übertragung**
ohne gespeichertes Profil an.

Die Einrichtung und Bedienung erfolgen in btClone. Im Hintergrund
übernimmt das separat installierte Programm **rclone** den Zugriff auf
die jeweiligen Dienste und die Dateioperationen. Welche Cloudspeicher
und Serverdienste zur Verfügung stehen, hängt von der verwendeten
rclone-Version ab. Für Einbindungen im Windows-Explorer ist außerdem
**WinFsp** erforderlich.

## Inhalt

[TOC]

## Installation und erster Start

Voraussetzungen sind Windows 11 (x64) und eine kompatible Windows-x64-Version
von rclone. Für Einbindungen im Explorer ist zusätzlich WinFsp erforderlich.
Die Installation und Aktualisierung von rclone und WinFsp erfolgen separat.
Im Menü **Hilfe** verweisen die Einträge **Rclone-Anleitung** und
**WinFsp-Anleitung** auf die jeweiligen Installationsanleitungen.

1. Zur Installation wird die Datei `btClone-<Version>-setup-windows-x64.exe`
   ausgeführt. btClone wird für das aktuelle Windows-Konto installiert. Die
   benötigte Laufzeit ist bereits enthalten. Für die Installation sind
   keine Administratorrechte erforderlich.
2. Sollen Einbindungen oder Zeitpläne bei der Windows-Anmeldung starten, muss
   im Installationsprogramm das Kontrollkästchen **btClone bei der Anmeldung
   automatisch starten** aktiviert sein. Die einzelnen Aufgaben werden
   später in btClone eingerichtet.
3. Wenn beim Start von btClone der Dialog **Installationen** erscheint,
   lässt sich die gewünschte rclone-Installation markieren und mit der
   Schaltfläche **Auswahl verwenden** bestätigen. Ist sie nicht aufgeführt,
   kann die Programmdatei über die Schaltfläche **rclone.exe auswählen**
   angegeben werden. Nach einer separaten rclone-Installation aktualisiert
   der Schalter **Erneut suchen** die Liste.
4. Im Dialog **Konfiguration** öffnet die Schaltfläche **Konfiguration
   einrichten** die Auswahl der rclone-Konfigurationsdatei. Sobald sie
   eingerichtet ist, erscheinen vorhandene Einträge auf der Registerkarte
   **Verbindungen**. Der Dialog lässt sich über den Menüeintrag
   **Extras > Konfiguration** erneut öffnen.

Für eine Neuinstallation ist ein leerer Installationsordner erforderlich.
Das Installationsprogramm schlägt `%LOCALAPPDATA%\Programs\btClone` vor.
Bei einem Update wird btClone zuerst mit dem Menübefehl **Datei >
Anwendung beenden** geschlossen. Anschließend kann die neue
Installationsdatei für denselben Ordner ausgeführt werden.

Die Registerkarte **Übersicht** zeigt den Status von rclone, WinFsp und der
Konfiguration. Der Menüeintrag **Hilfe > Benutzerhandbuch anzeigen** (`F1`)
öffnet das Handbuch auch offline im Standardbrowser.
Unter **Hilfe > Über btClone** finden Sie die Versionsnummer, den Namen
des Entwicklers sowie Angaben zu Copyright und Lizenz.

## Konfiguration verwalten

### Datei auswählen und wechseln

Die rclone-Konfigurationsdatei enthält die Verbindungen und kann
Zugangsdaten, Anmeldetokens und Crypt-Schlüssel enthalten. Der Menüeintrag
**Extras > Konfiguration** öffnet einen Dialog mit dem aktiven Pfad und
dem Dateischutz.

| Auswahl | Verwendung |
| --- | --- |
| **rclone-Standarddatei verwenden** | rclone ermittelt den Standardpfad. Fehlt die Datei bei der Einrichtung, kann dort eine neue angelegt werden. |
| **Vorhandene Datei auswählen** | btClone verwendet die Datei an ihrem bisherigen Speicherort. |
| **Neue Datei erstellen** | Beim Anlegen der Konfiguration lassen sich Speicherort und Dateischutz auswählen. |
| **Datei als private Kopie importieren** | btClone übernimmt die Verbindungen in eine separate Konfigurationsdatei und verwendet anschließend diese Kopie. |

Eine vorhandene Datei eignet sich zur direkten Verwendung in btClone,
rclone und anderen Anwendungen. rclone schreibt Änderungen und erneuerte
Anmeldetokens in die gemeinsame Datei. btClone liest sie beim Start und für
neue Vorgänge ein. Nach externen Änderungen lässt sich die Anzeige mit
der Schaltfläche **Neu laden** im Dialog **Konfiguration** oder mit `F5`
auf der Registerkarte **Verbindungen** aktualisieren.

Wenn rclone eine Datei beim Speichern ersetzt, kann die neue Datei die
Zugriffsrechte des Verzeichnisses übernehmen. Diese Rechte sollten besonders
bei einer unverschlüsselten Konfiguration geprüft werden.

Über die Schaltfläche **Datei wechseln** lässt sich eine andere Datei
auswählen, sobald laufende Einbindungen und Übertragungen beendet sind.
Gespeicherte Einbindungs- und Übertragungsprofile bleiben ihrer
ursprünglichen Konfiguration zugeordnet. Mit einem Wechsel zurück zu
dieser Konfiguration stehen sie wieder zur Verfügung. Soll ein Profil
bewusst mit anderen Verbindungen genutzt werden, lassen sich die
Verbindungen beim Bearbeiten des Profils neu auswählen.

### Passwort, Verschlüsselung und Sicherungen

Bei der ersten Übernahme einer verschlüsselten Datei ist das vorhandene
**Konfigurationspasswort** erforderlich. btClone prüft es und hinterlegt es
für das aktuelle Windows-Konto in der Windows-Anmeldeinformationsverwaltung.
Das Passwort sollte separat aufbewahrt werden, etwa für den Wechsel zu einem
anderen Windows-Konto oder Computer. Unverschlüsselte Dateien lassen sich
ohne Passwort verwenden.

Im Dialog **Konfiguration** öffnet die Schaltfläche **Verschlüsselung**
die Optionen für den Dateischutz. Dort lässt sich die Datei
verschlüsseln, das Passwort
ändern oder die Verschlüsselung entfernen. Damit aktive Einbindungen
sicher ausgehängt werden können, müssen vorher die darauf geöffneten
Dateien geschlossen und laufende Übertragungen beendet sein. btClone
sichert die Konfiguration mit ihrem bisherigen Schutz. Auch bereits
vorhandene Kopien und Sicherungen behalten ihren bisherigen Schutz. Die
Konfigurationsverschlüsselung schützt die Verbindungsdaten in der Datei.
Für die Dateien am Speicherort steht eine
[Crypt-Verbindung](#dateien-mit-crypt-verschlüsseln) zur Verfügung.

Die Schaltfläche **Sicherungen** im Dialog **Konfiguration** öffnet die
Verwaltung der Sicherungen. Dort lässt sich die aktive Konfiguration
sichern, als Kopie exportieren oder aus einer Sicherung wiederherstellen.
Der Export enthält die rclone-Konfiguration mit ihrem aktuellen
Dateischutz. Einbindungs- und Übertragungsprofile sowie Zeitpläne werden
separat in btClone verwaltet. Beim Wiederherstellen setzt btClone
Verbindungsdefinitionen und Zugangsdaten auf den Stand der Sicherung
zurück. Daher ist es sinnvoll, vor der Bestätigung Datum und Pfad der
Sicherung zu kontrollieren. btClone sichert eine noch funktionsfähige Datei
vor dem Ersetzen. Für eine ältere verschlüsselte Sicherung kann das
damalige Passwort nötig sein.

## Verbindungen einrichten und verwalten

In der rclone-Dokumentation heißt eine Verbindung *Remote*.

1. Der Menüeintrag **Datei > Neu > Verbindung** (`Strg+N`) öffnet den
   Assistenten. Nach Eingabe eines eindeutigen Namens führt die Schaltfläche
   **Weiter** zur Auswahl des Anbieters oder Verbindungstyps.
2. Die Suche findet Anbieter und Verbindungstypen nach Namen oder
   rclone-Kürzel. Je nach Auswahl zeigt der Assistent die passenden
   Eingabefelder an. Das Kontrollkästchen **Erweiterte Einstellungen
   anzeigen** blendet zusätzliche Optionen ein. Die Originalhilfe des
   Anbieters kann auf Englisch erscheinen.
3. Sobald die Einstellungen vollständig sind, startet ein Klick auf
   **Weiter** die Einrichtung. Je nach Dienst folgen Fragen des
   Anbieters oder eine Anmeldung im Browser. Vor der Bestätigung der
   Anmeldung sollte das ausgewählte Konto geprüft werden. Weil rclone
   die Definition schon während der Einrichtung schreiben kann, ist nach
   einem Fehler oder Abbruch möglicherweise bereits ein Eintrag auf der
   Registerkarte **Verbindungen** vorhanden. Er lässt sich dort bearbeiten
   oder entfernen.
4. Über den Kontextmenüeintrag **Testen** lässt sich prüfen, ob btClone
   ein Verzeichnis auflisten kann. Auch ein leeres Verzeichnis kann den
   Test bestehen. Unter **Details** stehen das letzte Ergebnis und die
   gespeicherten Werte, die der Bearbeitungsdialog offen anzeigt.

Der Befehl **Bearbeiten** (`Strg+E`) öffnet die Einstellungen der
Verbindung. Je nach Verbindung lässt sich die Anmeldung über den
Kontextmenüeintrag **Erneut autorisieren** erneuern. Einbindungen
übernehmen geänderte Verbindungseinstellungen beim nächsten Start. Für
eine laufende Einbindung steht der Kontextmenübefehl **Erneut einbinden**
zur Verfügung.

Vor dem Umbenennen oder Entfernen zeigt der Kontextmenübefehl **Abhängige
Verbindungen**, welche anderen Verbindungen auf den bisherigen Namen
verweisen. Solche Verweise, etwa in einer darauf aufbauenden
Crypt-Verbindung, müssen anschließend angepasst werden. Gespeicherte
Profile folgen einer Umbenennung in btClone. Wird eine Verbindung entfernt,
benötigen betroffene Profile eine andere Verbindung. Der Befehl
**Entfernen** löscht die Verbindungsdefinition aus der Konfigurationsdatei.
Die Dateien am Speicherort bleiben erhalten.

### Hinweise zu SFTP, WebDAV und FTP

- **SFTP** – Meldet der Test einen unbekannten oder geänderten
  Hostschlüssel, kann btClone über den Kontextmenüeintrag
  **SSH-Hostschlüssel vertrauen** dessen Fingerabdruck anzeigen. Vor dem
  Speichern ist es wichtig, Server, Port und Fingerabdruck über einen
  unabhängigen, vertrauenswürdigen Weg mit den Angaben des Serverbetreibers
  abzugleichen. Das Speichern ersetzt die bisherige
  Hostschlüssel-Einstellung der Verbindung. Ein erneuter Test prüft die
  Verbindung mit der neuen Einstellung.
- **WebDAV** – Für Server außerhalb des eigenen Rechners ist eine
  HTTPS-Adresse erforderlich. Bleibt das geschützte Feld `headers` beim
  Bearbeiten leer, verwendet btClone die bereits gespeicherten
  HTTP-Header.
- **FTP** – Wenn der Server TLS unterstützt, kann die Verschlüsselung in
  den Verbindungseinstellungen aktiviert werden. Ohne TLS überträgt FTP
  auch Zugangsdaten unverschlüsselt.

### Verzeichnis einer Verbindung auswählen

Bei der Einrichtung einer Einbindung oder einer Übertragung lässt sich
der Pfad direkt eingeben oder über die Schaltfläche beim jeweiligen
Pfadfeld auswählen. Das gilt auch für die Sicherungsordner früherer
Dateiversionen. Die Verbindung muss dafür nicht im Explorer eingebunden
sein.

Soll eine Übertragung beispielsweise im Ordner `Rechnungen/2026` auf
einem Cloudspeicher ankommen, öffnet die Schaltfläche **Zielordner
wählen...** die Verzeichnisauswahl für die gewählte Verbindung. Ist
bereits ein Pfad eingetragen, öffnet btClone dieses Verzeichnis.
Andernfalls beginnt die Auswahl im Stammverzeichnis.

Lässt sich ein eingegebener Pfad nicht öffnen, bleibt er im Feld
**Aktuelles Verzeichnis** stehen. Korrigieren Sie den Pfad und drücken
Sie erneut die Eingabetaste. Die Liste zeigt weiterhin die Unterordner
des zuletzt geöffneten Verzeichnisses. Solange der Pfad davon abweicht,
können Sie keinen Ordner auswählen oder anlegen.

In der Liste **Verzeichnisse** öffnet die Eingabetaste den
markierten Ordner, im Beispiel zuerst **Rechnungen** und dann **2026**.
Die Schaltfläche **Aktuelles Verzeichnis auswählen** (`Strg+Eingabe`)
übernimmt den geöffneten Ordner. Das ist auch möglich, wenn die Liste
leer ist. Der Ordner kann trotzdem Dateien enthalten, da die Liste
nur Verzeichnisse anzeigt.

Um einen markierten Ordner direkt zu übernehmen, steht im Kontextmenü
der Liste der Eintrag **Dieses Verzeichnis auswählen** zur Verfügung.
Mit `Escape` bleibt der bisherige Eintrag im Pfadfeld erhalten.

| Tastenkombination | Funktion |
| --- | --- |
| `Rücktaste` in der Liste oder `Alt+Pfeil nach oben` | Das übergeordnete Verzeichnis öffnen. Der soeben verlassene Ordner ist wieder markiert. |
| `Alt+Pfeil nach links` oder `Alt+Pfeil nach rechts` | In den bereits besuchten Verzeichnissen zurück- oder vorwärtsgehen. |
| `Strg+Pos1` | Zum Stammverzeichnis wechseln. |
| `Alt+A` | Ins Feld **Aktuelles Verzeichnis** wechseln. Die Eingabetaste öffnet den eingegebenen Pfad. |
| `Alt+V` | Zur Liste **Verzeichnisse** wechseln. |
| `Alt+F` oder `Strg+F` | Die Liste nach einem Teil des Ordnernamens filtern. Die Eingabetaste führt zurück zur Liste. |
| `Alt+K` oder `F5` | Das Verzeichnis erneut vom Speicherort einlesen. |

Beim Zurückgehen kann btClone eine bis zu einer Minute alte Liste
anzeigen. Fehlt etwa ein Ordner, der inzwischen auf einem anderen
Gerät angelegt wurde, lässt sich die Liste über die Schaltfläche
**Aktualisieren** neu einlesen. Dauert das Laden zu lange, lässt es
sich über die Schaltfläche **Laden abbrechen** beenden.

Erkennt btClone während der Auswahl eine Änderung an der Verbindung
oder an einer zugrunde liegenden Verbindung, schließt sich die
Verzeichnisauswahl nach einem Hinweis. Der bisherige Eintrag im Pfadfeld
bleibt erhalten. Das kann auch vorkommen, wenn der Anbieter die
Zugangsdaten erneuert. Laden Sie die Verbindungen mit `F5` auf der
Registerkarte **Verbindungen** neu und öffnen Sie die Verzeichnisauswahl
erneut.

Unterstützt der Speicherort leere Ordner, lässt sich über die
Schaltfläche **Neuer Ordner...** (`Strg+Umschalt+N`) im geöffneten
Verzeichnis ein Ordner anlegen. Nach dem Anlegen ist er in der Liste
markiert. **Der neue Ordner bleibt am Speicherort erhalten**, auch wenn
die Verzeichnisauswahl oder die Bearbeitung des Profils anschließend
abgebrochen wird.

### Dateien mit Crypt verschlüsseln

Eine **Crypt**-Verbindung benötigt einen zugrunde liegenden Speicherort,
am besten einen eigenen, leeren Ordner. Nach der Wahl der zugrunde
liegenden Verbindung lässt sich dieser über die Schaltfläche
**Zugrunde liegenden Ordner wählen...** auswählen. rclone verschlüsselt Dateien
beim Schreiben über die Crypt-Verbindung. Bereits im Ordner vorhandene
Dateien behalten ihr bisheriges Format. Die verschlüsselten Dateien
lassen sich über die Crypt-Verbindung lesen. Dafür werden das Passwort
und ein gegebenenfalls gesetztes zweites Passwort benötigt. Beide sollten
sicher aufbewahrt werden.

## Speicherorte im Explorer einbinden

### Profil anlegen und einhängen

1. Über den Menübefehl **Datei > Neu > Einbindung** (`Strg+M`) lassen
   sich ein Name für das Profil und die gewünschte Verbindung festlegen.
   Über die Schaltfläche **Verbindungsverzeichnis wählen...** lässt sich
   ein [Verzeichnis auswählen](#verzeichnis-einer-verbindung-auswählen).
   Bleibt das Feld **Verbindungsverzeichnis** leer, wird das
   Stammverzeichnis der Verbindung eingebunden.
2. Das Profil bestimmt auch, wo die Einbindung in Windows erscheint. Ein
   freier **Laufwerksbuchstabe** kann direkt gewählt oder automatisch
   zugewiesen werden. Für Laufwerke stehen die Modi **Festplatte** und
   **Netzlaufwerk** zur Auswahl. Ein **Ordnerziel** benötigt einen
   vorhandenen übergeordneten Ordner auf einem lokalen NTFS-Laufwerk und
   einen Namen für den neu anzulegenden Ordner. Wenn Windows das Ordnerziel
   blockiert, kann ein Laufwerksbuchstabe gewählt werden.
3. Das gespeicherte Profil erscheint auf der Registerkarte **Einbindungen**.
   Der Kontextmenübefehl **Einhängen** startet die Einbindung für das
   ausgewählte Profil. Sobald der Status **Eingebunden** erscheint, lässt
   sich der Speicherort über den Eintrag **Im Explorer öffnen** aufrufen.

Ein ausgehängtes Profil lässt sich mit dem Kontextmenübefehl **Bearbeiten**
(`Strg+E` in der Einbindungsliste) ändern, sobald die Aktion verfügbar ist.

Kann btClone das Profil nicht speichern, bleibt der Dialog mit allen
Eingaben geöffnet. Nach dem Schließen der Fehlermeldung lassen sich die
Angaben korrigieren und mit **OK** erneut speichern. **Abbrechen** verwirft
die ungespeicherten Änderungen.

Das Kontrollkästchen **Automatisch einhängen, wenn btClone mit Windows
startet** richtet die Einbindung für die Windows-Anmeldung ein. Dazu muss
auch der automatische Start im Installationsprogramm aktiviert sein.
Dieser lässt sich durch erneutes Ausführen des Installationsprogramms
nachträglich einschalten.

Mit dem Kontextmenübefehl **Duplizieren...** (`Strg+D`) lässt sich ein
vorhandenes Profil als Vorlage verwenden, auch wenn es gerade eingehängt
ist. Der vorgeschlagene Profilname ist bereits markiert. Bis zum Speichern
mit **OK** lassen sich alle Einstellungen der Kopie ändern.

Die Kopie übernimmt auch die Einstellungen für die Windows-Anmeldung und
die automatische Wiederherstellung. War **Automatischer Laufwerksbuchstabe**
gewählt, erhält die Kopie beim Einhängen ebenfalls einen freien Buchstaben.
Bei einem fest gewählten Buchstaben schlägt btClone nach Möglichkeit einen
anderen freien vor. Bei einem Ordnerziel bleibt der übergeordnete Ordner
erhalten und btClone schlägt einen neuen Ordnernamen vor. Wenn Sie den
übergeordneten Ordner ändern, prüft btClone, ob ein anderes Profil dort
bereits denselben Ordnernamen verwendet. In diesem Fall ergänzt btClone
den Vorschlag um eine Nummer. Ein selbst eingegebener Ordnername bleibt
erhalten. Jede Einbindung verwendet einen eigenen Cache.

### Cache und Uploads verstehen

Der VFS-Cache speichert Daten einer Einbindung lokal. Noch ausstehende
Schreibvorgänge können im Cache liegen, obwohl eine Datei im Explorer bereits
sichtbar ist. Für neue Profile gilt die Voreinstellung **Allgemeine
Verwendung**. Damit puffert rclone Lese- und Schreibzugriffe. Der Modus
**Konservativ** puffert Schreibzugriffe, während die Voreinstellung
**Schreibgeschützt** sie sperrt. Die Auswahl **Kein Cache (nicht empfohlen)**
steht zur Verfügung, wenn die rclone-Standardwerte den Cache ausschalten.
Gespeicherte Profile behalten ihre eingestellten Werte.

Die erweiterten Einstellungen erlauben unter anderem die Wahl eines
Cacheordners und einer maximalen Größe. Die Auswahl einer Voreinstellung
setzt auch die übrigen Cache-Einstellungen auf die zugehörigen Werte.
Offene Dateien und ausstehende Uploads können die eingestellte Größe
vorübergehend überschreiten. Am Cache-Speicherort ist deshalb ausreichend
freier Speicherplatz wichtig.

- Die Spalte **Schreibvorgänge** zeigt ausstehende, laufende und
  fehlgeschlagene Uploads. Frühere Fehler können nach einem erfolgreichen
  erneuten Upload sichtbar bleiben.
- Die Anzeige **Uploadfortschritt** berücksichtigt die Größe der wartenden,
  laufenden und in diesem Zeitraum abgeschlossenen Uploads. Der Prozentwert
  kann sinken, wenn Dateien hinzukommen. Fehlen verlässliche Größenangaben,
  kann der Prozentwert unbekannt sein, obwohl eine Uploadgeschwindigkeit
  angezeigt wird.
- Im Dialog **Einbindungsdetails** steht der zuletzt ermittelte Zustand.
  Der Menüeintrag **VFS-Warteschlange und Fähigkeiten** öffnet die Ansicht
  der einzelnen wartenden Dateien, sofern rclone die Warteschlange
  bereitstellt.

Wenn sich Dateien am Speicherort geändert haben und im Explorer noch fehlen,
liest der Befehl **Stammverzeichnis aktualisieren** das Stammverzeichnis
neu ein. Der Kontextmenüeintrag **Verzeichnis-Metadaten verwerfen** entfernt
gespeicherte Verzeichnislisten. Dafür müssen Programme, die die Einbindung
verwenden, geschlossen und die Schreibvorgänge abgeschlossen sein.
Zwischengespeicherte Dateiinhalte bleiben erhalten.

### Aushängen und wiederherstellen

1. Vor dem Aushängen sollten alle Änderungen gespeichert sein. Auch
   Dateien und Programme, die auf die Einbindung zugreifen, sollten
   geschlossen sein. Der Kontextmenübefehl **Aushängen** öffnet dann eine
   Abfrage zur Bestätigung.
2. Läuft noch ein Upload, muss er abgeschlossen sein, bevor das Aushängen
   erneut versucht werden kann. Den Zustand zeigt der Dialog
   **Einbindungsdetails**. Der Menüeintrag **Aushängen abbrechen** steht
   zur Verfügung, solange btClone noch keine Stoppanforderung gesendet hat.
3. Nach dem sicheren Aushängen einer beschreibbaren Einbindung mit
   VFS-Cache prüft btClone, ob noch während des Aushängens Schreibvorgänge
   im Cache angekommen sind. Bei ausstehenden Schreibvorgängen oder
   unklarem Prüfergebnis bleibt der Cache zur Wiederherstellung verfügbar.
   Der Status lautet **Ausgehängt (Fortsetzen)**.

Die Befehle **Einhängen** und **Erneut einbinden** verwenden den
vorhandenen Cache und die aktuelle Konfiguration. Das gilt auch für das
Einhängen bei der Anmeldung. rclone kann ausstehende Uploads fortsetzen
und neuere Dateien überschreiben. Wurde der Speicherort der Verbindung
geändert, können diese Uploads am neuen Ziel landen. Deshalb ist es
wichtig, vor dem Fortsetzen einer unterbrochenen Einbindung den Zielort
zu prüfen.

Ist das Kontrollkästchen **Automatische Wiederherstellung** im Profil
aktiviert, kann btClone eine unterbrochene Einbindung erneut starten.
Bei einer Störung öffnet der Kontextmenüeintrag **Problem beheben** einen
Dialog mit weiteren Aktionen. Die Schaltfläche **Status prüfen** ruft
den aktuellen Zustand ab. Über die Schaltfläche **Erneut prüfen und
Versuche zurücksetzen** startet bei einem weiterlaufenden Prozess eine
neue Prüfung. Dabei pausiert die automatische Wiederherstellung für diese
Einbindung. Der Kontextmenüeintrag **Automatische Wiederherstellung
aktivieren** schaltet sie bei Bedarf wieder ein.

Liefert rclone bei einer laufenden Einbindung keine verwertbare Antwort
auf eine Statusabfrage, zeigt btClone die Störung sofort im Status der
Einbindung und auf der Registerkarte **Aktivitäten** an. Erst wenn eine
weitere Abfrage nach mindestens zehn Sekunden immer noch fehlschlägt,
kann eine Windows-Benachrichtigung erscheinen. Kurze Aussetzer
verbrauchen keinen Versuch der automatischen Wiederherstellung.

Der Befehl **Stoppen erzwingen** beendet rclone für die ausgewählte
Einbindung. Auch mit erhaltenem Cache können offene und noch nicht
hochgeladene Änderungen verloren gehen. Der Befehl eignet sich daher nur,
wenn der mögliche Datenverlust vertretbar ist.

Der Kontextmenüeintrag **Cache löschen** entfernt bei einem
ausgehängten Profil dessen bekannte lokale Cache-Dateien einschließlich
noch nicht hochgeladener Änderungen. Bei einem Profil mit
Wiederherstellungseintrag lässt sich über den Kontextmenüeintrag
**Problem beheben** auch die Schaltfläche **Profil zwangsweise entfernen**
erreichen. Diese entfernt zusätzlich das Profil selbst. Beide Aktionen
lassen die Dateien am Speicherort bestehen. Ist die Bereinigung
unterbrochen, kann sie erneut versucht werden, sobald Programme
geschlossen sind, die den Cache verwenden. Nach Beginn der
Bereinigung ist die Wiederaufnahme gesperrt.

## Dateien übertragen

### Quelle, Ziel und Übertragungsart festlegen

Für wiederkehrende Aufgaben steht der Menübefehl **Datei > Neu >
Übertragungsprofil** (`Strg+T`) zur Verfügung. Für einmalige Aufgaben gibt
es [temporäre Übertragungen](#temporäre-übertragungen).

Quelle und Ziel können jeweils ein lokaler Ordner oder ein Verzeichnis
einer Verbindung sein. Die Schaltflächen **Quellordner wählen...** und
**Zielordner wählen...** öffnen je nach Speicherort die Ordnerauswahl
von Windows oder die [Verzeichnisauswahl der Verbindung](#verzeichnis-einer-verbindung-auswählen).
Verzeichnisse einer Verbindung werden relativ zum
Stammverzeichnis angegeben, etwa `Rechnungen/2026`. Ein leeres Feld steht
für das Stammverzeichnis. rclone überträgt den **Inhalt** des Quellordners.
Liegt `Abrechnung.pdf` in `Rechnungen/2026` und lautet das Ziel `Archiv`,
landet die Datei in `Archiv/Abrechnung.pdf`.

| Übertragungsart | Wirkung |
| --- | --- |
| **Kopieren** | Überträgt fehlende und geänderte Dateien. Gleichnamige Zieldateien können überschrieben werden. Zusätzliche Zieldateien bleiben erhalten. |
| **Verschieben** | Entfernt die Quelldateien nach erfolgreicher Übertragung. Auch Quelldateien, die bereits identisch am Ziel liegen, werden entfernt. |
| **Einseitig synchronisieren** | Gleicht das Ziel an die Quelle an. Dateien, die nur am Ziel vorhanden sind, können gelöscht werden. |
| **Bisync** | Gleicht Änderungen in beide Richtungen ab. Löschungen können sich auf die jeweils andere Seite auswirken. |

Das Kontrollkästchen **Erweiterte Einstellungen anzeigen** blendet
unter anderem die Felder für Ein- und Ausschlussmuster in rclone-Syntax
ein. Pro Zeile ist ein Muster möglich. Ausschlüsse haben Vorrang. Mit
Einschlussmustern berücksichtigt rclone nur passende Dateien, die von
keinem Ausschluss erfasst werden.

In den erweiterten Einstellungen lassen sich auch die Bandbreite und die
Anzahl gleichzeitiger Übertragungen und Prüfungen festlegen. Beim Kopieren,
Verschieben und einseitigen Synchronisieren können Dateien anhand ihrer
Prüfsummen verglichen werden. Unterstützen Quelle und Ziel kein gemeinsames
Prüfsummenverfahren, vergleicht rclone bei dieser Einstellung die Dateigröße.

Für frühere Dateiversionen lässt sich ein separater Sicherungsordner angeben.
Bei Kopieren, Verschieben und einseitiger Synchronisierung muss er auf dem
Dateisystem des Ziels liegen. Bei Bisync gibt es je Seite einen
Sicherungsordner auf dem jeweiligen Dateisystem. Die Sicherungsordner
müssen von Quelle, Ziel und voneinander getrennt sein. Ein leeres
Sicherungsverzeichnis schaltet die Versionssicherung für die betreffende
Seite aus. Bei einer Verbindung kennzeichnet `/` im Sicherungsfeld
das ausdrücklich ausgewählte Stammverzeichnis.

Beim einseitigen Synchronisieren lässt sich die Anzahl der Löschungen am
Ziel begrenzen. `0` blockiert Löschungen, `-1` hebt die Mengenbegrenzung auf.
Bisync verwendet eine eigene prozentuale Löschgrenze je Seite. Ein leeres
Feld übernimmt die Vorgabe der ausgewählten rclone-Version.

Auf der Registerkarte **Übertragungsprofile** lassen sich die Einstellungen
des ausgewählten Profils mit dem Kontextmenübefehl **Bearbeiten** (`Strg+E`)
ändern. Soll das Profil hingegen dupliziert werden, steht im selben Menü
der Befehl **Duplizieren...** (`Strg+D`) zur Verfügung.

Der Dialog zeigt einen Namensvorschlag und die Einstellungen des ursprünglichen
Profils. Für die Kopie lässt sich beispielsweise ein anderer Quellordner
wählen, während die Filter unverändert bleiben. Die Schaltfläche **OK**
speichert die Kopie, ohne eine Übertragung zu starten. Das ursprüngliche
Profil bleibt unverändert.

Übernimmt das ursprüngliche Profil einen Grenzwert von rclone, gilt das
auch für die Kopie. Wer zum Beispiel nur den Zielordner ändert, verwendet
weiterhin die Vorgabe von rclone für die Anzahl gleichzeitiger
Dateiübertragungen. Erst eine Änderung dieser Zahl legt sie für die Kopie fest.

Ein vorhandener Zeitplan wird für die Kopie übernommen und ist zunächst
deaktiviert. Er lässt sich über den Kontextmenübefehl **Zeitplan...**
prüfen und aktivieren. Die Kopie hat einen eigenen Übertragungsverlauf.
Ein kopiertes Bisync-Profil muss vor dem ersten regulären Lauf separat
initialisiert werden.

### Vorschau, Ausführung und Ergebnis

Wählen Sie auf der Registerkarte **Übertragungsprofile** ein gespeichertes
Profil aus. Mit **Direkt ausführen** im Kontextmenü oder `Strg+Enter`
starten Sie die Übertragung ohne weitere Rückfrage. Ist kein Platz frei
oder besteht ein Konflikt mit einer laufenden Übertragung, können Sie den
Auftrag mit **Zur Warteschlange hinzufügen** oder `Umschalt+Enter` einreihen.

Wenn Sie die erwarteten Änderungen zuerst prüfen möchten, wählen Sie im
Kontextmenü **Vorschau anzeigen** oder drücken Sie `Strg+Umschalt+Enter`.
Der Probelauf überträgt keine Dateien.

1. Die Registerkarte **Zusammenfassung** zeigt die gewählten Ordner und
   die Übertragungsart. Dort lässt sich vor dem Start prüfen, ob der Lauf
   wie beabsichtigt eingerichtet ist.
2. Auf der Registerkarte **Geplante Änderungen** steht, welche Dateien
   voraussichtlich angelegt, überschrieben oder entfernt werden. Mit
   `Strg+F` lässt sich dort nach Dateiname oder Pfad suchen. Für Bisync
   steht die Registerkarte **Testlaufbericht** zur Verfügung. Bei der
   Prüfung sind beide Verzeichnisse zu berücksichtigen.
3. Mit der Schaltfläche **Vorschau aktualisieren** wiederholen Sie den
   Probelauf. Das empfiehlt sich, wenn sich Dateien oder Verbindungen
   geändert haben. Ist die Vorschau älter als fünf Minuten, bietet
   btClone Ihnen die Aktualisierung vor dem Start oder Einreihen an.
4. Wählen Sie **Direkt ausführen**, um die Übertragung sofort zu starten,
   oder **Zur Warteschlange hinzufügen**, um den Auftrag einzureihen.
   Mit **Abbrechen** schließen Sie die Vorschau ohne Auftrag.

Übertragungen können gleichzeitig mit Einbindungen laufen. Parallele
Änderungen an denselben Dateien sollten vermieden werden, insbesondere
wenn Uploads aus einer Einbindung noch ausstehen. Einbindungs-Caches und
übergeordnete Ordner, die einen solchen Cache enthalten, lassen sich als
lokale Übertragungsverzeichnisse nicht verwenden.

Die Registerkarte **Übertragungsprofile** zeigt den Fortschritt
gespeicherter Profile. Bei unbekannter Gesamtgröße bleibt der
Fortschrittsbalken ohne Prozentangabe. Wählen Sie im Kontextmenü
**Übertragung abbrechen**. btClone fragt, ob Sie die angezeigte Übertragung
wirklich abbrechen möchten. **Nein** ist vorausgewählt. Erst mit **Ja**
fordern Sie den Abbruch an. Bereits ausgeführte Dateiänderungen bleiben
bestehen. Prüfen Sie deshalb vor einem erneuten Start die Dateien in
Quelle und Ziel.

Auf der Registerkarte **Übertragungsverlauf** öffnet die Schaltfläche
**Laufdetails** die Angaben zum gewählten Eintrag. Dort erscheinen auch
fehlgeschlagene Läufe. btClone behält die neuesten 200 Einträge und
zusätzlich den letzten Eintrag jedes gespeicherten Profils. Mit den
Schaltflächen **Ältere Läufe** und **Neueste Läufe** lassen sich frühere
Einträge anzeigen oder die erste Seite erneut aufrufen.

### Temporäre Übertragungen

Der Menübefehl **Datei > Neu > Temporäre Übertragung...**
(`Strg+Umschalt+T`) öffnet die Einstellungen für einen einmaligen Lauf.
Dort lassen sich Quelle und Ziel sowie **Kopieren**, **Verschieben** oder
**Einseitig synchronisieren** auswählen. Auch die erweiterten Einstellungen
wie Filter und Bandbreitenbegrenzung stehen zur Verfügung. Für Bisync ist
ein gespeichertes Übertragungsprofil erforderlich.

Standardmäßig startet **OK** einen Probelauf. In der Vorschau lassen sich
**Zusammenfassung** und **Geplante Änderungen** prüfen. **Vorschau
aktualisieren** wiederholt den Probelauf mit denselben Einstellungen.
Mit **Direkt ausführen** beginnt der Lauf sofort. Alternativ lässt
er sich nach der Prüfung mit **Zur Warteschlange hinzufügen** für die
automatische Ausführung freigeben.

Nach dem Start erscheint in einem eigenen Bereich (getrennt von  den Registerkarten und deren Bedienelementen) der Bereich
**Temporäre Übertragung**. Er zeigt bereits die Vorbereitung an und
bleibt beim Wechsel der Registerkarte sichtbar. Während des Laufs zeigt
der Fortschrittsbalken den Anteil der übertragenen Daten an, sobald
rclone eine nutzbare Gesamtgröße meldet. Bis dahin bewegt sich der Balken,
ohne einen bestimmten Fortschritt anzuzeigen.

Mit `Alt+M` gelangt der Fokus in die Messwertliste. Die Spalte **Angabe**
enthält die Bezeichnung, die Spalte **Wert** den jeweils aktuellen Wert.
Mit den Pfeiltasten lässt sich zwischen den Zeilen wechseln. Die Werte
werden auch in der ausgewählten Zeile aktualisiert. Auswahl und
Tastaturfokus bleiben dabei erhalten.

| Angabe | Bedeutung |
| --- | --- |
| **Status** | Übertragungsart und aktueller Zustand, von der Vorbereitung bis zum Ergebnis. Auch bei 100 Prozent kann der Lauf noch aktiv sein. |
| **Übertragen** | Bereits übertragene Datenmenge, bei bekannter Gesamtgröße zusammen mit dem Gesamtwert. |
| **Fortschritt** | Prozentualer Anteil der übertragenen Datenmenge. Fehlen die nötigen Messwerte, steht hier **Unbekannt**. |
| **Geschwindigkeit** | Von rclone gemeldete Datenmenge pro Sekunde, sofern verfügbar. |
| **Restzeit** | Von rclone geschätzte Zeit bis zum Ende, sofern verfügbar. |

Über **Laufdetails** lassen sich die Angaben zum angezeigten Lauf direkt
öffnen, sobald er begonnen hat. Um den Abbruch anzufordern, wählen Sie
die Schaltfläche **Übertragung abbrechen** und bestätigen Sie mit **Ja**.
Der Status zeigt den angeforderten Abbruch an, bis der Prozess
beendet ist. Bereits ausgeführte Dateiänderungen bleiben bestehen. Vor
einem erneuten Start empfiehlt sich ein Blick auf Quelle und Ziel.

Sobald der Lauf beendet ist, zeigt der Bereich das Ergebnis an. Mit
**Bereich ausblenden** lässt er sich dann schließen. Die Angaben zum Lauf
sind weiterhin im **Übertragungsverlauf** verfügbar. Für den Lauf wird
kein Übertragungsprofil gespeichert.

### Übertragungen in die Warteschlange stellen

Die Registerkarte **Warteschlange** zeigt alle laufenden Übertragungen,
auch wenn Sie sie direkt gestartet haben. In der Spalte **Auslöser**
sehen Sie, ob Sie ein Profil direkt gestartet oder manuell eingereiht
haben. Bei geplanten Aufträgen steht dort der Auslöser des Zeitplans.
Temporäre Übertragungen sind ebenfalls gekennzeichnet.

Markieren Sie auf der Registerkarte **Übertragungsprofile** ein oder
mehrere Profile und wählen Sie im Kontextmenü **Zur Warteschlange hinzufügen**
oder drücken Sie `Umschalt+Enter`. btClone reiht die Aufträge ohne Rückfrage
in der Reihenfolge der Liste ein. Ist ein Platz frei und besteht kein
Konflikt mit einer laufenden Übertragung, kann ein Auftrag sofort starten.
Mit der Eingabetaste allein öffnen Sie die Profildetails.

Bei angehaltener Warteschlange warten auch neu eingereihte Aufträge,
bis Sie die Warteschlange fortsetzen. Mit **Direkt ausführen** oder
`Strg+Enter` können Sie ein einzelnes Profil auch während der Pause starten,
wenn ein Platz frei ist und kein Konflikt besteht. Die Warteschlange
bleibt angehalten. Haben Sie dasselbe Profil bereits eingereiht, bleibt
dieser Auftrag erhalten und kann nach dem Fortsetzen erneut laufen.

Jeder manuell eingereihte Auftrag behält die gewählten Verzeichnisse und
Einstellungen, auch wenn Sie das Profil später ändern oder löschen. Beim
Start verwendet rclone die aktuellen Dateien und Verbindungseinstellungen.
Das Ergebnis kann daher von einer früheren Vorschau abweichen. Je nach
Übertragungsart können Dateien überschrieben, verschoben oder gelöscht werden.

Auf der Registerkarte **Übertragungsprofile** zeigt die Spalte **Vorgang**
immer den aktuell im Profil gespeicherten Vorgang. Haben Sie zum Beispiel
nach dem Einreihen von **Einseitig synchronisieren** auf **Kopieren**
umgestellt, steht in der Spalte **Status** während der Übertragung
**Wird ausgeführt – Einseitig synchronisieren (nur dieser Auftrag)**.
Der Hinweis bleibt auch beim Ergebnis dieses Auftrags sichtbar. Weichen
nur andere Einstellungen ab, etwa das Zielverzeichnis oder die Filter,
weist der Status darauf hin. Im Kontextmenü können Sie unter
**Übertragungsdetails** die Einstellungen des Auftrags nachlesen.

Für eine temporäre Übertragung können Sie im Einstellungsdialog das
Kontrollkästchen **Zur späteren Prüfung in der Warteschlange speichern**
aktivieren. Während einer laufenden Übertragung ist diese Option bereits
vorgegeben. Sobald keine Übertragung mehr läuft, wählen Sie im Kontextmenü
des Entwurfs **Prüfen und einreihen**. Erst wenn Sie nach dem Probelauf
**Für die Warteschlange freigeben** wählen, darf der Auftrag starten.

Sie können bis zu 128 Aufträge manuell einreihen. Direkt gestartete
Übertragungen und fällige Aufträge aus Zeitplänen zählen dabei nicht mit.
Mit der Eingabetaste öffnen Sie die Details zum ausgewählten Auftrag.
Das Kontextmenü bietet unter anderem folgende Aktionen an.

| Aktion | Wirkung |
| --- | --- |
| **Nach oben verschieben** und **Nach unten verschieben** | Mit `Alt+Pfeil nach oben` oder `Alt+Pfeil nach unten` verschieben Sie den Auftrag um eine Position. |
| **An den Anfang verschieben** und **An das Ende verschieben** | Mit `Alt+Pos1` oder `Alt+Ende` legen Sie den ersten oder letzten Platz unter den wartenden Aufträgen fest. |
| **Zurückstellen** und **Auftrag freigeben** | btClone überspringt einen zurückgestellten Auftrag, bis Sie ihn wieder freigeben. |
| **Aus Warteschlange entfernen** | `Entf` entfernt den Auftrag. Das Profil und die Dateien bleiben erhalten. |
| **Übertragung abbrechen** | Mit **Ja** bestätigen Sie den Abbruch des ausgewählten Auftrags. Bereits ausgeführte Änderungen bleiben bestehen. |

Standardmäßig führt btClone die Aufträge nacheinander aus. Unter
**Extras > Einstellungen > Übertragungen** können Sie im Auswahlfeld
**Maximale Anzahl gleichzeitiger Aufträge** eine Zahl von 1 bis 8 wählen.
Diese Einstellung gilt auch für Zeitpläne. Wie viele Dateien rclone
innerhalb eines Auftrags gleichzeitig überträgt, legen Sie im Profil fest.

Sie können beispielsweise denselben Dokumentenordner gleichzeitig auf
zwei verschiedene Laufwerke kopieren. Soll ein Auftrag die Dokumente
verschieben, wartet er, bis die Kopien fertig sind. Auch wenn sich
Zielordner überschneiden oder dasselbe Profil bereits läuft, wartet der
betroffene Auftrag. In der Liste sehen Sie, auf welchen Auftrag er wartet.
Unabhängige Aufträge weiter unten können in dieser Zeit starten. Wenn
die genaue Reihenfolge wichtig ist, lassen Sie die Anzahl auf 1.

Wenn Sie eine Union-Verbindung als Quelle verwenden, kann rclone beim
Lesen Dateien in einem mit `:writeback` gekennzeichneten Verzeichnis
speichern. Andere Aufträge, die auf dieses Verzeichnis zugreifen,
müssen deshalb auch beim Kopieren oder Synchronisieren warten.

Jede laufende Übertragung hat eine eigene Zeile mit Fortschritt,
Geschwindigkeit und Restzeit, soweit rclone diese Werte meldet. Um nur
eine Übertragung abzubrechen, wählen Sie in deren Zeile den
Kontextmenübefehl **Übertragung abbrechen**.

Im Eingabefeld **Gesamte Bandbreite in Bytes pro Sekunde (0 = unbegrenzt)**
können Sie die Übertragungsgeschwindigkeit begrenzen. Bei zwei Plätzen
und einem Wert von `10000000` erhält jeder Auftrag höchstens 5 MB/s,
auch wenn gerade nur einer läuft. Eine niedrigere Grenze im Profil gilt
weiterhin. Bei `0` gelten nur die Profileinstellungen. Änderungen an beiden
Einstellungen werden wirksam, sobald alle laufenden Übertragungen beendet
sind. Einbindungen sind davon ausgenommen.

Sobald die Liste auf der Registerkarte **Warteschlange** einen Auftrag
enthält, können Sie mit dem Schalter **Warteschlange anhalten** verhindern,
dass weitere Aufträge starten. Bereits begonnene Übertragungen laufen weiter.
Mit **Warteschlange fortsetzen** geben Sie auch fällige Aufträge aus
Zeitplänen wieder frei. Das ist selbst dann möglich, wenn die Liste inzwischen
leer ist.
Beide Befehle finden Sie auch im Kontextmenü des btClone-Symbols im Infobereich.
Verstreichen während der Pause mehrere Termine desselben Zeitplans, holt
btClone nur einen Lauf nach.

Zurückstellen und Entfernen gelten für manuelle Aufträge. Auch die
Schaltfläche **Warteschlange leeren** entfernt nach Rückfrage nur
ausstehende manuelle Aufträge. Um einen wartenden automatischen Auftrag
zurückzunehmen, deaktivieren Sie den **Zeitplan** im Kontextmenü des
Übertragungsprofils. Eine manuell eingereihte Kopie bleibt erhalten.

Im **Übertragungsverlauf** können Sie einen abgeschlossenen, abgebrochenen
oder fehlgeschlagenen Lauf über **Erneut zur Warteschlange hinzufügen**
wiederholen. Dafür müssen die ursprüngliche Konfiguration und das unveränderte
Profil verfügbar sein. Prüfen Sie nach einem Abbruch oder Fehler vorher
beide Verzeichnisse. Eine temporäre Übertragung wird als neuer Entwurf
eingereiht und muss erneut geprüft und freigegeben werden. Für Probeläufe
und die einmalige Initialisierung von Bisync steht der Befehl nicht zur Verfügung.

Wenn keine weiteren Aufträge ausführbar sind, fasst btClone die Ergebnisse
in der Statusleiste und je nach Benachrichtigungseinstellung auch in einer
Windows-Benachrichtigung zusammen. Nach einem Fehler fährt btClone
normalerweise mit dem nächsten Auftrag fort. Wenn Sie erst den Fehler
prüfen möchten, aktivieren Sie unter **Extras > Einstellungen > Übertragungen**
das Kontrollkästchen **Warteschlange bei einem Fehler anhalten**.
Konnte ein manueller Auftrag etwa wegen einer fehlenden Verbindung nicht
starten, finden Sie den Grund in den **Auftragsdetails**. Nach der Korrektur
können Sie den Auftrag erneut freigeben. Einen wegen eines Fehlers
pausierten Zeitplan müssen Sie im Dialog **Zeitplan** erneut aktivieren.

Kann btClone beim Start eines Auftrags den Status nicht speichern, hält es
die Warteschlange an. Sobald das Speichern wieder möglich ist, können Sie
die übrigen Aufträge mit **Warteschlange fortsetzen** starten. Steht beim
betroffenen Auftrag **Eingriff erforderlich**, prüfen Sie die **Auftragsdetails**.
Um es erneut zu versuchen, wählen Sie im Kontextmenü **Auftrag freigeben**.

Beim Beenden können Sie manuelle Aufträge behalten oder verwerfen.
Nach dem Neustart warten gespeicherte manuelle Aufträge normalerweise auf
**Warteschlange fortsetzen**. Aktivierte Zeitpläne laufen dabei weiter.
Mit **Alle Aufträge anhalten** können Sie auch diese anhalten. Wenn Sie
die Warteschlange selbst angehalten haben, bleibt sie für alle Aufträge
angehalten. Unter **Extras > Einstellungen > Übertragungen** finden Sie das
Kontrollkästchen **Laufende Warteschlange beim Start von btClone automatisch
fortsetzen**. Es gilt nur für eine zuvor aktive Warteschlange.
Bei einem unterbrochenen manuellen Auftrag mit unklarem Ergebnis hält btClone
die Warteschlange an. Prüfen Sie beide Verzeichnisse und entfernen Sie den
unterbrochenen Eintrag, bevor Sie bei Bedarf einen neuen Auftrag anlegen.

### Bisync initialisieren und bei Bedarf neu abgleichen

1. Bisync setzt ein gespeichertes Profil mit der ausgewählten
   Übertragungsart **Bisync** voraus. Im Profil bezeichnet **Pfad1**
   die Quelle und **Pfad2** das Ziel. Nach der Initialisierung wirken
   Änderungen in beide Richtungen.
2. Mit dem Kontextmenübefehl **Bisync initialisieren / Resync** lässt
   sich der erste Abgleich vorbereiten. Dabei wird festgelegt, welche
   Version bei abweichenden Dateien bevorzugt werden soll. Beim Resync
   führt rclone die Verzeichnisse zusammen und erstellt den
   Vergleichsstand. Weil dabei Dateien überschrieben oder zuvor gelöschte
   Dateien zurückgeholt werden können, sollten wichtige Daten beider
   Seiten vorab gesichert werden.
3. Vor der Bestätigung sollten die Angaben auf der Registerkarte
   **Testlaufbericht** und die beiden Verzeichnisse geprüft werden.
   rclone kann im Bisync-Probelauf Änderungen auslassen oder offenlassen,
   welche Seite betroffen ist. Eine fehlende Meldung zu einer Kopie kann
   im Bericht wie eine Löschung aussehen.
4. Nach der Initialisierung können Sie das Profil wie andere
   Übertragungsprofile direkt ausführen, einreihen oder eine Vorschau
   anzeigen lassen. Die Konfliktbehandlung lässt sich in den erweiterten
   Einstellungen festlegen.

Ist das Kontrollkästchen **Zugriff anhand der Testdatei auf beiden
Seiten prüfen** aktiviert, muss vor dem ersten Probelauf in beiden
Verzeichnissen am selben relativen Pfad eine Datei namens `RCLONE_TEST`
liegen. Bei einem abweichenden Testdateinamen ist dieser zu verwenden.
Die Filter müssen die Datei auf beiden Seiten zulassen.

Geänderte Ordner oder Filter können eine erneute Initialisierung erfordern.
Nach einem abgebrochenen oder fehlgeschlagenen Lauf helfen die Laufdetails
und die Prüfung der Dateien auf beiden Seiten, den Zustand einzuordnen. Ist
ein neuer Vergleichsstand erforderlich, muss der Resync manuell gestartet
werden.

## Zeitpläne einrichten

Der Eintrag **Zeitplan** im Kontextmenü eines gespeicherten
Übertragungsprofils öffnet den Dialog. Mit dem Kontrollkästchen
**Diesen Zeitplan aktivieren** wird der Zeitplan eingeschaltet.
Anschließend lässt sich im Auswahlfeld **Auslöser** festlegen, wann
die Aufgabe ausgeführt werden soll. Die Schaltfläche **OK** speichert
die Einstellungen.

| Auslöser | Ausführung |
| --- | --- |
| **Intervall** | In einem festen Abstand in Minuten, gerechnet ab dem Start des letzten geplanten Laufs. |
| **Täglich zur Ortszeit** | Zur eingestellten Uhrzeit in der Windows-Zeitzone. |
| **Windows-Anmeldung** | Wenn der im Installationsprogramm eingerichtete Autostart btClone öffnet. Nach dem Aktivieren oder einem Wechsel zu diesem Auslöser läuft der Zeitplan erstmals bei der nächsten Windows-Anmeldung. |
| **Nach einer erfolgreichen Übertragung** | Nach einem neuen, erfolgreichen Übertragungslauf eines anderen ausgewählten Profils. |

Ein Auftrag in der Warteschlange löst den Folgeauftrag nur aus, wenn seine
Einstellungen beim Abschluss noch mit dem ausgewählten Profil übereinstimmen.
Ändern Sie zum Beispiel nach dem Einreihen das Zielverzeichnis, schreibt der
wartende Auftrag weiterhin ins bisherige Verzeichnis. Der Folgeauftrag
startet dann nicht. Eine reine Umbenennung des Profils hat darauf keinen
Einfluss.

Bei Fälligkeit führt btClone die Übertragung ohne weitere Rückfrage aus.
Dabei gelten die gespeicherten Profileinstellungen und die aktuellen
Verbindungsdaten. Je nach Übertragungsart können Dateien überschrieben,
verschoben oder gelöscht werden. Vor dem ersten geplanten Bisync-Lauf muss
das Profil bereits initialisiert sein.

Für eine Vorschau steht im Kontextmenü des Profils **Vorschau anzeigen**
zur Verfügung. Beim Umstieg pausiert btClone aktive Zeitpläne, die bisher
nur einen Probelauf erlaubt haben. Die Einstellungen und der Verlauf bleiben
erhalten. Nach Prüfung des Profils lässt sich der Zeitplan mit
**Diesen Zeitplan aktivieren** und **OK** für die automatische Ausführung
freigeben.

Zeitpläne benötigen eine laufende btClone-Instanz. Das Hauptfenster kann
dafür im Infobereich ausgeblendet sein. Läuft gerade eine Übertragung,
können fällige Zeitpläne warten. Mehrere verpasste tägliche oder
wiederkehrende Termine können zu einem Lauf zusammengefasst werden.

Nach dem Speichern von Änderungen an einem Übertragungsprofil pausiert
btClone den Zeitplan. Im Dialog **Zeitplan** lässt sich das geänderte
Profil prüfen und der Zeitplan wieder aktivieren.
Ein Wechsel des Speicherorts einer Verbindung kann
außerdem das Ziel eines bereits aktiven Zeitplans beeinflussen. Bei solchen
Änderungen sollten die betroffenen Zeitpläne überprüft werden.

Wird dieselbe Konfigurationsdatei auf einem anderen Weg ausgewählt, etwa
manuell nach der automatischen Erkennung, übernimmt der Zeitplan die neue
Quelle erst nach Bestätigung. Im Dialog **Zeitplan** zunächst die Quelle,
den Dateipfad und das Arbeitsverzeichnis prüfen. Dann **Diesen Zeitplan mit
der aktuellen Konfigurationsquelle aktivieren** auswählen und mit **OK**
bestätigen. Auslöser und Verlauf bleiben erhalten.

Der Dialog **Zeitplan** zeigt den nächsten Termin und bisherige
Ausführungen. Ein fehlender Speicherort, ein nicht verfügbares
Konfigurationspasswort oder ein fehlgeschlagener Lauf kann den Zeitplan
pausieren. Bei der Fehlersuche hilft die Schaltfläche **Laufdetails**
auf der Registerkarte **Übertragungsverlauf**. Sobald die Ursache
behoben ist, kann der Zeitplan erneut aktiviert werden.

## Einstellungen und Programmende

Der Menüeintrag **Extras > Einstellungen** (`Strg+,`) öffnet den
Einstellungsdialog.

| Registerkarte | Einstellungen |
| --- | --- |
| **Allgemein** | Hier lassen sich Sprache, Größenanzeige, Verhalten beim Schließen und Benachrichtigungen einstellen. Für Benachrichtigungen gibt es die Auswahlmöglichkeiten **Nur Fehler**, **Abschluss und Fehler** und **Ruhemodus**. Im Ruhemodus bleiben Status und Verlauf verfügbar. |
| **Design** | Die Darstellung folgt wahlweise der Windows-Einstellung oder einem festen hellen oder dunklen Design. |
| **Einbindungen** | Ein vorhandener Ordner kann als Standardziel für neue Ordnereinbindungen vorgeschlagen werden. |
| **Übertragungen** | Hier legen Sie fest, wie viele Aufträge gleichzeitig laufen dürfen und wie viel Bandbreite sie zusammen nutzen können. Sie entscheiden auch, ob btClone die Warteschlange bei einem Fehler anhält und ob es eine zuvor aktive Warteschlange beim Programmstart fortsetzt. |
| **Tastatur** | Das globale Kürzel zum Ein- und Ausblenden des Hauptfensters lässt sich ändern. Die Vorgabe lautet `Strg+Alt+Umschalt+C`. |

Die Schaltflächen **Übernehmen** und **OK** speichern die
Einstellungen. Mit **Übernehmen** bleibt der Dialog geöffnet, mit
**OK** wird er geschlossen. Sprache und Design werden nach einem
Neustart von btClone wirksam.

Der Menüpunkt **Datei > In den Infobereich ausblenden** verbirgt das
Fenster. Einbindungen, Übertragungen und Zeitpläne laufen dabei weiter.
Das btClone-Symbol im Infobereich und das globale Kürzel öffnen das
Fenster wieder. Falls das Kürzel belegt oder das Symbol ausgeblendet
ist, lässt sich btClone auch über das Startmenü aufrufen.

Der Hinweistext am btClone-Symbol zeigt die Versionsnummer und die Zahl
der eingehängten Einbindungen. Bei Problemen erscheint zusätzlich die
Zahl der betroffenen Einbindungen. Wenn Einbindungen gerade Daten hochladen,
zeigt der Hinweistext auch den gemeinsamen Uploadstatus mit dem
verfügbaren Fortschritt und der verfügbaren Geschwindigkeit. Der
Hinweistext wird jede Sekunde aktualisiert.

Der Menübefehl **Datei > Anwendung beenden** (`Strg+Q`) schließt btClone
vollständig. Wenn noch Übertragungen laufen, fragt btClone, ob alle
abgebrochen werden sollen. Wird der Abbruch abgelehnt, bleibt btClone
geöffnet. Bei aktiven Einbindungen fragt btClone vor dem Aushängen nach.
Ist das sichere Aushängen blockiert, bleibt btClone für die Prüfung
des Zustands geöffnet.

### Windows herunterfahren, neu starten oder abmelden

Vor dem Abmelden oder Herunterfahren sollten alle Änderungen gespeichert
und die Dateien auf Einbindungen geschlossen sein. btClone versucht,
aktive Einbindungen automatisch auszuhängen, auch wenn unklar ist, ob
noch Dateien zum Schreiben geöffnet sind. Ohne VFS-Cache oder im Modus
**Minimal** können dabei ungesicherte Änderungen verloren gehen. Nach
erfolgreichem automatischem Aushängen prüft btClone bei beschreibbaren
Einbindungen den VFS-Cache. Bei ausstehenden Schreibvorgängen oder wenn
der Cache nicht eindeutig geprüft werden konnte, erscheint beim nächsten
Start **Ausgehängt (Fortsetzen)**. Nach erfolgreich geprüftem Cache
erscheint **Gestoppt**, sofern die Einbindung bei der Anmeldung nicht
automatisch eingehängt wird. Erkannte laufende Uploads blockieren das
sichere Aushängen.

Wenn btClone Windows wegen einer Übertragung oder Einbindung am
Herunterfahren hindert, führt die Schaltfläche **Abbrechen** in Windows
zurück zum Desktop. Dort kann eine laufende Übertragung abgebrochen
werden oder bis zum regulären Abschluss weiterlaufen. Bei einer
blockierten Einbindung kann nach Abschluss der Uploads bei Bedarf die
Schaltfläche **Erneut sicher aushängen** genutzt werden. Sobald die Vorgänge
abgeschlossen sind, kann das Herunterfahren erneut gestartet werden.
Erzwungenes Herunterfahren kann laufende Übertragungen und Uploads
unterbrechen.

## Fehlerbehebung

| Problem | Nächster Schritt |
| --- | --- |
| **rclone fehlt oder die Programmdatei wurde ersetzt** | Der Menübefehl **Extras > Installationen** öffnet die Liste. Die Schaltfläche **Erneut suchen** aktualisiert sie. Mit der Schaltfläche **rclone.exe auswählen** lässt sich die Datei direkt angeben. Die angezeigte Version hilft bei der Kontrolle. |
| **Die Konfiguration ist gesperrt** | Der Menübefehl **Extras > Konfiguration** öffnet den Dialog. Über die Schaltfläche **Vorhandenes Passwort hinterlegen** lässt sich das aktuell gültige Dateipasswort eingeben. |
| **Die Konfigurationsdatei fehlt oder wurde geändert** | Der Menüeintrag **Extras > Konfiguration** führt zum Dialog mit dem aktuellen Pfad. Bei einem geänderten Standardpfad hilft die Schaltfläche **Geänderte Datei prüfen**. Fehlt die Datei oder ist sie beschädigt, steht die Schaltfläche **Aus Sicherung wiederherstellen** zur Verfügung. Hat sich nur der Dateiinhalt geändert, genügt ein Klick auf **Neu laden**. |
| **Ein Speicherort lässt sich nicht einhängen** | Mögliche Ursachen sind ein Problem mit WinFsp, ein ungeeignetes Einbindungsziel oder ein fehlgeschlagener Verbindungstest. btClone sollte mit normalen Benutzerrechten in derselben Windows-Sitzung wie der Explorer laufen. Bei vollem Cache-Datenträger muss Speicherplatz außerhalb des betroffenen Caches freigegeben werden. |
| **Ein Probelauf oder eine Übertragung schlägt fehl** | Die Schaltfläche **Laufdetails** im Übertragungsverlauf öffnet die Angaben zur Fehlersuche, etwa zu Pfaden, Zugriffsrechten, Filtern oder Löschgrenzen. Nach einer fehlgeschlagenen Übertragung können Dateien bereits geändert worden sein. Nach der Korrektur lässt sich bei Bedarf eine neue Vorschau erstellen. |

Auf der Registerkarte **Aktivitäten** (`Strg+L`) lassen sich Meldungen
nachlesen und auswählen. Fehlerdialoge zeigen bei verfügbarer Diagnose
eine Ursache und technische Angaben an. Die Schaltfläche **Details
kopieren** übernimmt die technischen Angaben. Ist das Textfeld
**rclone-Fehlermeldung im Original** vorhanden, lässt sich der Text
direkt markieren und kopieren. Er steht nur in der laufenden Sitzung
zur Verfügung und sollte vor der Weitergabe auf vertrauliche Daten
geprüft werden.

Die Schaltfläche **Arbeitsdateien** im Dialog **Konfiguration** öffnet
die Liste der verbliebenen temporären Dateien. Die Liste lässt sich nach
löschbaren Einträgen filtern. Die Schaltfläche **Ausgewählte Dateien
entfernen** bereinigt die markierten Einträge. Die Auswahldetails
erklären, wenn eine Datei weiterhin benötigt wird oder vor dem Entfernen
geprüft werden muss.

## Anwendungsdaten und Deinstallation

Einstellungen, Profile und Verläufe liegen standardmäßig in
`%LOCALAPPDATA%\btClone`. Privat verwaltete Konfigurationen können unter
`%APPDATA%\btClone` liegen. Der Menübefehl **Extras > Konfiguration**
öffnet den Dialog mit dem tatsächlichen Pfad der aktiven
rclone-Konfigurationsdatei.

Vor der Deinstallation sollten alle Uploads abgeschlossen sein. Danach
kann btClone vollständig beendet und deinstalliert werden. Die
Deinstallation entfernt auch die vom Installationsprogramm angelegte
Autostart-Verknüpfung. Die Anwendungsdaten bleiben standardmäßig erhalten.

Die optionale Datenbereinigung entfernt unter anderem Einstellungen,
Profile, Sicherungen, hinterlegte Konfigurationspasswörter,
Konfigurationsdateien in den btClone-AppData-Ordnern und die
zugeordneten Caches, soweit sie erkannt werden. Dabei gehen ausstehende
Schreibvorgänge in diesen Caches verloren. Konfigurationen außerhalb der
btClone-AppData-Ordner, rclone, WinFsp und Dateien am Speicherort bleiben
erhalten.
