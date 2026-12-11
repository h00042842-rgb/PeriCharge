; PeriCharge Windows installer — compiled by Inno Setup 6.
#define AppName "PeriCharge"
#define AppVersion "0.4.0"
#define AppPublisher "MrBrein"
#define AppExeName "PeriCharge.exe"
#define AppIdValue "55F2E7C8-6F41-4C82-A2A4-AFD35C129F19"

[Setup]
AppId={{#AppIdValue}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL=https://github.com/h00042842-rgb/PeriCharge
AppSupportURL=https://github.com/h00042842-rgb/PeriCharge
AppUpdatesURL=https://github.com/h00042842-rgb/PeriCharge
DefaultDirName={localappdata}\Programs\PeriCharge
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir={#SourcePath}\..\dist
OutputBaseFilename=PeriCharge-Setup-x64
SetupLogging=yes
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\{#AppExeName}
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=lowest
UsePreviousAppDir=yes
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
VersionInfoVersion={#AppVersion}.0
VersionInfoProductVersion={#AppVersion}
VersionInfoCompany={#AppPublisher}
VersionInfoDescription=PeriCharge installer
VersionInfoProductName={#AppName}

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; GroupDescription: "Дополнительные параметры:"; Flags: unchecked
Name: "autostart"; Description: "Запускать PeriCharge при входе в Windows"; GroupDescription: "Дополнительные параметры:"; Flags: unchecked

[Files]
Source: "{#SourcePath}\..\dist\{#AppExeName}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\PeriCharge"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"
Name: "{autodesktop}\PeriCharge"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Запустить PeriCharge"; Flags: nowait postinstall skipifsilent

[Code]
const
  PeriChargeRunKey = 'Software\Microsoft\Windows\CurrentVersion\Run';
  PeriChargeRunValue = 'PeriCharge';

function IsAutostartRegistered(): Boolean;
var
  ExistingCommand: String;
begin
  Result := RegQueryStringValue(HKCU, PeriChargeRunKey, PeriChargeRunValue, ExistingCommand);
end;

procedure InitializeWizard();
begin
  { Task index 0 is the Desktop shortcut; index 1 is the autostart option. }
  if WizardForm.TasksList.Items.Count > 1 then
    WizardForm.TasksList.Checked[1] := IsAutostartRegistered();
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  StartupCommand: String;
begin
  if CurStep = ssPostInstall then
  begin
    if WizardIsTaskSelected('autostart') then
    begin
      StartupCommand := '"' + ExpandConstant('{app}\{#AppExeName}') + '" --minimized';
      if not RegWriteStringValue(HKCU, PeriChargeRunKey, PeriChargeRunValue, StartupCommand) then
        RaiseException('Не удалось включить автозапуск PeriCharge.');
    end
    else
      RegDeleteValue(HKCU, PeriChargeRunKey, PeriChargeRunValue);
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    RegDeleteValue(HKCU, PeriChargeRunKey, PeriChargeRunValue);
end;
