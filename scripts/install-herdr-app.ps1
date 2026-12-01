# Install or update Herdr desktop separately from the terminal-based Herdr.
$ErrorActionPreference = 'Stop'
$installer = Join-Path ([IO.Path]::GetTempPath()) ('herdr-app-' + [guid]::NewGuid() + '.ps1')
try {
    Invoke-WebRequest 'https://releases.herdr.dev/app/install.ps1' -UseBasicParsing -OutFile $installer
    # The official installer validates the release archive's SHA-256, adds the
    # app to Start and PATH, and installs herdr-core when it is missing.
    & $installer
    $exe = Join-Path $env:LOCALAPPDATA 'Programs/herdr-app/herdr-app.exe'
    if (-not (Test-Path -LiteralPath $exe)) { throw 'Herdr desktop installation did not produce the expected executable.' }
    & $exe --version
    if ($LASTEXITCODE -ne 0) { throw 'Herdr desktop version check failed.' }
} finally {
    Remove-Item -LiteralPath $installer -Force -ErrorAction SilentlyContinue
}
