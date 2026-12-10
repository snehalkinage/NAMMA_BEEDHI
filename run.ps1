param([switch]$Test)

$pyCandidates = @(
    "$env:LOCALAPPDATA\Programs\Python\Python314\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
    "python",
    "py"
)

$pyExe = $null
foreach ($c in $pyCandidates) {
    try {
        if ($c -in @("python", "py") -or (Test-Path $c)) {
            $ver = & $c --version 2>&1
            if ($LASTEXITCODE -eq 0) {
                $pyExe = $c
                break
            }
        }
    } catch {}
}

if (-not $pyExe) {
    Write-Error "Python 3 not found. Install Python 3.10+ to run Namma Beedhi."
    exit 1
}

if ($Test) {
    & $pyExe "$PSScriptRoot\tests\test_e2e.py"
    exit $LASTEXITCODE
} else {
    & $pyExe "$PSScriptRoot\backend\app.py"
    exit $LASTEXITCODE
}
