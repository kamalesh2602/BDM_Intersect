#requires -Version 5.1
<#
.SYNOPSIS
    One-command launcher for the Outlet Visit Manager (FastAPI + Vite).

.DESCRIPTION
    Run with:
        powershell -ExecutionPolicy Bypass -File .\run.ps1

    - Verifies Python (3.10+), Node.js (18+) and npm are installed.
    - Fails fast with a clear message if port 8000 or 5173 is already occupied.
    - Creates .venv (at repo root) if missing and installs backend/requirements.txt.
    - Runs npm ci only when frontend dependencies (node_modules / vite) are missing.
    - Imports CSVs (via backend/scripts/import_csv.py) ONLY if the configured DB file does not exist.
      Never deletes, resets or overwrites an existing database.
    - Starts FastAPI on 127.0.0.1:8000 and Vite dev server on 127.0.0.1:5173.
    - Waits for both to respond, opens the app in the default browser, and keeps both running.
    - Stops both server process trees cleanly on Ctrl+C, script exit, or unexpected child exit.

    All paths are resolved relative to this script's directory, not the caller's current directory.
#>

Set-StrictMode -Version 2.0

$ScriptRoot = $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($ScriptRoot)) {
    $ScriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Definition
}
$ScriptRoot = [System.IO.Path]::GetFullPath($ScriptRoot)

$BackendDir  = Join-Path $ScriptRoot 'backend'
$FrontendDir = Join-Path $ScriptRoot 'frontend'
$DataDir     = Join-Path $ScriptRoot 'data'
$VenvDir     = Join-Path $ScriptRoot '.venv'
$VenvPython  = Join-Path $VenvDir 'Scripts\python.exe'
$RequirementsFile = Join-Path $BackendDir 'requirements.txt'
$ImportScript     = Join-Path $BackendDir 'scripts\import_csv.py'
$NodeModulesDir   = Join-Path $FrontendDir 'node_modules'
$ViteJs           = Join-Path $NodeModulesDir 'vite\bin\vite.js'

$BackendPort  = 8000
$FrontendPort = 5173
$AppUrl       = "http://localhost:$FrontendPort"
$BackendUrl   = "http://127.0.0.1:$BackendPort"

$script:BackendProc     = $null
$script:FrontendProc    = $null
$script:LauncherJobObj  = $null

# Windows Job Object with KILL_ON_JOB_CLOSE: whenever this launcher process exits for ANY reason
# (normal finally cleanup, Ctrl+C, console close, crash, or taskkill /F), Windows closes the job
# handle and automatically terminates every process assigned to the job (and their children).
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;

public static class LauncherSignal {
    public static volatile bool StopRequested = false;
}

public static class Win32JobHelper {
    [StructLayout(LayoutKind.Sequential)]
    public struct JOBOBJECT_BASIC_LIMIT_INFORMATION {
        public long PerProcessUserTimeLimit;
        public long PerJobUserTimeLimit;
        public uint LimitFlags;
        public IntPtr MinimumWorkingSetSize;
        public IntPtr MaximumWorkingSetSize;
        public uint ActiveProcessLimit;
        public IntPtr Affinity;
        public uint PriorityClass;
        public uint SchedulingClass;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct IO_COUNTERS {
        public ulong ReadOperationCount;
        public ulong WriteOperationCount;
        public ulong OtherOperationCount;
        public ulong ReadTransferCount;
        public ulong WriteTransferCount;
        public ulong OtherTransferCount;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct JOBOBJECT_EXTENDED_LIMIT_INFORMATION {
        public JOBOBJECT_BASIC_LIMIT_INFORMATION BasicLimitInformation;
        public IO_COUNTERS IoInfo;
        public IntPtr ProcessMemoryLimit;
        public IntPtr JobMemoryLimit;
        public IntPtr PeakProcessMemoryUsed;
        public IntPtr PeakJobMemoryUsed;
    }

    public const int JobObjectExtendedLimitInformation = 9;
    public const uint JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000;

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern IntPtr CreateJobObject(IntPtr lpJobAttributes, string lpName);

    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool SetInformationJobObject(IntPtr hJob, int JobObjectInfoClass, ref JOBOBJECT_EXTENDED_LIMIT_INFORMATION lpJobObjectInfo, int cbJobObjectInfoLength);

    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool QueryInformationJobObject(IntPtr hJob, int JobObjectInfoClass, ref JOBOBJECT_EXTENDED_LIMIT_INFORMATION lpJobObjectInfo, int cbJobObjectInfoLength, IntPtr lpReturnLength);

    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool AssignProcessToJobObject(IntPtr hJob, IntPtr hProcess);

    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool CloseHandle(IntPtr hObject);
}
"@ -ErrorAction Stop

function Initialize-LauncherJobObject {
    if ($env:OS -ne 'Windows_NT') { return [IntPtr]::Zero }
    try {
        # IMPORTANT: assign a separate nested struct variable back to $info.BasicLimitInformation.
        # ($info.BasicLimitInformation.LimitFlags = ... in PowerShell mutates a temporary value-type copy and is lost!)
        $bl = New-Object Win32JobHelper+JOBOBJECT_BASIC_LIMIT_INFORMATION
        $bl.LimitFlags = [Win32JobHelper]::JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        $info = New-Object Win32JobHelper+JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        $info.BasicLimitInformation = $bl

        $size = [Runtime.InteropServices.Marshal]::SizeOf($info)
        $job = [Win32JobHelper]::CreateJobObject([IntPtr]::Zero, $null)
        if ($job -eq [IntPtr]::Zero) { return [IntPtr]::Zero }

        $ok = [Win32JobHelper]::SetInformationJobObject($job, [Win32JobHelper]::JobObjectExtendedLimitInformation, [ref]$info, $size)
        if (-not $ok) {
            [void][Win32JobHelper]::CloseHandle($job)
            return [IntPtr]::Zero
        }

        # Read back from the OS to verify KILL_ON_JOB_CLOSE (0x2000) is really set on the kernel object.
        $check = New-Object Win32JobHelper+JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        $qok = [Win32JobHelper]::QueryInformationJobObject($job, [Win32JobHelper]::JobObjectExtendedLimitInformation, [ref]$check, $size, [IntPtr]::Zero)
        $mask = ($check.BasicLimitInformation.LimitFlags -band [Win32JobHelper]::JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE)
        if (-not $qok -or $mask -eq 0) {
            [void][Win32JobHelper]::CloseHandle($job)
            return [IntPtr]::Zero
        }
        return $job
    } catch {
        return [IntPtr]::Zero
    }
}

function Add-ProcessToLauncherJob {
    param([System.Diagnostics.Process]$Process)
    if ($null -eq $script:LauncherJobObj -or $script:LauncherJobObj -eq [IntPtr]::Zero) { return }
    if ($null -eq $Process) { return }
    try {
        [void][Win32JobHelper]::AssignProcessToJobObject($script:LauncherJobObj, $Process.Handle)
    } catch {
        # Non-fatal: try/finally taskkill cleanup still covers Ctrl+C and script exit.
    }
}

function Write-Step {
    param([string]$Message)
    Write-Host ""
    Write-Host ("==> " + $Message) -ForegroundColor Cyan
}

function Get-PortOwnerInfo {
    param([int]$Port)
    $owners = @()
    try {
        $conns = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
        $pids = $conns | Select-Object -ExpandProperty OwningProcess -Unique
        foreach ($procId in $pids) {
            if ($procId -and $procId -ne 0) {
                $p = Get-Process -Id $procId -ErrorAction SilentlyContinue
                if ($p) {
                    $owners += ("PID {0} ({1})" -f $procId, $p.ProcessName)
                } else {
                    $owners += ("PID {0}" -f $procId)
                }
            }
        }
    } catch {
        # Fall back to socket probe below if Get-NetTCPConnection is unavailable.
    }

    # Socket probe catches anything still listening that Get-NetTCPConnection missed.
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect('127.0.0.1', $Port, $null, $null)
        $signaled = $iar.AsyncWaitHandle.WaitOne(400, $false)
        if ($signaled -and $client.Connected) {
            $client.EndConnect($iar)
            if ($owners.Count -eq 0) { $owners += 'an active TCP listener on 127.0.0.1' }
        }
    } catch {
        if ($owners.Count -eq 0 -and $_.Exception.Message -match 'refused') {
            # Connection refused means nothing is listening on loopback; ignore.
        }
    } finally {
        $client.Close()
    }
    return $owners
}

function Assert-PortsFree {
    param([int[]]$Ports)
    $conflicts = @()
    foreach ($port in $Ports) {
        $owners = @(Get-PortOwnerInfo -Port $port)
        if ($owners.Count -gt 0) {
            $label = if ($port -eq $BackendPort) { 'FastAPI backend' } elseif ($port -eq $FrontendPort) { 'Vite frontend' } else { 'service' }
            $conflicts += ("  - Port {0} ({1}) is already in use by {2}" -f $port, $label, ($owners -join ', '))
        }
    }
    if ($conflicts.Count -gt 0) {
        Write-Host ""
        Write-Host "ERROR: Cannot start Outlet Visit Manager because required port(s) are occupied:" -ForegroundColor Red
        foreach ($line in $conflicts) { Write-Host $line -ForegroundColor Red }
        Write-Host ""
        Write-Host ("This launcher requires port {0} (FastAPI) and port {1} (Vite)." -f $BackendPort, $FrontendPort) -ForegroundColor Yellow
        Write-Host "Close the program using those port(s), or stop a previously started instance of this app (or another run.ps1 window), then re-run:" -ForegroundColor Yellow
        Write-Host "  powershell -ExecutionPolicy Bypass -File .\run.ps1" -ForegroundColor Yellow
        Write-Host "No running processes were stopped and no files were changed by this check." -ForegroundColor Yellow
        throw ("Required port(s) are already in use (see details above). Free port {0} and port {1}, then run run.ps1 again." -f $BackendPort, $FrontendPort)
    }
}

function Stop-ChildProcesses {
    if ($null -eq $script:BackendProc -and $null -eq $script:FrontendProc) {
        return
    }
    Write-Host ""
    Write-Host "==> Shutting down backend and frontend servers..." -ForegroundColor Cyan
    foreach ($entry in @(
        @{ Name = 'Frontend (Vite)';   Proc = $script:FrontendProc },
        @{ Name = 'Backend (FastAPI)'; Proc = $script:BackendProc }
    )) {
        $p = $entry.Proc
        if ($null -eq $p) { continue }
        try {
            $alive = -not $p.HasExited
            if ($alive) {
                # taskkill /T kills the whole process tree (including any child node/python processes).
                cmd /c "taskkill /PID $($p.Id) /T /F >nul 2>&1" | Out-Null
                [void]$p.WaitForExit(5000)
                Write-Host ("  Stopped {0} (PID {1})." -f $entry.Name, $p.Id) -ForegroundColor Green
            } else {
                Write-Host ("  {0} (PID {1}) had already exited." -f $entry.Name, $p.Id)
            }
        } catch {
            Write-Host ("  Note while stopping {0}: {1}" -f $entry.Name, $_.Exception.Message) -ForegroundColor Yellow
        }
    }
    Write-Host "Shutdown complete. Ports $BackendPort and $FrontendPort released." -ForegroundColor Green
}

function Invoke-External {
    param(
        [string]$FilePath,
        [string[]]$Arguments,
        [string]$WorkingDirectory,
        [string]$Description
    )
    Write-Host ("Running: {0} {1}" -f $FilePath, ($Arguments -join ' ')) -ForegroundColor DarkGray
    Push-Location $WorkingDirectory
    try {
        # Keep ErrorActionPreference Continue for native commands so stderr warnings (e.g. npm) do not become terminating errors.
        $prevEap = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        & $FilePath @Arguments
        $exitCode = $LASTEXITCODE
        $ErrorActionPreference = $prevEap
    } finally {
        Pop-Location
    }
    if ($exitCode -ne 0) {
        throw ("{0} failed with exit code {1}." -f $Description, $exitCode)
    }
}

try {
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host " Outlet Visit Manager - One-Command Launcher" -ForegroundColor Cyan
    Write-Host (" Repository: {0}" -f $ScriptRoot) -ForegroundColor Cyan
    Write-Host "============================================================" -ForegroundColor Cyan

    # 1. Check prerequisites: Python (3.10+), Node.js (18+), npm.
    $script:LauncherJobObj = Initialize-LauncherJobObject

    # Deterministic Ctrl+C / Ctrl+Break handling on Windows PowerShell 5.1:
    # Without this, Ctrl+C during Start-Sleep can cancel only the sleep or leave the -File loop running.
    # Marking $e.Cancel = $true stops abrupt interruption and lets our loop exit cleanly through finally.
    $script:CancelKeyDelegate = [System.ConsoleCancelEventHandler]{
        param($sender, $eventArgs)
        $eventArgs.Cancel = $true
        [LauncherSignal]::StopRequested = $true
    }
    try {
        [System.Console]::add_CancelKeyPress($script:CancelKeyDelegate)
    } catch {
        # Job Object + finally cleanup still apply if console events are unavailable.
    }

    Write-Step "Checking prerequisites (Python, Node.js, npm)..."
    $pythonExe = $null
    $pythonPrefixArgs = @()

    $pyCmd = Get-Command python -ErrorAction SilentlyContinue
    if ($pyCmd) {
        $candidate = if ($pyCmd.Source) { $pyCmd.Source } else { $pyCmd.Name }
        $prevEap = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        $verOut = & $candidate --version 2>$null
        $verOk = ($LASTEXITCODE -eq 0) -and ("$verOut" -match 'Python\s+3\.')
        $ErrorActionPreference = $prevEap
        if ($verOk) { $pythonExe = $candidate }
    }
    if (-not $pythonExe) {
        $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
        if ($pyLauncher) {
            $cand = if ($pyLauncher.Source) { $pyLauncher.Source } else { $pyLauncher.Name }
            $prevEap = $ErrorActionPreference
            $ErrorActionPreference = 'Continue'
            $verOut = & $cand -3 --version 2>$null
            $verOk = ($LASTEXITCODE -eq 0) -and ("$verOut" -match 'Python\s+3\.')
            $ErrorActionPreference = $prevEap
            if ($verOk) {
                $pythonExe = $cand
                $pythonPrefixArgs = @('-3')
            }
        }
    }
    if (-not $pythonExe) {
        throw "Python 3 was not found on PATH (or 'python' opened the Microsoft Store alias). Install Python 3.10+ from https://www.python.org/downloads/ (check 'Add python.exe to PATH'), then reopen PowerShell and re-run run.ps1."
    }

    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $pyVerText = (& $pythonExe @pythonPrefixArgs -c "import sys; print('%d.%d.%d' % sys.version_info[:3])") | Select-Object -Last 1
    & $pythonExe @pythonPrefixArgs -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"
    $pyVerExit = $LASTEXITCODE
    $ErrorActionPreference = $prevEap
    if ($pyVerExit -ne 0) {
        throw ("Python 3.10 or newer is required (found Python {0}). Please install Python 3.10+ and ensure it is first on PATH." -f $pyVerText)
    }
    Write-Host ("  Python:  {0} ({1})" -f $pyVerText, $pythonExe) -ForegroundColor Green

    $nodeCmd = Get-Command node -ErrorAction SilentlyContinue
    if (-not $nodeCmd) {
        throw "Node.js was not found on PATH. Install Node.js 18+ LTS from https://nodejs.org/, reopen PowerShell, and re-run run.ps1."
    }
    $nodeExe = if ($nodeCmd.Source) { $nodeCmd.Source } else { $nodeCmd.Name }
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $nodeVer = (& $nodeExe --version) | Select-Object -Last 1
    $nodeVerExit = $LASTEXITCODE
    $ErrorActionPreference = $prevEap
    if ($nodeVerExit -ne 0 -or -not $nodeVer) {
        throw "Unable to run 'node --version'. Please repair or reinstall Node.js 18+."
    }
    $nodeMajor = 0
    if ("$nodeVer" -match '^v?(\d+)\.') { $nodeMajor = [int]$Matches[1] }
    if ($nodeMajor -lt 18) {
        throw ("Node.js 18 or newer is required for Vite 5 (found {0}). Please install Node.js 18+ LTS and reopen PowerShell." -f $nodeVer)
    }
    Write-Host ("  Node.js: {0} ({1})" -f $nodeVer, $nodeExe) -ForegroundColor Green

    $npmCmd = Get-Command npm.cmd -ErrorAction SilentlyContinue
    if (-not $npmCmd) { $npmCmd = Get-Command npm -ErrorAction SilentlyContinue }
    if (-not $npmCmd) {
        throw "npm was not found on PATH (it normally ships with Node.js). Please reinstall Node.js 18+ LTS including npm, reopen PowerShell, and re-run run.ps1."
    }
    $npmPath = if ($npmCmd.Source) { $npmCmd.Source } else { $npmCmd.Name }
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $npmVer = (& $npmPath --version) | Select-Object -Last 1
    $npmVerExit = $LASTEXITCODE
    $ErrorActionPreference = $prevEap
    if ($npmVerExit -ne 0 -or -not $npmVer) {
        throw "Unable to run 'npm --version'. Please repair or reinstall Node.js + npm."
    }
    Write-Host ("  npm:     {0} ({1})" -f $npmVer, $npmPath) -ForegroundColor Green

    # 11. Detect occupied ports before doing long installs (and again just before starting servers).
    Assert-PortsFree -Ports @($BackendPort, $FrontendPort)

    # 2 & 3. Create backend virtual environment if missing and install requirements.
    Write-Step "Preparing backend virtual environment and requirements..."
    if (-not (Test-Path $VenvPython)) {
        Write-Host ("Creating virtual environment at {0} ..." -f $VenvDir)
        Invoke-External -FilePath $pythonExe -Arguments ($pythonPrefixArgs + @('-m', 'venv', $VenvDir)) -WorkingDirectory $ScriptRoot -Description 'python -m venv'
        if (-not (Test-Path $VenvPython)) {
            throw ("Virtual environment creation did not produce {0}." -f $VenvPython)
        }
    } else {
        Write-Host ("Virtual environment already exists: {0} (reusing)" -f $VenvDir)
    }
    Invoke-External -FilePath $VenvPython -Arguments @('-m', 'pip', 'install', '--disable-pip-version-check', '-r', $RequirementsFile) -WorkingDirectory $BackendDir -Description 'pip install -r requirements.txt'

    # 4. Run npm ci when frontend dependencies are missing.
    Write-Step "Checking frontend dependencies..."
    if (-not (Test-Path $NodeModulesDir) -or -not (Test-Path $ViteJs)) {
        Write-Host "Frontend dependencies missing - running npm ci..."
        Invoke-External -FilePath $npmPath -Arguments @('ci') -WorkingDirectory $FrontendDir -Description 'npm ci'
    } else {
        Write-Host "Frontend dependencies found (node_modules/vite present) - skipping npm ci." -ForegroundColor Green
    }

    # 5. Initialize/import CSV data only when the configured database does not exist.
    Write-Step "Checking SQLite database..."
    $configuredDb = $env:OVM_DB_PATH
    if ([string]::IsNullOrWhiteSpace($configuredDb)) {
        $DbPath = [System.IO.Path]::GetFullPath((Join-Path $BackendDir 'outlet_visit_manager.db'))
    } elseif ([System.IO.Path]::IsPathRooted($configuredDb)) {
        $DbPath = [System.IO.Path]::GetFullPath($configuredDb)
    } else {
        # db.py resolves relative OVM_DB_PATH from the backend process working directory.
        $DbPath = [System.IO.Path]::GetFullPath((Join-Path $BackendDir $configuredDb))
    }
    # Pin the absolute DB path for both import and uvicorn child processes (script-scoped env only).
    $env:OVM_DB_PATH = $DbPath

    if (-not (Test-Path $DbPath)) {
        Write-Host ("Database does not exist at {0}" -f $DbPath)
        Write-Host "Running backend/scripts/import_csv.py to initialize schema and import CSV data..."
        Invoke-External -FilePath $VenvPython -Arguments @($ImportScript, '--data-dir', $DataDir, '--db-path', $DbPath) -WorkingDirectory $BackendDir -Description 'CSV import (import_csv.py)'
        if (-not (Test-Path $DbPath)) {
            throw ("CSV import reported success, but database file was not created at {0}." -f $DbPath)
        }
        Write-Host "Database initialized and CSV data imported." -ForegroundColor Green
    } else {
        Write-Host ("Existing database found at {0}" -f $DbPath) -ForegroundColor Green
        Write-Host "Skipping CSV import - existing database will NOT be reset, imported over, or overwritten." -ForegroundColor Green
    }

    # Re-check ports right before launching child servers.
    Assert-PortsFree -Ports @($BackendPort, $FrontendPort)

    # Ensure Vite calls the FastAPI instance on port 8000 unless caller already configured VITE_API_BASE.
    if ([string]::IsNullOrWhiteSpace($env:VITE_API_BASE)) {
        $env:VITE_API_BASE = 'http://localhost:8000'
    }

    # 6 & 7. Start FastAPI on 8000 and Vite on 5173.
    Write-Step "Starting backend (FastAPI) on port $BackendPort and frontend (Vite) on port $FrontendPort..."
    $script:BackendProc = Start-Process -FilePath $VenvPython `
        -ArgumentList '-m uvicorn app.main:app --host 127.0.0.1 --port 8000' `
        -WorkingDirectory $BackendDir -PassThru -NoNewWindow

    $script:FrontendProc = Start-Process -FilePath $nodeExe `
        -ArgumentList ("`"{0}`" --host 127.0.0.1 --port 5173 --strictPort" -f $ViteJs) `
        -WorkingDirectory $FrontendDir -PassThru -NoNewWindow

    Add-ProcessToLauncherJob -Process $script:BackendProc
    Add-ProcessToLauncherJob -Process $script:FrontendProc
    if ($null -ne $script:LauncherJobObj -and $script:LauncherJobObj -ne [IntPtr]::Zero) {
        Write-Host ("  Process cleanup guard active (Job Object verified; PID(s) {0}, {1} protected)." -f $script:BackendProc.Id, $script:FrontendProc.Id) -ForegroundColor DarkGray
    }

    Write-Host ("  FastAPI PID: {0}" -f $script:BackendProc.Id)
    Write-Host ("  Vite PID:    {0}" -f $script:FrontendProc.Id)

    # Wait for readiness, then open browser (8).
    Write-Step "Waiting for servers to become ready..."
    $deadline = (Get-Date).AddSeconds(90)

    while ((Get-Date) -lt $deadline) {
        if ($script:BackendProc.HasExited) { throw ("Backend process exited unexpectedly (exit code {0})." -f $script:BackendProc.ExitCode) }
        $ready = $false
        try {
            $h = Invoke-RestMethod -Uri "$BackendUrl/health" -TimeoutSec 3 -ErrorAction Stop
            if ($h.status -eq 'ok') { $ready = $true }
        } catch { $ready = $false }
        if ($ready) { break }
        Start-Sleep -Milliseconds 500
    }
    if (-not $ready) { throw ("Backend did not become healthy at {0}/health within 90 seconds." -f $BackendUrl) }
    Write-Host ("  Backend healthy: {0}/health (database: {1})" -f $BackendUrl, $h.database) -ForegroundColor Green

    $frontReady = $false
    while ((Get-Date) -lt $deadline) {
        if ($script:FrontendProc.HasExited) { throw ("Frontend process exited unexpectedly (exit code {0})." -f $script:FrontendProc.ExitCode) }
        try {
            $resp = Invoke-WebRequest -Uri "http://127.0.0.1:$FrontendPort/" -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
            if ($resp.StatusCode -eq 200) { $frontReady = $true }
        } catch { $frontReady = $false }
        if ($frontReady) { break }
        Start-Sleep -Milliseconds 500
    }
    if (-not $frontReady) { throw "Frontend did not respond on http://127.0.0.1:$FrontendPort within timeout." }
    Write-Host ("  Frontend ready: http://127.0.0.1:{0}" -f $FrontendPort) -ForegroundColor Green

    try {
        Start-Process $AppUrl | Out-Null
        Write-Host ("Opened application in default browser: {0}" -f $AppUrl) -ForegroundColor Green
    } catch {
        Write-Host ("Could not open browser automatically ({0}). Please open {1} manually." -f $_.Exception.Message, $AppUrl) -ForegroundColor Yellow
    }

    # 9. Keep running until user stops launcher (Ctrl+C) or a child exits unexpectedly.
    Write-Host ""
    Write-Host "============================================================" -ForegroundColor Green
    Write-Host " Application is running!" -ForegroundColor Green
    Write-Host (" Frontend : {0}  (also http://127.0.0.1:{1})" -f $AppUrl, $FrontendPort) -ForegroundColor Green
    Write-Host (" Backend  : {0}  (docs at {1}/docs)" -f $BackendUrl, $BackendUrl) -ForegroundColor Green
    Write-Host " Press Ctrl+C in this window to stop both servers cleanly." -ForegroundColor Yellow
    Write-Host "============================================================" -ForegroundColor Green

    while ($true) {
        if ([LauncherSignal]::StopRequested) {
            Write-Host ""
            Write-Host "Ctrl+C / Ctrl+Break signal received. Stopping both servers cleanly..." -ForegroundColor Yellow
            break
        }
        if ($script:BackendProc.HasExited) {
            Write-Host ("WARNING: Backend process exited unexpectedly (exit code {0}). Stopping frontend too." -f $script:BackendProc.ExitCode) -ForegroundColor Red
            break
        }
        if ($script:FrontendProc.HasExited) {
            Write-Host ("WARNING: Frontend process exited unexpectedly (exit code {0}). Stopping backend too." -f $script:FrontendProc.ExitCode) -ForegroundColor Red
            break
        }
        Start-Sleep -Milliseconds 400
    }
}
catch {
    Write-Host ""
    Write-Host ("ERROR: {0}" -f $_.Exception.Message) -ForegroundColor Red
    exit 1
}
finally {
    Stop-ChildProcesses
}
