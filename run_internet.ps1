$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$monitor = Join-Path $root 'monitor'
$python = (Get-Command python -ErrorAction Stop).Source
$venvPython = Join-Path $monitor '.venv\Scripts\python.exe'

if (-not (Test-Path $venvPython)) {
    & $python -m venv (Join-Path $monitor '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python environment.' }
}
& $venvPython -m pip install -r (Join-Path $monitor 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Could not install the server requirements.' }

$cloudflared = Get-Command cloudflared.exe -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -First 1
if (-not $cloudflared) {
    $packageRoot = Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages'
    $cloudflared = Get-ChildItem $packageRoot -Directory -Filter 'Cloudflare.cloudflared_*' -ErrorAction SilentlyContinue |
        ForEach-Object { Join-Path $_.FullName 'cloudflared.exe' } |
        Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $cloudflared) {
    $winget = Get-Command winget.exe -ErrorAction SilentlyContinue
    if (-not $winget) { throw 'Install Cloudflare Tunnel (cloudflared) and run this file again.' }
    & $winget.Source install --id Cloudflare.cloudflared --exact --scope user `
        --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) { throw 'Could not install cloudflared.' }
    $packageRoot = Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages'
    $cloudflared = Get-ChildItem $packageRoot -Directory -Filter 'Cloudflare.cloudflared_*' |
        ForEach-Object { Join-Path $_.FullName 'cloudflared.exe' } |
        Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $cloudflared) { throw 'cloudflared installed, but its executable was not found.' }
}

$listener = Get-NetTCPConnection -LocalPort 5000 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
$serverProcess = $null
if (-not $listener) {
    $outLog = Join-Path $monitor 'server.log'
    $errLog = Join-Path $monitor 'server-error.log'
    $serverProcess = Start-Process -FilePath $venvPython -ArgumentList @('-u', 'server.py') `
        -WorkingDirectory $monitor -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput $outLog -RedirectStandardError $errLog
    Start-Sleep -Seconds 3
    if ($serverProcess.HasExited) { throw "Server failed to start. See $errLog" }
}

$tunnelOut = Join-Path $monitor 'tunnel.log'
$tunnelErr = Join-Path $monitor 'tunnel-error.log'
$tunnelProcess = $null
try {
    $tunnelProcess = Start-Process -FilePath $cloudflared `
        -ArgumentList @('tunnel', '--url', 'https://127.0.0.1:5000', '--no-tls-verify') `
        -WindowStyle Hidden -PassThru -RedirectStandardOutput $tunnelOut -RedirectStandardError $tunnelErr

    Write-Host 'Starting a temporary public HTTPS tunnel. Keep this window open.'
    $backend = ''
    for ($i = 0; $i -lt 60 -and -not $backend; $i++) {
        Start-Sleep -Seconds 1
        if ($tunnelProcess.HasExited) { throw "Tunnel failed. See $tunnelErr" }
        $logText = (Get-Content $tunnelOut, $tunnelErr -Raw -ErrorAction SilentlyContinue) -join "`n"
        $match = [regex]::Match($logText, 'https://[a-z0-9-]+\.trycloudflare\.com')
        if ($match.Success) { $backend = $match.Value }
    }
    if (-not $backend) { throw "Tunnel URL did not appear. See $tunnelErr" }

    $page = "$backend/phone"
    Write-Host "Waiting for the public recorder to become reachable at $page"
    $ready = $false
    while (-not $ready) {
        if ($tunnelProcess.HasExited) { throw "Tunnel stopped. See $tunnelErr" }
        try {
            $response = Invoke-WebRequest -UseBasicParsing -Uri $page -TimeoutSec 8 -ErrorAction Stop
            $ready = $response.StatusCode -eq 200 -and $response.Content.Contains('id="cam"')
        } catch { $ready = $false }
        if (-not $ready) { Start-Sleep -Seconds 5 }
    }
    $token = (Get-Content (Join-Path $monitor 'secrets.json') -Raw | ConvertFrom-Json).token
    $page += '#token=' + [uri]::EscapeDataString($token)
    Write-Host "Public dashboard: $backend/"
    Write-Host "Phone recorder: $backend/phone"
    Write-Host 'Opening the phone recorder in your browser.'
    Write-Host 'The tunnel URL changes each time this script starts.'
    Start-Process $page
    while (-not $tunnelProcess.HasExited) { Start-Sleep -Seconds 2 }
}
finally {
    if ($tunnelProcess -and -not $tunnelProcess.HasExited) { Stop-Process -Id $tunnelProcess.Id -Force }
    if ($serverProcess -and -not $serverProcess.HasExited) { Stop-Process -Id $serverProcess.Id -Force }
}
