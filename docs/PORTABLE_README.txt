btClone 1.0.0rc1 - portable candidate / portabler Kandidat

ENGLISH
Project status, 2026-11-04: Phase 10 is accepted. Current work is general bug
fixes and preparation for the first beta test. Phase acceptance does not publish
a release or certify this particular package; use its recorded build evidence.

Extract the entire ZIP to a local folder. Keep btClone.exe and _internal together.
Run btClone.exe without administrator privileges. Rclone and WinFsp are external
dependencies; Tools > Installations detects them and lets you select an existing
rclone or browse for rclone.exe. Install dependencies outside btClone, then recheck. Neither dependency is included in this ZIP.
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

Transfers supports real directory copy, move and one-way sync. Create a profile
and choose Review and start for a fresh preview and explicit review. Running
mounts require an additional Yes/No warning before each transfer; No is the default.
Parallel access may conflict with pending uploads or open files and delay visible
changes. Avoid changing the same files through the mount. Copy can
overwrite; move removes source files; sync can delete destination-only files and
defaults to -1 (unlimited deletions) for new profiles. Set 0 to block deletions
or a positive number to cap them; saved limits are preserved. A preview is not a
snapshot. Cancellation cannot undo completed changes. Interrupted transfers never
restart automatically.
Review progress and history in Transfers. Exit waits for an active transfer to
stop. Transfer > Schedule adds interval/daily/login/success-event scheduling while
btClone runs. Enable "Run transfers automatically without confirmation" to run
the saved copy/move/sync profile without further approval. Files may be overwritten,
moved or deleted. Avoid concurrent edits through other programs or mounts.
Background checks and deletion limits remain active; errors pause the schedule.
Old additions-only consent does not enable this broader option. Interrupted jobs
are not replayed. Schedule
status/history and VFS queue/capabilities are available in native menus.
Preferences includes transfer quiet mode. Dependency actions are limited to
detection, rechecking and selection of existing rclone executables; installation,
updates and repairs are managed outside btClone. See the included SCHEDULING.md
for trigger, protection, dependency detection and portable upgrade rules.
Upgrade by extracting to a new folder, preserving existing state/configs/caches
and password generations. Keep the old folder until acceptance; never overlay
a running copy or restore stale databases over newer configuration/cloud state.

The build-environment SBOM includes development tools; it is not a shipped-module
inventory. release-manifest.json hashes every shipped file except itself. The ZIP
checksum detects corruption; it is not a publisher signature.
This candidate has no release acceptance until the documented blocking gates pass.
Do not delete the previous deployment or settings backups before validation.

DEUTSCH
Projektstand, 04.11.2026: Phase 10 ist abgenommen. Aktuell folgen allgemeine
Fehlerbehebungen und die Vorbereitung auf den ersten Betatest. Die Phasenabnahme
veröffentlicht keine Version und bestätigt nicht dieses konkrete Paket;
maßgeblich sind dessen dokumentierte Prüfergebnisse.

Das gesamte ZIP in einen lokalen Ordner entpacken. btClone.exe und _internal
müssen zusammenbleiben. btClone.exe ohne Administratorrechte starten. Rclone und
WinFsp bleiben externe Installationen. Extras > Installationen erkennt vorhandene
Abhängigkeiten und ermöglicht die Auswahl eines vorhandenen rclone oder die
Dateisuche nach rclone.exe. Abhängigkeiten außerhalb von btClone installieren
und anschließend erneut prüfen.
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

Übertragungen unterstützt Kopieren, Verschieben und einseitiges Synchronisieren
von Verzeichnisinhalten. Ein Profil anlegen und Prüfen und starten für eine neue
Vorschau wählen. Laufende Einbindungen benötigen vor jeder Übertragung eine
zusätzliche Bestätigung mit voreingestelltem Nein. Kopieren kann Dateien
überschreiben, Verschieben entfernt Quelldateien und Synchronisieren kann nur am
Ziel vorhandene Dateien löschen. Der rclone-Standard ist -1 (unbegrenzt); 0 sperrt
Löschungen, ein positiver Wert begrenzt sie. Gespeicherte Grenzen bleiben erhalten.
Eine Vorschau ist keine Momentaufnahme. Ein Abbruch macht abgeschlossene
Änderungen nicht rückgängig. Unterbrochene Übertragungen starten niemals automatisch
erneut. Fortschritt und Verlauf stehen unter Übertragungen. Beenden wartet auf
das Ende aktiver Übertragungen. Übertragung > Zeitplan bietet Intervall-, Tages-,
Anmelde- und Erfolgsereignis-Auslöser, solange btClone läuft. Aktiviere
"Übertragungen automatisch ohne Rückfrage ausführen", damit das gespeicherte
Kopier-, Verschiebe- oder Synchronisierungsprofil ohne weitere Freigabe läuft.
Dabei können Dateien überschrieben, verschoben oder gelöscht werden. Vermeide
gleichzeitige Änderungen über andere Programme oder Einbindungen. Technische
Prüfungen und Löschlimits bleiben aktiv; Fehler pausieren den Zeitplan.
Die bisherige Freigabe nur für neue Dateien aktiviert die neue Option nicht.
Unterbrochene Läufe werden nicht wiederholt.
Status/Verlauf und VFS-Warteschlange/Fähigkeiten sind über native Menüs erreichbar.
Die Einstellungen bieten einen Ruhemodus. Für Abhängigkeiten stehen nur Erkennung,
erneute Prüfung und Auswahl vorhandener rclone-Dateien zur Verfügung. Installation,
Updates und Reparaturen erfolgen außerhalb von btClone. SCHEDULING.md beschreibt
Zeitplanung, Schutzmodi, Abhängigkeitserkennung und portable Upgrades.
Für Upgrades in einen neuen Ordner entpacken und vorhandene Einstellungen,
Konfigurationen, Caches und Passwortgenerationen bewahren. Den alten Ordner bis
zur Abnahme behalten. Laufende Kopien nicht überlagern und keine veralteten
Datenbanken über neuere Konfigurations- oder Cloud-Änderungen zurückspielen.

Die SBOM beschreibt auch Entwicklungswerkzeuge. release-manifest.json enthält
Prüfsummen der ausgelieferten Dateien außer sich selbst. Die ZIP-Prüfsumme erkennt
Beschädigungen, ist aber keine Herausgebersignatur. Dieser Kandidat ist erst nach
Bestehen der dokumentierten Pflichtprüfungen als Veröffentlichung abgenommen.
Vorherige Programmversion und Einstellungssicherungen bis zur Prüfung aufbewahren.
