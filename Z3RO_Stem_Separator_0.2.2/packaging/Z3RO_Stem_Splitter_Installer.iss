#define MyAppName "Z3RO Stem Splitter"
#define MyAppVersion "0.2.9"
#define EngineName "Z3RO_Stem_Splitter.exe"
#define ScriptName "Z3RO_Stem_Splitter.lua"

[Setup]
AppId={{A6F2EAC4-80C4-4B5B-9E7C-4F3B2F5C9D10}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Studio Z3RO
DefaultDirName={code:GetDefaultReaperDir}
DisableProgramGroupPage=yes
DisableDirPage=no
DirExistsWarning=no
PrivilegesRequired=lowest
OutputDir=Output
OutputBaseFilename=Z3RO_Stem_Splitter_Installer_Windows_x64
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
Uninstallable=yes
CloseApplications=yes
RestartApplications=no

[Files]
Source: "..\dist\Z3RO_Stem_Splitter.exe"; DestDir: "{app}\Scripts\Z3RO Stem Splitter"; Flags: ignoreversion
Source: "..\..\reaper\Z3RO_Stem_Splitter.lua"; DestDir: "{app}\Scripts"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}\Scripts\Z3RO Stem Splitter"; DestName: "LEIA-ME.txt"; Flags: ignoreversion

[Code]
function GetDefaultReaperDir(Param: string): string;
var
  Candidate: string;
begin
  Candidate := ExpandConstant('{userdocs}\REAPER');
  if FileExists(Candidate + '\reaper.exe') then
    Result := Candidate
  else
    Result := ExpandConstant('{autopf}\REAPER');
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID = wpSelectDir then
  begin
    if not FileExists(ExpandConstant('{app}\reaper.exe')) then
    begin
      MsgBox('Selecione a pasta raiz da instalação portátil do REAPER, onde está o arquivo reaper.exe.', mbError, MB_OK);
      Result := False;
    end;
  end;
end;

function RandomActionId: string;
var
  I: Integer;
  Chars: string;
begin
  Chars := 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';
  Result := '_RS';
  for I := 1 to 40 do
    Result := Result + Chars[Random(Length(Chars)) + 1];
end;

procedure RegisterReaperAction;
var
  IniPath, ScriptPath, ActionId, ActionLine: string;
  IniLines: TArrayOfString;
  I: Integer;
begin
  IniPath := ExpandConstant('{app}\reaper-kb.ini');
  ScriptPath := ExpandConstant('{app}\Scripts\Z3RO_Stem_Splitter.lua');
  if not FileExists(IniPath) then
    SaveStringToFile(IniPath, '', False);

  if LoadStringsFromFile(IniPath, IniLines) then
  begin
    for I := 0 to GetArrayLength(IniLines) - 1 do
      if Pos(ScriptPath, IniLines[I]) > 0 then
        Exit;
  end;

  ActionId := RandomActionId();
  ActionLine := 'SCR 4 0 ' + ActionId + ' "Custom: Z3RO Stem Splitter" "' + ScriptPath + '"';
  SaveStringToFile(IniPath, ActionLine + #13#10, True);
end;
procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    RegisterReaperAction;
end;
