; Il setup di Reorder Film (Inno Setup 6).
; Installa per il solo utente, senza permessi da amministratore, in
; %LOCALAPPDATA%\Programs\Reorder Film: così l'aggiornamento automatico dell'app può
; sostituire l'exe da solo. I dati dell'utente (%APPDATA%\ReorderFilm) non si toccano
; né all'installazione né alla disinstallazione.
;
; Si crea con:  ISCC.exe /DAppVersion=4.36.0 installer\ReorderFilm.iss
; (dist\ReorderFilm.exe deve già esistere). Il risultato: dist\ReorderFilmSetup.exe

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6F0C4E2B-7A51-4D8E-9B3C-2E5A1D7F4C90}
AppName=Reorder Film
AppVersion={#AppVersion}
AppVerName=Reorder Film {#AppVersion}
AppPublisher=Riki420
AppPublisherURL=https://github.com/Riki420/reorder-film
AppSupportURL=https://github.com/Riki420/reorder-film/issues
AppUpdatesURL=https://github.com/Riki420/reorder-film/releases
DefaultDirName={autopf}\Reorder Film
DefaultGroupName=Reorder Film
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=ReorderFilmSetup
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\ReorderFilm.exe
UninstallDisplayName=Reorder Film
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
VersionInfoVersion={#AppVersion}
VersionInfoProductName=Reorder Film

[Languages]
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"

[Tasks]
Name: "desktopicon"; Description: "Crea un'icona sul desktop"; GroupDescription: "Icone:"

[Files]
Source: "..\dist\ReorderFilm.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENZE.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\Guida chiave TMDb.pdf"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Reorder Film"; Filename: "{app}\ReorderFilm.exe"
Name: "{autoprograms}\Guida chiave TMDb"; Filename: "{app}\Guida chiave TMDb.pdf"
Name: "{autodesktop}\Reorder Film"; Filename: "{app}\ReorderFilm.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ReorderFilm.exe"; Description: "Avvia Reorder Film"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; i resti dell'aggiornamento automatico (exe vecchio e scaricato)
Type: files; Name: "{app}\ReorderFilm.old.exe"
Type: files; Name: "{app}\ReorderFilm.new.exe"
