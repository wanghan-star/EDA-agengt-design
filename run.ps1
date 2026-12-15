# Pass paths relative to the project, or use WSL absolute paths.
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    & wsl.exe -d Ubuntu -- bash ./run_demo.sh @args
    $status = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $status
