<#
.SYNOPSIS
    Starts The Jane Effect Backend (FastAPI on :8000) and Frontend (Vite on :5173).
.DESCRIPTION
    Compatible with Windows PowerShell 5.1 and PowerShell 7+.
    Validates paths, prevents duplicate service instances, starts the backend via
    backend/start_backend.ps1 and frontend via npm run dev, verifies both endpoints,
    and opens http://localhost:5173 in the default browser while keeping both running.
#>

param(
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"

$RootDir = $PSScriptRoot
if (-not $RootDir) {
    $RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
}

$BackendDir = Join-Path $RootDir "backend"
$FrontendDir = Join-Path $RootDir "frontend"
$BackendScript = Join-Path $BackendDir "start_backend.ps1"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
$BackendHealthUrl = "http://127.0.0.1:8000/api/health"
$FrontendUrl = "http://localhost:5173"

Write-Host "=================================================" -ForegroundColor Red
Write-Host "  THE JANE EFFECT - Unified Local Launcher" -ForegroundColor White
Write-Host "=================================================" -ForegroundColor Red

if (-not (Test-Path -LiteralPath $BackendDir)) {
    Write-Error "Backend directory not found at '$BackendDir'."
    exit 1
}

if (-not (Test-Path -LiteralPath $BackendScript)) {
    Write-Error "Backend startup script not found at '$BackendScript'."
    exit 1
}

if (-not (Test-Path -LiteralPath $VenvPython)) {
    Write-Error "Backend virtual environment not found at '$VenvPython'. Create backend\.venv and install requirements first."
    exit 1
}

if (-not (Test-Path -LiteralPath $FrontendDir)) {
    Write-Error "Frontend directory not found at '$FrontendDir'."
    exit 1
}

if (-not (Test-Path -LiteralPath (Join-Path $FrontendDir "package.json"))) {
    Write-Error "Frontend package.json not found in '$FrontendDir'."
    exit 1
}

if (-not (Test-Path -LiteralPath (Join-Path $FrontendDir "node_modules"))) {
    Write-Error "Frontend node_modules missing in '$FrontendDir'. Run 'npm install' inside frontend first."
    exit 1
}

function Test-PortListening {
    param(
        [string]$HostName,
        [int]$Port
    )
    $client = $null
    try {
        $client = New-Object System.Net.Sockets.TcpClient
        $async = $client.BeginConnect($HostName, $Port, $null, $null)
        $connected = $async.AsyncWaitHandle.WaitOne(400, $false)
        if ($connected -and $client.Connected) {
            $client.EndConnect($async)
            return $true
        }
        return $false
    } catch {
        return $false
    } finally {
        if ($null -ne $client) {
            $client.Close()
        }
    }
}

function Test-HttpOk {
    param([string]$Url)
    try {
        $params = @{
            Uri        = $Url
            TimeoutSec = 2
        }
        if ($PSVersionTable.PSVersion.Major -lt 6) {
            $params["UseBasicParsing"] = $true
        }
        $resp = Invoke-WebRequest @params
        return ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 400)
    } catch {
        return $false
    }
}

# Check Ollama availability (non-fatal: backend falls back to retrieval-only mode)
if (Test-HttpOk -Url "http://127.0.0.1:11434/api/tags") {
    Write-Host "[OK] Ollama local AI server detected on :11434" -ForegroundColor Green
} else {
    Write-Host "[WARN] Ollama not reachable on :11434. Backend will use retrieval-only mode until Ollama starts." -ForegroundColor Yellow
}

$ShellExe = if ($PSVersionTable.PSEdition -eq "Core") { "pwsh.exe" } else { "powershell.exe" }
$BackendProc = $null
$FrontendProc = $null

# 1. Start Backend (prevent duplicate instances)
if ((Test-PortListening -HostName "127.0.0.1" -Port 8000) -or (Test-HttpOk -Url $BackendHealthUrl)) {
    Write-Host "[INFO] Backend already listening on port 8000. Reusing running instance." -ForegroundColor Cyan
} else {
    Write-Host "[START] Launching FastAPI backend via backend\start_backend.ps1 ..." -ForegroundColor White
    $BackendProc = Start-Process -FilePath $ShellExe `
        -ArgumentList "-NoExit", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$BackendScript`"" `
        -WorkingDirectory $BackendDir `
        -PassThru
}

$BackendReady = $false
for ($i = 0; $i -lt 45; $i++) {
    if (Test-HttpOk -Url $BackendHealthUrl) {
        $BackendReady = $true
        break
    }
    if ($null -ne $BackendProc -and $BackendProc.HasExited) {
        Write-Error ("Backend startup process exited prematurely with code {0}. Check backend window or logs." -f $BackendProc.ExitCode)
        exit 1
    }
    Start-Sleep -Milliseconds 800
}

if (-not $BackendReady) {
    Write-Error "Backend failed to respond on $BackendHealthUrl within timeout."
    exit 1
}
Write-Host "[OK] Backend healthy at $BackendHealthUrl" -ForegroundColor Green

# 2. Start Frontend (prevent duplicate instances)
if ((Test-PortListening -HostName "localhost" -Port 5173) -or (Test-PortListening -HostName "127.0.0.1" -Port 5173) -or (Test-HttpOk -Url $FrontendUrl)) {
    Write-Host "[INFO] Frontend already listening on port 5173. Reusing running instance." -ForegroundColor Cyan
} else {
    Write-Host "[START] Launching Vite frontend via npm run dev ..." -ForegroundColor White
    $NpmCmd = Get-Command "npm.cmd" -ErrorAction SilentlyContinue
    $NpmExe = if ($null -ne $NpmCmd) { $NpmCmd.Source } else { "npm.cmd" }
    $FrontendProc = Start-Process -FilePath $NpmExe `
        -ArgumentList "run", "dev", "--", "--host", "localhost", "--port", "5173" `
        -WorkingDirectory $FrontendDir `
        -PassThru
}

$FrontendReady = $false
for ($i = 0; $i -lt 40; $i++) {
    if (Test-HttpOk -Url $FrontendUrl) {
        $FrontendReady = $true
        break
    }
    if ($null -ne $FrontendProc -and $FrontendProc.HasExited) {
        Write-Error ("Frontend startup process exited prematurely with code {0}. Check frontend window or logs." -f $FrontendProc.ExitCode)
        exit 1
    }
    Start-Sleep -Milliseconds 600
}

if (-not $FrontendReady) {
    Write-Error "Frontend failed to respond at $FrontendUrl within timeout."
    exit 1
}

Write-Host "[OK] Frontend available at $FrontendUrl" -ForegroundColor Green

if (-not $NoBrowser) {
    Write-Host "Opening The Jane Effect in default browser..." -ForegroundColor White
    Start-Process $FrontendUrl
}

Write-Host "Both services are running and ready." -ForegroundColor Green
