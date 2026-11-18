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
Compression=lzma2/ultra
SolidCompression=yes
WizardStyle=modern dynamic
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
Name: "autostart"; Description: "{cm:AutoStartProgram,{#MyAppName}}"; \
    GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
Type: files; Name: "{userstartup}\{#MyAppName}.lnk"; Tasks: not autostart; \
    Check: HadStartupShortcut

[Files]
Source: "{#MySourceDir}\*"; DestDir: "{app}"; \
    Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; \
    Tasks: desktopicon
Name: "{userstartup}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; \
    Parameters: "--login"; WorkingDir: "{app}"; Tasks: autostart

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; \
    Flags: nowait postinstall skipifsilent

[CustomMessages]
german.CreateDesktopIcon=Desktop-Symbol erstellen
english.AutoStartProgram=Start %1 automatically when I sign in
german.AutoStartProgram=%1 bei der Anmeldung automatisch starten
english.RemoveOldStartupFailed=Setup could not remove the previous btClone autostart entry. You can disable the old entry in Windows Startup Apps.
german.RemoveOldStartupFailed=Setup konnte den bisherigen btClone-Autostarteintrag nicht entfernen. Sie können den alten Eintrag in den Windows-Autostart-Einstellungen deaktivieren.
english.ExitFirst=Use File > Exit application in btClone and wait for it to close, then run Setup again.
german.ExitFirst=In btClone Datei > Anwendung beenden wählen, das Ende der Anwendung abwarten und Setup erneut starten.
english.UseInstalledDirectory=Select the directory of the existing btClone installation to update it.
german.UseInstalledDirectory=Zum Aktualisieren den Ordner der vorhandenen btClone-Installation auswählen.
english.UseEmptyDirectory=Select an empty directory for this new btClone installation.
german.UseEmptyDirectory=Für diese neue btClone-Installation einen leeren Ordner auswählen.
english.RemoveUserData=Also permanently delete local btClone user data? This removes settings, profiles, registered configurations in btClone's AppData folders, backups, saved unlock credentials and VFS caches. Any pending writes in those caches will be lost. Configurations stored outside those folders and cloud files are kept.
german.RemoveUserData=Auch die lokalen btClone-Nutzerdaten dauerhaft löschen? Dabei werden Einstellungen, Profile, hinterlegte Konfigurationen in den btClone-AppData-Ordnern, Sicherungen, gespeicherte Entsperrkennwörter und VFS-Caches entfernt. Ausstehende Schreibdaten in diesen Caches gehen verloren. Konfigurationen außerhalb dieser Ordner und Cloud-Dateien bleiben erhalten.
english.RemoveUserDataFailed=btClone could not finish deleting its user data. Some data may already have been deleted. Close all btClone instances and check for files in use, permissions or linked folders before trying again.
german.RemoveUserDataFailed=btClone konnte die Nutzerdaten nicht vollständig löschen. Einige Daten wurden möglicherweise bereits gelöscht. Schließen Sie alle btClone-Instanzen und prüfen Sie vor einem erneuten Versuch geöffnete Dateien, Berechtigungen und verknüpfte Ordner.

[Code]
const
  LegacyRunKey = 'Software\Microsoft\Windows\CurrentVersion\Run';

function HadStartupShortcut: Boolean;
begin
  Result := GetPreviousData('StartupShortcut', '0') = '1';
end;

procedure RegisterPreviousData(PreviousDataKey: Integer);
begin
  if WizardIsTaskSelected('autostart') then
    SetPreviousData(PreviousDataKey, 'StartupShortcut', '1')
  else
    SetPreviousData(PreviousDataKey, 'StartupShortcut', '0');
end;

function QuoteLegacyPath(Path: String): String;
begin
  { The former app quoted Windows paths only when they contained spaces. }
  if Pos(' ', Path) > 0 then
    Result := '"' + Path + '"'
  else
    Result := Path;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Names: TArrayOfString;
  ExpectedCommand, Command, Name: String;
  I: Integer;
begin
  if CurStep <> ssPostInstall then
    Exit;
  if not RegGetValueNames(HKCU, LegacyRunKey, Names) then
    Exit;
  { Match the old command for this installed executable and its default state. }
  ExpectedCommand := QuoteLegacyPath(ExpandConstant('{app}\{#MyAppExeName}')) +
    ' --login --state-dir ' + QuoteLegacyPath(ExpandConstant('{localappdata}\{#MyAppName}'));
  for I := 0 to GetArrayLength(Names) - 1 do
  begin
    Name := Names[I];
    if (Length(Name) = 32) and (CompareText(Copy(Name, 1, 8), 'btClone-') = 0) and
      RegQueryStringValue(HKCU, LegacyRunKey, Name, Command) and
      (CompareText(Command, ExpectedCommand) = 0) then
      if not RegDeleteValue(HKCU, LegacyRunKey, Name) then
      begin
        Log('Could not remove the former btClone autostart entry');
        SuppressibleMsgBox(CustomMessage('RemoveOldStartupFailed'), mbError, MB_OK, IDOK);
      end;
  end;
end;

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
