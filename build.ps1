# Crea dist\ReorderFilm.exe (un unico file, senza console), come la Release su GitHub
Set-Location $PSScriptRoot

function Assert-Ok($step) {
    if ($LASTEXITCODE -ne 0) { Write-Host "Errore durante: $step" -ForegroundColor Red; exit 1 }
}

python -m pip install --disable-pip-version-check -q -r requirements.txt
Assert-Ok "installazione dipendenze"
python tools\make_icon.py
Assert-Ok "creazione icona"
python tools\make_licenses.py
Assert-Ok "elenco delle licenze"

# Le opzioni (moduli esclusi, icona, LICENZE.txt dentro l'exe) stanno in ReorderFilm.spec
python -m PyInstaller --noconfirm --clean --log-level WARN ReorderFilm.spec
Assert-Ok "PyInstaller"

Copy-Item LICENZE.txt dist\LICENZE.txt -Force
Write-Host "`nFatto: dist\ReorderFilm.exe (e dist\LICENZE.txt)" -ForegroundColor Yellow
