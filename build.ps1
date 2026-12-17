# Crea dist\ReorderFilm.exe (un unico file, senza console)
Set-Location $PSScriptRoot

function Assert-Ok($step) {
    if ($LASTEXITCODE -ne 0) { Write-Host "Errore durante: $step" -ForegroundColor Red; exit 1 }
}

python -m pip install --disable-pip-version-check -q -r requirements.txt
Assert-Ok "installazione dipendenze"
python tools\make_icon.py
Assert-Ok "creazione icona"

python -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name ReorderFilm `
    --icon assets\icon.ico `
    --exclude-module tkinter `
    --exclude-module PySide6.QtWebEngineCore `
    --exclude-module PySide6.QtWebEngineWidgets `
    --exclude-module PySide6.QtQml `
    --exclude-module PySide6.QtQuick `
    --exclude-module PySide6.QtPdf `
    --exclude-module PySide6.Qt3DCore `
    --exclude-module PySide6.QtMultimedia `
    --log-level WARN `
    main.py
Assert-Ok "PyInstaller"

Write-Host "`nFatto: dist\ReorderFilm.exe" -ForegroundColor Yellow
