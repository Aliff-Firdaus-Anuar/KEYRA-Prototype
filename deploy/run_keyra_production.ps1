<#
.SYNOPSIS
    KEYRA V3 Production Supervisor for Windows PowerShell 5.1.
    Loads .env cleanly without printing secrets, enforces KEYRA_MODE=production,
    and automatically restarts Uvicorn after unexpected exits.
#>
param(
    [string]$BindHost = "127.0.0.1",
    [int]$Port = 8030
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $RepoRoot

$EnvFile = Join-Path $RepoRoot ".env"
if (Test-Path $EnvFile) {
    Get-Content $EnvFile | ForEach-Object {
        $line = $_.Trim()
        if (-not $line -or $line.StartsWith("#")) { return }
        $idx = $line.IndexOf("=")
        if ($idx -gt 0) {
            $key = $line.Substring(0, $idx).Trim()
            $val = $line.Substring($idx + 1).Trim().Trim('"').Trim("'")
            [System.Environment]::SetEnvironmentVariable($key, $val, "Process")
        }
    }
}

$env:KEYRA_MODE = "production"
$env:KEYRA_AUTO_SEED = "0"

$DataRoot = if ($env:KEYRA_DATA_DIR) {
    if ([System.IO.Path]::IsPathRooted($env:KEYRA_DATA_DIR)) { $env:KEYRA_DATA_DIR } else { Join-Path $RepoRoot $env:KEYRA_DATA_DIR }
} else {
    Join-Path (Split-Path $RepoRoot -Parent) "GlenmarieV3Data"
}

$LogsDir = Join-Path $DataRoot "logs"
if (-not (Test-Path $LogsDir)) {
    New-Item -ItemType Directory -Path $LogsDir -Force | Out-Null
}
$ServerLog = Join-Path $LogsDir "server.log"

$PythonExe = if ($env:KEYRA_PYTHON) { $env:KEYRA_PYTHON } else { "python" }
$AppDir = Join-Path $RepoRoot "backend\app"

# Keep the supervisor log bounded: at 50 MB rotate to a timestamped file and keep the newest 5.
# Unbounded growth would eventually fill the data volume and break SQLite writes.
function Rotate-Log([string]$Path, [int]$MaxBytes = 50MB, [int]$Keep = 5) {
    if (-not (Test-Path $Path)) { return }
    if ((Get-Item $Path).Length -lt $MaxBytes) { return }
    $Dir = Split-Path $Path -Parent
    $Leaf = [System.IO.Path]::GetFileNameWithoutExtension($Path)
    $Target = Join-Path $Dir ("{0}-{1}.log" -f $Leaf, (Get-Date).ToString("yyyyMMdd-HHmmss"))
    Move-Item -Path $Path -Destination $Target -Force
    Get-ChildItem -Path $Dir -Filter "$Leaf-*.log" |
        Sort-Object LastWriteTime -Descending |
        Select-Object -Skip $Keep |
        Remove-Item -Force -ErrorAction SilentlyContinue
}

while ($true) {
    Rotate-Log -Path $ServerLog
    $stamp = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    Add-Content -Path $ServerLog -Value "[$stamp] Starting KEYRA V3 production node on http://${BindHost}:${Port}"
    & $PythonExe -m uvicorn main:app --app-dir $AppDir --host $BindHost --port $Port 2>&1 | Add-Content -Path $ServerLog
    $code = $LASTEXITCODE
    $exitStamp = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    Add-Content -Path $ServerLog -Value "[$exitStamp] Uvicorn exited with code $code. Restarting in 5s..."
    Start-Sleep -Seconds 5
}
