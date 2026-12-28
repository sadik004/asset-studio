<#
.SYNOPSIS
    Real-time 2-way sync: Local (E:\Asset) <-> Google Drive (G:\My Drive\Asset).
    - Drive -> Local (/E /XO /FFT): anything Web Gemini writes in G:\My Drive\Asset appears in E:\Asset.
    - Local -> Drive (/E /XO /FFT): anything written in E:\Asset appears in G:\My Drive\Asset for Gemini.
    Never deletes files (no /MIR, no /PURGE). Skips cache/temp/Google shortcut files.
#>
param(
    [string]$LocalRoot = "E:\Asset",
    [string]$DriveRoot = "G:\My Drive\Asset",
    [int]$IntervalSeconds = 2,
    [string]$LogFile = "$env:TEMP\asset_gdrive_sync.log",
    [switch]$Once
)

$ErrorActionPreference = "Continue"

$ExcludeDirs = @(".git", ".venv", "__pycache__", ".pytest_cache", "node_modules", ".next", "_archive")
$ExcludeFiles = @("*.gdoc", "*.gsheet", "*.gslides", "*.gform", "*.gsite", "*.gdraw", "desktop.ini", "*.tmp", "~$*")

$mutex = $null
if (-not $Once) {
    $createdNew = $false
    $mutex = New-Object System.Threading.Mutex($true, "Local\AssetGDriveSync", [ref]$createdNew)
    if (-not $createdNew) {
        $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
        Add-Content -Path $LogFile -Value "[$ts] Another instance of AssetGDriveSync is already running. Exiting."
        exit 0
    }
}

try {
    foreach ($dir in @($LocalRoot, $DriveRoot)) {
        if (-not (Test-Path -LiteralPath $dir)) {
            New-Item -ItemType Directory -Path $dir -Force | Out-Null
        }
    }

    $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    Add-Content -Path $LogFile -Value "[$ts] Starting 2-way sync: $LocalRoot <-> $DriveRoot (every ${IntervalSeconds}s, once=$Once)"

    do {
        if ((Test-Path -LiteralPath $LocalRoot) -and (Test-Path -LiteralPath $DriveRoot)) {
            # 1) Pull: Google Drive -> Local
            $null = & robocopy $DriveRoot $LocalRoot /E /XO /FFT /XD $ExcludeDirs /XF $ExcludeFiles /R:1 /W:1 /NP /NFL /NDL /NJH /NJS
            $pullCode = $LASTEXITCODE

            # 2) Push: Local -> Google Drive
            $null = & robocopy $LocalRoot $DriveRoot /E /XO /FFT /XD $ExcludeDirs /XF $ExcludeFiles /R:1 /W:1 /NP /NFL /NDL /NJH /NJS
            $pushCode = $LASTEXITCODE

            if (($pullCode -band 1) -or ($pushCode -band 1) -or ($pullCode -ge 8) -or ($pushCode -ge 8)) {
                $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
                Add-Content -Path $LogFile -Value "[$ts] Sync activity: pull_exit=$pullCode push_exit=$pushCode"
            }
        }
        else {
            $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
            Add-Content -Path $LogFile -Value "[$ts] WARN: path missing (local=$(Test-Path -LiteralPath $LocalRoot), drive=$(Test-Path -LiteralPath $DriveRoot))"
        }

        if (-not $Once) {
            Start-Sleep -Seconds $IntervalSeconds
        }
    } while (-not $Once)
}
finally {
    if ($null -ne $mutex) {
        try { $mutex.ReleaseMutex() } catch {}
        $mutex.Dispose()
    }
}
