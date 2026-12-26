# Four end-to-end rounds. Use a dedicated, static JOB database and a new private directory.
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
$evalDir = Join-Path $project 'ai_engine\eval'
$python = Join-Path $env:USERPROFILE 'anaconda3\envs\venv\python.exe'
if (Test-Path -LiteralPath $OutputDirectory) { throw 'Select a new private run directory.' }
$run = (New-Item -ItemType Directory -Path $OutputDirectory).FullName
$bundle = Get-Content -LiteralPath (Join-Path $evalDir 'results\job_live_profiles.json') -Raw | ConvertFrom-Json
$original = $env:LOCALAPPDATA
$firstRelease = $null
try {
    foreach ($round in 1..4) {
        $env:LOCALAPPDATA = (New-Item -ItemType Directory -Path (Join-Path $run "session-$round")).FullName
        $base = Join-Path $env:LOCALAPPDATA 'JoinSenseGuideDemo'
        $file = Join-Path $run "round-$round.json"
        Write-Host "Starting round $round at $([DateTime]::UtcNow.ToString('o'))"
        # Reproduce Experiment 2 without using its own outcomes to screen the candidates.
        & $launch -DatabaseContainer $DatabaseContainer -DatabasePort $DatabasePort -MiddlewarePort $MiddlewarePort -OriginalJobProfiles
        try {
            $session = Get-Content -LiteralPath (Join-Path $base 'session.json') -Raw | ConvertFrom-Json
            $profiles = Join-Path $base 'job-profiles-v1'
            $optimizer = (Get-FileHash -LiteralPath (Join-Path $session.dir 'release\optimizer.bin')).Hash
            $forest = (Get-FileHash -LiteralPath (Join-Path $session.dir 'release\forest.bin')).Hash
            $stamp = Get-Content -LiteralPath (Join-Path $profiles 'bundle.sha256')
            $jar = (Get-FileHash -LiteralPath (Join-Path $project 'middleware\target\middleware-0.0.1-SNAPSHOT.jar')).Hash
            $release = "$optimizer $forest $stamp $jar"
            if ($round -eq 1) { $firstRelease = $release }
            if ($optimizer -ne $bundle.checkpoint -or $release -ne $firstRelease -or
                @(Get-ChildItem -LiteralPath $profiles -Filter '*.json').Count -ne 38) {
                throw 'Expected an identical model, middleware and 38 fresh profiles for every round.'
            }
            & $python -u (Join-Path $evalDir 'job_final.py') $file --round $round
            $code = $LASTEXITCODE
            # The capture CLI also returns 1 for complete schedules containing timeouts.
            $data = Get-Content -LiteralPath $file -Raw | ConvertFrom-Json
            if ($code -notin 0,1 -or !$data.finished_utc -or $data.round -ne $round -or $data.pairs.Count -ne 113) {
                throw "Incomplete capture in round $round"
            }
            $bad = @($data.pairs | Where-Object {
                $_.result -eq 'different' -or $_.postgres.status -notin 'ok','timeout' -or
                $_.optimized.status -notin 'ok','timeout'
            })
            if ($bad.Count) { throw "Review round $round before continuing. Unexpected output for $($bad.id -join ', ')" }
            Write-Host "Finished round $round at $($data.finished_utc)"
        } finally {
            & $launch -Action Stop
        }
    }
} finally {
    $env:LOCALAPPDATA = $original
}
