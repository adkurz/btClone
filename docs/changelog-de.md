# Änderungsprotokoll für btClone

## [v0.2] 

- Hinzugefügt: btClone kann nun maximal 8 Übertragungen gleichzeitig ausführen, dies ist in den Einstellungen auf der Registerkarte "Übertragungen" konfigurierbar.

- Hinzugefügt: Es existiert nun eine Warteschlange, welche auch Aufträge umfasst, welche nicht gleichzeitig ausgeführt werden können. Aufträge, welche noch nicht laufen, können zudem zurückgestellt, umsortiert und entfernt werden.

- Hinzugefügt: Einbindungs- und Übertragungsprofile lassen sich über den Kontextmenübefehl **Duplizieren...** (`Strg+D`) kopieren und vor dem Speichern anpassen. Einbindungsprofile übernehmen auch das automatische Einhängen bei der Windows-Anmeldung und die automatische Wahl des Laufwerksbuchstabens. Kopierte Zeitpläne sind zunächst deaktiviert.

- Hinzugefügt: Beim Einrichten von Einbindungen, Übertragungen und Crypt-Verbindungen lassen sich Ordner direkt auf dem Server oder im Cloudspeicher auswählen, auch ohne Einbindung im Explorer. Die Liste kann nach Ordnernamen gefiltert werden. Unterstützt der Speicherort leere Ordner, lassen sich dort auch neue Ordner anlegen.

- Verbessert: Der Einstellungsdialog ist jetzt nativ und bietet eine verbesserte Barrierefreiheit.

- Behoben: Wenn rclone bei einer laufenden Einbindung kurzzeitig nicht auf Statusabfragen antwortet, zeigt btClone keine Windows-Benachrichtigung mehr an und verbraucht keinen Versuch der automatischen Wiederherstellung. Erst wenn eine weitere Abfrage nach mindestens zehn Sekunden erneut fehlschlägt, warnt btClone.

- Behoben: Wenn mehrere Einbindungen bei der Windows-Anmeldung oder kurz hintereinander eingehängt wurden, meldet btClone nun jede Einbindung einzeln als Windows Benachrichtigung, auch beim sicheren Aushängen und bei Problemen.

- Behoben: Nach einer Statusänderung geben Hilfstechnologien beim btClone-Symbol im Infobereich nur noch den aktuellen Status aus. Bisher wurde zuerst der Status vom Programmstart, danach der aktuelle Wert ausgegeben.

- Behoben: Fehlermeldungen werden nun korrekt fokussiert

## [v0.1] 21.12.2026

Erste Version