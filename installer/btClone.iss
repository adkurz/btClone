; Based on the per-user PyInstaller installer in btText (commit 8b704e9).
; scripts/package.py supplies the version, source, and output with ISCC switches.

#ifndef MyAppVersion
  #error MyAppVersion must be supplied by scripts/package.py
#endif
#ifndef MyWindowsVersion
  #error MyWindowsVersion must be supplied by scripts/package.py
#endif
#ifndef MySourceDir
  #error MySourceDir must be supplied by scripts/package.py
#endif

#define MyAppId "btClone.AdrianKurz"
#define MyAppName "btClone"
#define MyAppPublisher "Adrian Kurz"
#define MyAppExeName "btClone.exe"
#define MyAppMutex "Local\btClone.Setup.Application"

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
SetupArchitecture=x64
ArchitecturesAllowed=x64os
MinVersion=10.0.22000
OutputBaseFilename={#MyAppName}-{#MyAppVersion}-setup-windows-x64
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
AppMutex={#MyAppMutex}
CloseApplications=no
RestartApplications=no
VersionInfoVersion={#MyWindowsVersion}
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} Setup
VersionInfoProductName={#MyAppName}
VersionInfoProductTextVersion={#MyAppVersion}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Messages]
english.SetupAppRunningError=%1 is running. Use File > Exit application and wait for it to close, then click OK to continue or Cancel to exit Setup.
german.SetupAppRunningError=%1 wird ausgeführt. Wählen Sie Datei > Anwendung beenden und warten Sie, bis die Anwendung geschlossen ist. Wählen Sie dann OK zum Fortfahren oder Abbrechen zum Beenden der Installation.
english.UninstallAppRunningError=%1 is running. Use File > Exit application and wait for it to close, then click OK to continue or Cancel to exit Uninstall.
german.UninstallAppRunningError=%1 wird ausgeführt. Wählen Sie Datei > Anwendung beenden und warten Sie, bis die Anwendung geschlossen ist. Wählen Sie dann OK zum Fortfahren oder Abbrechen zum Beenden der Deinstallation.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; \
    GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#MySourceDir}\*"; DestDir: "{app}"; \
    Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; \
    Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; \
    Flags: nowait postinstall skipifsilent unchecked

[CustomMessages]
english.ExitFirst=Use File > Exit application in btClone and wait for it to close, then run Setup again.
german.ExitFirst=In btClone Datei > Anwendung beenden wählen, das Ende der Anwendung abwarten und Setup erneut starten.
english.UseInstalledDirectory=Select the directory of the existing btClone installation to update it.
german.UseInstalledDirectory=Zum Aktualisieren den Ordner der vorhandenen btClone-Installation auswählen.
english.UseEmptyDirectory=Select an empty directory for this new btClone installation.
german.UseEmptyDirectory=Für diese neue btClone-Installation einen leeren Ordner auswählen.
english.RemoveUserData=Also permanently delete local btClone user data? This removes settings, profiles, managed configurations, backups, saved unlock credentials and VFS caches. Any pending writes in those caches will be lost. External rclone configurations and cloud files are kept.
german.RemoveUserData=Auch die lokalen btClone-Nutzerdaten dauerhaft löschen? Dabei werden Einstellungen, Profile, verwaltete Konfigurationen, Sicherungen, gespeicherte Entsperrkennwörter und VFS-Caches entfernt. Ausstehende Schreibdaten in diesen Caches gehen verloren. Externe rclone-Konfigurationen und Cloud-Dateien bleiben erhalten.
english.RemoveUserDataFailed=btClone could not finish deleting its user data. Some data may already have been deleted. Close all btClone instances and check for files in use, permissions or linked folders before trying again.
german.RemoveUserDataFailed=btClone konnte die Nutzerdaten nicht vollständig löschen. Einige Daten wurden möglicherweise bereits gelöscht. Schließen Sie alle btClone-Instanzen und prüfen Sie vor einem erneuten Versuch geöffnete Dateien, Berechtigungen und verknüpfte Ordner.

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  InstallDir, PreviousDir: String;
  Entry: TFindRec;
begin
  Result := '';
  { Check again in case btClone started while the wizard was open. }
  if CheckForMutexes('{#MyAppMutex}') then
  begin
    Result := CustomMessage('ExitFirst');
    Exit;
  end;
  InstallDir := RemoveBackslashUnlessRoot(WizardDirValue);
  if RegQueryStringValue(HKCU,
    'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#MyAppId}_is1',
    'InstallLocation', PreviousDir) then
  begin
    if CompareText(InstallDir, RemoveBackslashUnlessRoot(PreviousDir)) <> 0 then
      Result := CustomMessage('UseInstalledDirectory');
    Exit;
  end;
  { Keep a fresh install out of existing portable folders or user data. }
  if FindFirst(AddBackslash(InstallDir) + '*', Entry) then
  try
    repeat
      if (Entry.Name <> '.') and (Entry.Name <> '..') then
      begin
        Result := CustomMessage('UseEmptyDirectory');
        Break;
      end;
    until not FindNext(Entry);
  finally
    FindClose(Entry);
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  ExitCode: Integer;
begin
  if (CurUninstallStep <> usUninstall) or UninstallSilent then
    Exit;
  if SuppressibleMsgBox(CustomMessage('RemoveUserData'), mbConfirmation,
    MB_YESNO or MB_DEFBUTTON2, IDNO) <> IDYES then
    Exit;
  if not Exec(ExpandConstant('{app}\{#MyAppExeName}'), '--remove-user-data=confirmed',
    ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, ExitCode) or (ExitCode <> 0) then
  begin
    SuppressibleMsgBox(CustomMessage('RemoveUserDataFailed'), mbError, MB_OK, IDOK);
    Abort;
  end;
end;
