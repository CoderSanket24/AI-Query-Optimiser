# Each statement runs once in each configuration, in five fresh sessions.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$OutputDirectory,
    [ValidateSet('8080','18080')][int]$MiddlewarePort = 18080,
    [ValidateRange(1,65535)][int]$DatabasePort = 5432,
    [string]$DatabaseContainer = 'ai_optimizer_db'
)
$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
$launch = Join-Path $project 'Start-GuideDemo.ps1'
$scriptPath = Join-Path $project 'ai_engine\eval\job_ablation.py'
$python = Join-Path $env:USERPROFILE 'anaconda3\envs\venv\python.exe'
if (Test-Path -LiteralPath $OutputDirectory) { throw 'Select a new private run directory.' }
$run = (New-Item -ItemType Directory -Path $OutputDirectory).FullName
$bundle = Get-Content -LiteralPath (Join-Path $project 'ai_engine\eval\results\job_live_profiles.json') -Raw | ConvertFrom-Json
$original = $env:LOCALAPPDATA
try {
    foreach ($number in 1..5) {
        $env:LOCALAPPDATA = $original
        & $python $scriptPath prepare $run $number
        if ($LASTEXITCODE) { throw "Profile setup failed in pass $number" }
        $env:LOCALAPPDATA = Join-Path $run "session-$number"
        Write-Host "Starting pass $number at $([DateTime]::UtcNow.ToString('o'))"
        & $launch -DatabaseContainer $DatabaseContainer -DatabasePort $DatabasePort -MiddlewarePort $MiddlewarePort
        try {
            $session = Get-Content -LiteralPath (Join-Path $env:LOCALAPPDATA 'JoinSenseGuideDemo\session.json') -Raw | ConvertFrom-Json
            $optimizer = (Get-FileHash -LiteralPath (Join-Path $session.dir 'release\optimizer.bin')).Hash
            $forest = (Get-FileHash -LiteralPath (Join-Path $session.dir 'release\forest.bin')).Hash
            $jar = (Get-FileHash -LiteralPath (Join-Path $project 'middleware\target\middleware-0.0.1-SNAPSHOT.jar')).Hash
            if ($number -eq 1) { $firstRelease = "$optimizer $forest $jar" }
            if ($optimizer -ne $bundle.checkpoint -or "$optimizer $forest $jar" -ne $firstRelease) {
                throw "Release mismatch in pass $number"
            }
            & $python -u $scriptPath capture $run $number
            if ($LASTEXITCODE) { throw "Review the capture in pass $number before continuing" }
        } finally {
            & $launch -Action Stop
        }
    }
} finally {
    $env:LOCALAPPDATA = $original
}
