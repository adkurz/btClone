btClone - portable 1.0 candidate / portabler 1.0-Kandidat

ENGLISH
Extract the entire ZIP to a local folder. Keep btClone.exe and _internal together.
Run btClone.exe without administrator privileges. Rclone and WinFsp are external
dependencies; Tools > Installations discovers existing installations and offers
verified installation with consent. Neither dependency is included in this ZIP.
Use existing plaintext or encrypted configurations in place through Tools >
Configuration. Private creation/import is optional. Never move or edit retained
VFS caches as a repair shortcut.

Preferences saves interface language, per-user Windows login startup and close
to notification area. Language applies on the next explicit application launch.
Select login automount separately in each mount profile. Start registration uses
the current executable location: save it again after moving this portable folder.
Windows Startup Apps may separately disable a registered application.

Hiding keeps the same supervisor running. Restore through the Windows notification
area (Win+B, select btClone, open its menu) or open btClone again. File > Exit
application requests safe mount shutdown and lets you cancel. Unknown or pending
writes block ordinary Exit. A Windows shutdown or crash can interrupt writes;
review retained mounts before resuming. Mounts do not survive full application exit.

Portable describes deployment. Settings remain in the current user's local
btClone data folder. Credentials stay in Windows Credential Manager for the same
user/computer. Another user or computer needs the existing encrypted configuration
password and explicit local registration. Plaintext needs no unlock credential.
Relative backend key paths and login environment may need review. Changed default
configurations never silently replace an approved source. Explicit file selection
can pin configurations whose RCLONE_CONFIG exists only in a terminal session.

Tools > Export support bundle writes only allowlisted status metadata and sanitized
activity. It excludes configs, backups, credentials, RC authentication, file names,
profile names and cache contents. Review any bundle before sharing.
The build-environment SBOM includes development tools; it is not a shipped-module
inventory. release-manifest.json hashes every shipped file except itself. The ZIP
checksum detects corruption; it is not a publisher signature.
This candidate has no release acceptance until the documented blocking gates pass.
Do not delete the previous deployment or settings backups before validation.

DEUTSCH
Das gesamte ZIP in einen lokalen Ordner entpacken. btClone.exe und _internal
müssen zusammenbleiben. btClone.exe ohne Administratorrechte starten. Rclone und
WinFsp bleiben externe Installationen. Extras > Installationen erkennt vorhandene
Abhängigkeiten und bietet eine geprüfte Installation mit Zustimmung an.
Vorhandene unverschlüsselte oder verschlüsselte Konfigurationen über Extras >
Konfiguration direkt verwenden. Private Erstellung und Import sind optional.
Zurückgehaltene VFS-Caches niemals als Reparaturmaßnahme verschieben oder löschen.

Die Einstellungen speichern Sprache, Windows-Anmeldestart und Schließen in den
Infobereich. Die Sprache gilt nach dem nächsten ausdrücklichen Programmstart.
Automatisches Einhängen bei der Anmeldung wird je Einhängeprofil gewählt. Nach
Verschieben dieses Programmordners den Anmeldestart erneut speichern. Windows kann
die Ausführung zusätzlich in seinen Autostart-Einstellungen deaktivieren.

Ausblenden lässt dieselbe Überwachung weiterlaufen. Zum Wiederherstellen Win+B
drücken, btClone auswählen und dessen Menü öffnen oder btClone erneut starten.
Datei > Anwendung beenden fordert ein sicheres Aushängen an und erlaubt Abbrechen.
Ausstehende oder unbekannte Schreibvorgänge blockieren gewöhnliches Beenden.
Herunterfahren oder Abstürze können Schreibvorgänge unterbrechen; betroffene
Profile vor der Wiederaufnahme prüfen. Einhängungen überleben kein volles Beenden.

Portabel bezeichnet die Bereitstellung. Einstellungen liegen im lokalen
btClone-Datenordner des Benutzers. Zugangsdaten bleiben in der Windows-
Anmeldeinformationsverwaltung desselben Benutzers und Computers. Auf einem anderen
Computer oder unter einem anderen Benutzer muss das bisherige Passwort einer
verschlüsselten Konfiguration ausdrücklich lokal registriert werden. Eine
unverschlüsselte Konfiguration benötigt keine Entsperr-Zugangsdaten. Relative
Schlüsselpfade und die Umgebung bei der Anmeldung müssen eventuell geprüft werden.
Geänderte Standardquellen werden niemals stillschweigend übernommen. Eine explizite
Dateiauswahl kann eine nur in der Terminalumgebung festgelegte Datei fest zuordnen.

Extras > Supportpaket exportieren speichert nur freigegebene Statusdaten und
bereinigte Aktivitäten. Konfigurationen, Sicherungen, Zugangsdaten, RC-Anmeldung,
Datei- und Profilnamen sowie Cacheinhalte sind ausgeschlossen. Vor Weitergabe prüfen.
Die SBOM beschreibt auch Entwicklungswerkzeuge. release-manifest.json enthält
Prüfsummen der ausgelieferten Dateien außer sich selbst. Die ZIP-Prüfsumme erkennt
Beschädigungen, ist aber keine Herausgebersignatur. Dieser Kandidat ist erst nach
Bestehen der dokumentierten Pflichtprüfungen als Veröffentlichung abgenommen.
Vorherige Programmversion und Einstellungssicherungen bis zur Prüfung aufbewahren.
