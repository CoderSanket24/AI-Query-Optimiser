param(
    [ValidateSet('Start','Status','Token','Merkle','Stop')][string]$Action = 'Start',
    [ValidateSet('8080','18080')][int]$MiddlewarePort = 8080,
    [ValidateRange(1,65535)][int]$DatabasePort = 5432,
    [ValidatePattern('^[a-zA-Z0-9][a-zA-Z0-9_.-]*$')][string]$DatabaseContainer = 'ai_optimizer_db',
    [switch]$OriginalJobProfiles
)
$ErrorActionPreference = 'Stop'
$base = Join-Path $env:LOCALAPPDATA 'JoinSenseGuideDemo'
$sessionFile = Join-Path $base 'session.json'
$python = Join-Path $env:USERPROFILE 'anaconda3\envs\venv\python.exe'
$monitor = 'http://127.0.0.1:5173/api/security/query-monitor'
$verify = Join-Path $PSScriptRoot 'tools\audit_verify.py'

function Get-DemoProcess($entry) {
    $proc = Get-Process -Id $entry.id -ErrorAction SilentlyContinue
    if ($proc -and $proc.StartTime.ToUniversalTime().Ticks.ToString() -eq $entry.started) { $proc }
}
function Get-DemoToken {
    (Import-Clixml (Join-Path $session.dir 'admin.xml')).GetNetworkCredential().Password
}
function Invoke-Python {
    & $python @args
    if ($LASTEXITCODE -ne 0) { throw "Python command failed (exit $LASTEXITCODE)." }
}
function Start-ServiceProcess($name,$exe,$arguments,$cwd) {
    $proc = Start-Process -FilePath $exe -ArgumentList $arguments -WorkingDirectory $cwd -WindowStyle Hidden -PassThru -RedirectStandardOutput "$dir\$name.log" -RedirectStandardError "$dir\$name.err"
    $services.Add(@{name=$name; id=$proc.Id; started=$proc.StartTime.ToUniversalTime().Ticks.ToString()})
}
function Show-Status {
    $status = Invoke-RestMethod $monitor -Headers @{Authorization="Bearer $(Get-DemoToken)"} -TimeoutSec 5
    Write-Host "Dashboard http://127.0.0.1:5173 | Mode $($status.mode) | Warm-up $($status.warmup) | Threshold $($status.threshold) | Profiles $(@($status.profiles).Count)"
    $status.profiles | Select-Object low,high,samples,score,alert | Format-Table
}

$session = if (Test-Path $sessionFile) { Get-Content $sessionFile -Raw | ConvertFrom-Json }
if ($Action -ne 'Start' -and !$session) { throw 'Start the demo first.' }
switch ($Action) {
    'Status' { Show-Status; return }
    'Token' { Set-Clipboard -Value (Get-DemoToken); Write-Host 'Administrator token copied. Paste it in Security & Audit and load protected status.'; return }
    'Stop' {
        foreach ($entry in $session.services) {
            $proc = Get-DemoProcess $entry
            if ($proc) { Stop-Process -InputObject $proc; $proc.WaitForExit(10000) | Out-Null }
        }
        Write-Host 'Demo services stopped. The database is still available.'
        return
    }
    'Merkle' {
        $snapshot = Invoke-RestMethod "$monitor/audit" -Headers @{Authorization="Bearer $(Get-DemoToken)"}
        $public = Join-Path $session.dir 'audit-keys\audit-public.pem'
        $capture = Join-Path $session.dir ([guid]::NewGuid().ToString('N'))
        New-Item -ItemType Directory $capture | Out-Null
        $trusted = Join-Path $capture 'trusted.json'
        $edited = Join-Path $capture 'edited-copy.json'
        $snapshot | ConvertTo-Json -Depth 10 | Set-Content -Encoding UTF8 $trusted
        Invoke-Python $verify verify --snapshot $trusted --public-key $public
        if ($snapshot.records.Count -lt 3) { Write-Host 'Run the demo queries, then repeat this command to demonstrate an edit to record 3.'; return }
        $snapshot.records[2] += ' DEMO-EDIT'
        $snapshot | ConvertTo-Json -Depth 10 | Set-Content -Encoding UTF8 $edited
        $result = & $python $verify verify --snapshot $edited --public-key $public --trusted $trusted
        $code = $LASTEXITCODE
        $result | Out-Host
        if ($code -ne 1 -or ($result -join ' ') -notmatch 'positions against trusted checkpoint: \[3\]') { throw 'Expected verification to identify record 3.' }
        Write-Host 'PASS: the original verified and the edited copy was detected at record 3.'
        return
    }
}
if ($session -and @($session.services | ForEach-Object { Get-DemoProcess $_ }).Count) {
    Show-Status
    Write-Host 'Existing demo session. Use -Action Stop before starting a fresh baseline.'
    return
}
foreach ($port in 5173,8000,$MiddlewarePort) {
    $probe = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, $port)
    try {
        $probe.Start()
    } catch {
        throw "Port $port is already in use or cannot be reserved: $($_.Exception.Message)"
    } finally {
        if ($probe.Server.IsBound) { $probe.Stop() }
    }
}
$engine = Join-Path $PSScriptRoot 'ai_engine'
$middle = Join-Path $PSScriptRoot 'middleware'
$front = Join-Path $PSScriptRoot 'frontend'
$jar = Join-Path $middle 'target\middleware-0.0.1-SNAPSHOT.jar'
if (!(Test-Path -LiteralPath $python)) { throw 'Set up the Anaconda environment named venv first.' }
if (!(Test-Path -LiteralPath (Join-Path $front 'node_modules\vite\package.json'))) {
    throw 'Install the dashboard dependencies with npm ci --prefix frontend.'
}
# Avoid serving an older EXPLAIN-only JAR after pulling new Java sources.
$built = Get-Item -LiteralPath $jar -ErrorAction SilentlyContinue
$inputs = @(Get-Item -LiteralPath (Join-Path $middle 'pom.xml')) + @(Get-ChildItem -LiteralPath (Join-Path $middle 'src\main') -Recurse -File)
if (!$built -or ($inputs | Where-Object { $_.LastWriteTimeUtc -gt $built.LastWriteTimeUtc } | Select-Object -First 1)) {
    Write-Host 'Building the middleware with the local Maven cache...'
    Push-Location $middle
    try {
        & .\mvnw.cmd -o -DskipTests package
        if ($LASTEXITCODE -ne 0) { throw 'Run .\mvnw.cmd package in middleware once to prepare the Maven cache.' }
    } finally { Pop-Location }
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive = [IO.Compression.ZipFile]::OpenRead($jar)
try {
    if (!$archive.GetEntry('BOOT-INF/classes/com/aioptimizer/middleware/service/CardinalitySearch.class') -or
        !$archive.GetEntry('BOOT-INF/classes/com/aioptimizer/middleware/service/QueryTelemetryService$ResultSetData.class')) {
        throw 'Rebuild the middleware JAR with .\mvnw.cmd package in middleware first.'
    }
} finally { $archive.Dispose() }
$profileDir = Join-Path $base 'job-profiles-v1'
$installer = Join-Path $engine 'eval\job_profiles.py'
if ($OriginalJobProfiles) {
    Invoke-Python $installer --install $profileDir --original-calibration
} else {
    Invoke-Python $installer --install $profileDir
}
$dir = Join-Path $base ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force $dir | Out-Null
$services = New-Object 'System.Collections.Generic.List[object]'
$savedEnv = @{}
function Set-DemoEnv($name,$value) {
    $savedEnv[$name] = [Environment]::GetEnvironmentVariable($name,'Process')
    [Environment]::SetEnvironmentVariable($name,$value,'Process')
}
try {
    $info = docker inspect $DatabaseContainer | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0 -or !$info) { throw "Open Docker Desktop and check the $DatabaseContainer container." }
    if (!$info.State.Running) { docker start $DatabaseContainer; if ($LASTEXITCODE -ne 0) { throw 'Database startup failed.' } }
    $ready = $false
    for ($i=0; $i -lt 30; $i++) {
        docker exec $DatabaseContainer pg_isready -U postgres -d ai_optimizer | Out-Null
        if ($LASTEXITCODE -eq 0) { $ready=$true; break }
        Start-Sleep 1
    }
    if (!$ready) { throw 'Database readiness check failed.' }
    $password = @($info.Config.Env | Where-Object { $_ -like 'POSTGRES_PASSWORD=*' })[0] -replace '^POSTGRES_PASSWORD=',''
    if (!$password) { $password = $env:DB_PASSWORD }
    $token = [guid]::NewGuid().ToString('N')
    $credential = New-Object System.Management.Automation.PSCredential('demo',(ConvertTo-SecureString $token -AsPlainText -Force))
    $credential | Export-Clixml "$dir\admin.xml"
    Push-Location $engine
    try {
        Invoke-Python -m security.create_keys "$dir\feedback"
        Invoke-Python -m security.create_keys "$dir\release-key"
        Invoke-Python -m security.sign_release optimizer checkpoints/ppo_checkpoint_JOB_12f_feedback_candidate.pt "$dir\release" --version 1 --key "$dir\release-key\private.pem"
        Invoke-Python -m security.sign_release forest checkpoints/isolation_forest.pkl "$dir\release" --version 1 --key "$dir\release-key\private.pem"
    } finally { Pop-Location }
    Invoke-Python $verify keys --directory "$dir\audit-keys"
    $settings = @{
        DB_PASSWORD=$password; DB_USERNAME='postgres'; DB_NAME='ai_optimizer'; DB_HOST='127.0.0.1'; DB_PORT="$DatabasePort"; DB_URL="jdbc:postgresql://127.0.0.1:$DatabasePort/ai_optimizer"
        JOINSENSE_ADMIN_TOKEN=$token; JOINSENSE_MONITOR_MODE='observe'; JOINSENSE_MONITOR_THRESHOLD='1'; JOINSENSE_MONITOR_WARMUP='2'; JOINSENSE_MONITOR_STATE="$dir\monitor.json"
        JOINSENSE_AUDIT_DIR="$dir\audit"; JOINSENSE_AUDIT_PRIVATE_KEY="$dir\audit-keys\audit-private.pem"; JOINSENSE_AUDIT_PUBLIC_KEY="$dir\audit-keys\audit-public.pem"
        JOINSENSE_FEEDBACK_PRIVATE_KEY="$dir\feedback\private.pem"; JOINSENSE_FEEDBACK_PUBLIC_KEY="$dir\feedback\public.pem"
        JOINSENSE_PLAN_MODE='measured'; JOINSENSE_PLAN_PROFILES=$profileDir
        JOINSENSE_RELEASE_DIR="$dir\release"; JOINSENSE_RELEASE_STATE="$dir\versions.sqlite"; JOINSENSE_RELEASE_PUBLIC_KEY="$dir\release-key\public.pem"; JOINSENSE_POLICY_MODE='greedy'; JOINSENSE_TRAINING='off'; PYTHONUTF8='1'
    }
    foreach ($s in $settings.GetEnumerator()) { Set-DemoEnv $s.Key $s.Value }
    Start-ServiceProcess 'engine' $python '-m uvicorn main:app --host 127.0.0.1 --port 8000' $engine
    Start-ServiceProcess 'middleware' 'java.exe' "-jar `"$jar`" --server.port=$MiddlewarePort --server.address=127.0.0.1 --spring.profiles.active=demo --optimizer.security.reviewed-templates-only=false" $middle
    $vite = "--input-type=module -e `"import {createServer} from 'vite';const s=await createServer({server:{host:'127.0.0.1',strictPort:true,port:5173,proxy:{'/api':{target:'http://127.0.0.1:$MiddlewarePort'}}}});await s.listen();`""
    Start-ServiceProcess 'frontend' 'node.exe' $vite $front
    $ready=$false
    for ($i=0; $i -lt 90; $i++) {
        foreach ($entry in $services) { if (!(Get-DemoProcess $entry)) { throw "$($entry.name) exited. See logs in $dir." } }
        try {
            $health=Invoke-RestMethod 'http://127.0.0.1:8000/' -TimeoutSec 3
            $headers=@{Authorization="Bearer $token"}
            $status=Invoke-RestMethod $monitor -Headers $headers -TimeoutSec 3
            $initial=Invoke-RestMethod "$monitor/audit" -Headers $headers -TimeoutSec 3
            $page=Invoke-WebRequest 'http://127.0.0.1:5173/' -UseBasicParsing -TimeoutSec 3
        } catch { Start-Sleep 1; continue }
        if (!$health.releases.optimizer.verified -or $health.releases.optimizer.input_dim -ne 12 -or !$health.releases.forest.verified) { throw 'Expected a verified 12-feature policy and forest.' }
        if ($page.Content -notmatch '/src/main.jsx' -or $status.mode -ne 'observe' -or $status.warmup -ne 2 -or $status.threshold -ne 1 -or $status.profiles.Count -ne 0 -or $initial.records.Count -ne 0) { throw 'Unexpected initial demonstration state.' }
        $initial | ConvertTo-Json -Depth 10 | Set-Content -Encoding UTF8 "$dir\initial.json"
        Invoke-Python $verify verify --snapshot "$dir\initial.json" --public-key "$dir\audit-keys\audit-public.pem"
        $ready=$true
        break
    }
    if (!$ready) { throw "Startup timed out. See logs in $dir." }
    $session=@{dir=$dir; services=$services.ToArray()}
    $session | ConvertTo-Json -Depth 5 | Set-Content -Encoding UTF8 $sessionFile
    Write-Host 'Ready at http://127.0.0.1:5173 with an empty baseline. Services will stay running.'
} catch {
    foreach ($entry in $services) { $proc=Get-DemoProcess $entry; if ($proc) { Stop-Process -InputObject $proc } }
    throw
} finally {
    foreach ($name in $savedEnv.Keys) { [Environment]::SetEnvironmentVariable($name,$savedEnv[$name],'Process') }
}
