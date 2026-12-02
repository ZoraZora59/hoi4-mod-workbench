#Requires -Version 5.1
<#
.SYNOPSIS
Runs a bounded, hidden HOI4 1936 startup smoke test. The game may play audio.
.EXAMPLE
.\tools\hoi4_smoke.ps1 -EnabledMods 'mod/fenghuo_generals_local.mod' -Marker 'FHJ: PRC roster initialized'
.EXAMPLE
.\tools\hoi4_smoke.ps1 -Vanilla -Tag GER
.NOTES
Tell the user before invoking this runner. -UserDir asserts the existing launcher profile
location. It does not redirect the game. Supplied descriptors must be installed there.
Omitted mod and DLC arguments keep the current selection. -Vanilla clears only the mod list.
-DisabledDlcs takes regular installed descriptors under dlc/ relative to the game directory. The active
DLC list in the fresh system log must exclude those descriptors' DLC names.
#>
[CmdletBinding(DefaultParameterSetName = 'Current')]
param(
    [Parameter(ParameterSetName = 'Mods', Mandatory)][string[]] $EnabledMods,
    [Parameter(ParameterSetName = 'Vanilla', Mandatory)][switch] $Vanilla,
    [AllowEmptyCollection()][string[]] $DisabledDlcs,
    [ValidatePattern('^[A-Z0-9]{3}$')][string] $Tag = 'PRC',
    [ValidateNotNullOrEmpty()][string] $Marker = 'End RestoreDeviceObjects',
    [ValidateRange(5, 60)][int] $TimeoutSeconds = 60,
    [string] $GameDir = $env:HOI4_GAME_DIR,
    [string] $UserDir = $env:HOI4_USER_DIR,
    [string] $EvidenceRoot = (Join-Path $PSScriptRoot '..\.local\hoi4-smoke')
)
$ErrorActionPreference = 'Stop'
$utf8 = [Text.UTF8Encoding]::new($false)

function Assert-GameAndLauncherClosed {
    $running = @(Get-Process -Name 'hoi4','dowser','Paradox Launcher','Paradox Launcher v2','bootstrapper-v2' -ErrorAction SilentlyContinue)
    if ($running.Count) {
        $names = ($running | ForEach-Object { "$($_.ProcessName) [$($_.Id)]" }) -join ', '
        throw "Smoke test refused: already running: $names."
    }
    $status.steamAppBefore = Get-SteamAppState
    if ($status.steamAppBefore -eq 'running') {
        throw 'Smoke test refused: Steam already reports HOI4 running. Resolve the existing session before retrying.'
    }
}

function Get-SteamAppState {
    if (!(Get-Process -Name 'steam' -ErrorAction SilentlyContinue)) { return 'client closed' }
    try {
        $value = [Microsoft.Win32.Registry]::GetValue(
            'HKEY_CURRENT_USER\Software\Valve\Steam\Apps\394360', 'Running', $null)
        if ($null -eq $value) { return 'unreported' }
        if ($value -eq 0) { return 'idle' }
        if ($value -eq 1) { return 'running' }
    } catch [System.Security.SecurityException] {
        return 'unavailable'
    } catch [UnauthorizedAccessException] {
        return 'unavailable'
    } catch [IO.IOException] {
        return 'unavailable'
    }
    return 'unavailable'
}

function Wait-SteamAppExit {
    $timer = [Diagnostics.Stopwatch]::StartNew()
    $after = Get-SteamAppState
    while ($after -eq 'running' -and $timer.Elapsed.TotalSeconds -lt 15) {
        Start-Sleep -Milliseconds 250
        $after = Get-SteamAppState
    }
    return $after
}

function Read-ConfigBytes([IO.FileStream] $File) {
    $buffer = [IO.MemoryStream]::new()
    try { $File.Position = 0; $File.CopyTo($buffer); return ,$buffer.ToArray() }
    finally { $buffer.Dispose() }
}

function Write-ConfigBytes([IO.FileStream] $File, [byte[]] $Bytes) {
    $File.Position = 0
    $File.Write($Bytes, 0, $Bytes.Length)
    $File.SetLength($Bytes.Length)
    $File.Flush($true)
}

function Get-FreshLog([string] $Path, [string] $Before, [datetime] $Since) {
    if (![IO.File]::Exists($Path) -or [IO.File]::GetLastWriteTimeUtc($Path) -lt $Since) { return }
    try {
        $share = [IO.FileShare]::ReadWrite -bor [IO.FileShare]::Delete
        $stream = [IO.File]::Open($Path, [IO.FileMode]::Open, [IO.FileAccess]::Read, $share)
        try {
            $reader = [IO.StreamReader]::new($stream, $utf8)
            try { $current = $reader.ReadToEnd() }
            finally { $reader.Dispose() }
        } finally { $stream.Dispose() }
    }
    catch [IO.IOException] { return } # Retry while another writer has the file open.
    if ($current.StartsWith($Before, [StringComparison]::Ordinal)) {
        return $current.Substring($Before.Length)
    }
    return $current # The engine truncated or replaced its previous log.
}

function Confirm-GameActivation([string] $SystemLog) {
    $content = @{}
    foreach ($kind in 'Mod','DLC') {
        $count = [regex]::Match($SystemLog, "(?m)\bActive $kind Count:[ \t]*(\d+)[ \t\r]*$")
        if (!$count.Success) { return $false }
        $names = @([regex]::Matches($SystemLog, "(?m)\bActive ${kind}:[ \t]*([^\r\n]+)") | ForEach-Object { $_.Groups[1].Value.Trim() })
        if ($names.Count -ne [int]$count.Groups[1].Value) { return $false }
        $content[$kind] = $names
    }

    $status.activeModCount = $content.Mod.Count
    $status.activeMods = $content.Mod
    $status.activeDlcCount = $content.DLC.Count
    $status.activeDlcs = $content.DLC
    if ($status.activeModCount -ne $status.expectedMods.Count) {
        throw "Engine loaded $($status.activeModCount) mods, expected $($status.expectedMods.Count)."
    }
    if (Compare-Object -ReferenceObject $status.expectedMods -DifferenceObject $status.activeMods -CaseSensitive) {
        throw 'Engine mod names differ from the selected descriptors.'
    }
    $unexpected = @($status.expectedDisabledDlcs | Where-Object { $_ -in $status.activeDlcs })
    if ($unexpected.Count) {
        throw "Engine still loaded requested disabled DLC: $($unexpected -join ', ')."
    }
    return $true
}

$run = Join-Path $EvidenceRoot ("{0:yyyyMMddTHHmmssfffZ}-{1}" -f [datetime]::UtcNow, [guid]::NewGuid().ToString('N').Substring(0,8))
$run = [IO.Directory]::CreateDirectory($run).FullName
$statusPath = Join-Path $run 'status.json'
$status = [ordered]@{
    startedUtc = [datetime]::UtcNow.ToString('o'); tag = $Tag; marker = $Marker
    processId = $null; processStartedUtc = $null; executable = $null; exited = $null
    steamAppBefore = $null; steamAppAfter = $null
    stopMethod = $null; exitCode = $null; markerObserved = $false
    expectedMods = @(); activeModCount = $null; activeMods = @()
    expectedDisabledDlcs = @(); activeDlcCount = $null; activeDlcs = @()
    freshLogs = @(); config = 'untouched'; result = 'preparing'; errors = @()
}
function Save-SmokeStatus {
    [IO.File]::WriteAllText($statusPath, ($status | ConvertTo-Json -Depth 4), $utf8)
}

$lock = [Threading.Mutex]::new($false, 'Local\HOI4GuardedSmoke')
$locked = $false
$boot = $null
$configChanged = $false
$baseline = @{}
$logFolder = $null
try {
    try { $locked = $lock.WaitOne(0) } catch [Threading.AbandonedMutexException] { $locked = $true }
    if (!$locked) { throw 'Another guarded smoke test is active.' }
    Assert-GameAndLauncherClosed
    $resolve = @'
import json, os, sys
sys.path.insert(0, sys.argv[1])
from hoi4 import game_path, user_path
if sys.argv[2] != "-":
    os.environ["HOI4_GAME_DIR"] = sys.argv[2]
os.environ.pop("HOI4_USER_DIR", None)
print(json.dumps([str(game_path()), str(user_path())]))
'@
    $gameArg = if ($GameDir) { $GameDir } else { '-' }
    $paths = $resolve | & py -3.12 -B - $PSScriptRoot $gameArg
    if ($LASTEXITCODE -ne 0) { throw 'Cannot resolve the game and its launcher profile.' }
    $GameDir, $launcherUserDir = $paths | ConvertFrom-Json
    $exe = (Get-Item -LiteralPath (Join-Path $GameDir 'hoi4.exe')).FullName
    $profilePath = (Get-Item -LiteralPath $launcherUserDir).FullName
    if ($UserDir -and (Get-Item -LiteralPath $UserDir).FullName -ne $profilePath) {
        throw "UserDir disagrees with the launcher's profile: $profilePath."
    }
    $logFolder = Join-Path $profilePath 'logs'
    $logNames = 'game.log','system.log','error.log','text.log'
    foreach ($name in $logNames) {
        $path = Join-Path $logFolder $name
        $baseline[$name] = if ([IO.File]::Exists($path)) { [IO.File]::ReadAllText($path) } else { '' }
    }
    $setDlcs = $PSBoundParameters.ContainsKey('DisabledDlcs')
    if ($setDlcs) {
        $dlcRoot = [IO.Path]::GetFullPath((Join-Path $GameDir 'dlc')) + [IO.Path]::DirectorySeparatorChar
        $disabledDlcPaths = @()
        foreach ($dlc in $DisabledDlcs) {
            $descriptorPath = [IO.Path]::GetFullPath((Join-Path $GameDir $dlc))
            if (!$descriptorPath.StartsWith($dlcRoot, [StringComparison]::OrdinalIgnoreCase) -or [IO.Path]::GetExtension($descriptorPath) -ne '.dlc') {
                throw "Unexpected DLC descriptor path: $dlc."
            }
            $descriptor = [IO.File]::ReadAllText($descriptorPath)
            $displayName = [regex]::Match($descriptor, '(?m)^\s*name\s*=\s*"([^"\r\n]+)"')
            if (!$displayName.Success) { throw "DLC descriptor has no display name: $dlc." }
            $status.expectedDisabledDlcs += $displayName.Groups[1].Value
            $relativeDlc = $descriptorPath.Substring($dlcRoot.Length).Replace('\', '/')
            $disabledDlcPaths += "dlc/$relativeDlc"
        }
    }
    $override = $Vanilla -or $EnabledMods -or $setDlcs
    $configPath = Join-Path $profilePath 'dlc_load.json'
    if ($override -or [IO.File]::Exists($configPath)) {
        $access = if ($override) { 'ReadWrite' } else { 'Read' }
        $stream = [IO.File]::Open($configPath, 'Open', $access, 'None')
        try {
            $original = Read-ConfigBytes $stream
            [IO.File]::WriteAllBytes((Join-Path $run 'dlc_load.before.json'), $original)
            $settings = $utf8.GetString($original).TrimStart([char]0xFEFF) | ConvertFrom-Json
            if ($Vanilla -or $EnabledMods) {
                $settings | Add-Member -Force NoteProperty enabled_mods ([string[]]@($EnabledMods | Where-Object { $_ }))
            }
            if ($setDlcs) {
                $settings | Add-Member -Force NoteProperty disabled_dlcs ([string[]]$disabledDlcPaths)
            }
            foreach ($mod in $settings.enabled_mods) {
                if ($mod -notmatch '^mod/[^/\\:*?"<>|]+\.mod$') { throw "Unexpected launcher descriptor path: $mod." }
                $descriptor = [IO.File]::ReadAllText((Join-Path $profilePath $mod))
                $displayName = [regex]::Match($descriptor, '(?m)^\s*name\s*=\s*"([^"\r\n]+)"')
                if (!$displayName.Success) { throw "Descriptor has no display name: $mod." }
                $status.expectedMods += $displayName.Groups[1].Value
            }
            if ($override) {
                $temporary = $utf8.GetBytes(($settings | ConvertTo-Json -Depth 32 -Compress))
                [IO.File]::WriteAllBytes((Join-Path $run 'dlc_load.test.json'), $temporary)
                try { Write-ConfigBytes $stream $temporary }
                catch { Write-ConfigBytes $stream $original; throw }
                $configChanged = $true
                $status.config = 'temporary'
            }
        } finally { $stream.Dispose() }
    }
    Assert-GameAndLauncherClosed
    $since = [datetime]::UtcNow
    $timer = [Diagnostics.Stopwatch]::StartNew()
    # Keep debug logging, but skip HOI4's automatic launch of the error.log editor.
    $arguments = "-debug -suppress_error_log -nofilewatcher -start_tag=$Tag -start_speed=5 -hands_off -auto_run=1936.1.4"
    $boot = Start-Process -FilePath $exe -WorkingDirectory $GameDir -ArgumentList $arguments -WindowStyle Hidden -PassThru
    # Keep the kernel process handle alive until cleanup. Never reopen a PID for termination.
    $status.processId = $boot.Id
    $null = $boot.Handle
    $status.processStartedUtc = $boot.StartTime.ToUniversalTime().ToString('o')
    $status.executable = $boot.MainModule.FileName
    $imageDeadline = $timer.Elapsed.TotalSeconds + 3
    while (!$status.executable -and !$boot.HasExited -and $timer.Elapsed.TotalSeconds -lt $imageDeadline) {
        Start-Sleep -Milliseconds 100
        $boot.Refresh()
        $status.executable = $boot.MainModule.FileName
    }
    if (![string]::Equals($status.executable, $exe, [StringComparison]::OrdinalIgnoreCase)) { throw 'Unexpected launched executable.' }
    $status.result = 'running'
    Save-SmokeStatus
    while ($timer.Elapsed.TotalSeconds -lt ($TimeoutSeconds - 3)) {
        $fresh = Get-FreshLog (Join-Path $logFolder 'game.log') $baseline['game.log'] $since
        if ($fresh -and $fresh.Contains('Start-date: 1936.1.1') -and $fresh.Contains($Marker)) {
            $status.markerObserved = $true
            $system = Get-FreshLog (Join-Path $logFolder 'system.log') $baseline['system.log'] $since
            if (Confirm-GameActivation ([string]$system)) { break }
        }
        if ($boot.HasExited) { throw "Game exited before the 1936 startup and requested marker (exit code $($boot.ExitCode))." }
        Start-Sleep -Milliseconds 250
    }
    if (!$status.markerObserved -or $null -eq $status.activeModCount -or $null -eq $status.activeDlcCount) {
        throw 'Timed out waiting for fresh 1936 startup, requested marker, and complete active mod and DLC evidence.'
    }
} catch {
    $status.errors += $_.Exception.Message
} finally {
    if ($null -ne $boot) {
        try {
            if ($boot.HasExited) {
                $status.stopMethod = 'already exited'
                if ($boot.ExitCode -ne 0) { $status.errors += "Game exited with code $($boot.ExitCode)." }
            } else {
                $status.stopMethod = 'stopped owned process'
                try { $boot.Kill() } catch { if (!$boot.HasExited) { throw } }
            }
            $status.exited = $boot.WaitForExit(3000) -and $boot.HasExited
            if (!$status.exited) { throw "Owned game PID $($boot.Id) did not exit within the cleanup deadline." }
            $status.exitCode = $boot.ExitCode
        } catch { $status.errors += $_.Exception.Message }
        finally { $boot.Dispose() }
    }
    if ($configChanged) {
        try {
            $status.config = 'restore pending'
            if (![IO.File]::Exists($configPath)) {
                $status.config = 'concurrent removal preserved'
                throw 'Launcher playset was removed concurrently. Its original bytes are in the evidence folder.'
            }
            $stream = [IO.File]::Open($configPath, 'Open', 'ReadWrite', 'None')
            try {
                $current = Read-ConfigBytes $stream
                if ([Convert]::ToBase64String($current) -cne [Convert]::ToBase64String($temporary)) {
                    $status.config = 'concurrent change preserved'
                    throw 'Launcher playset changed concurrently. It was left untouched; the original bytes are in the evidence folder.'
                }
                Write-ConfigBytes $stream $original
                if ([Convert]::ToBase64String((Read-ConfigBytes $stream)) -cne [Convert]::ToBase64String($original)) { throw 'Playset restoration verification failed.' }
                $status.config = 'restored and byte-verified'
            } finally { $stream.Dispose() }
        } catch { $status.errors += $_.Exception.Message }
    }
    try {
        if ($null -ne $status.processId) {
            foreach ($name in $logNames) {
                $part = Get-FreshLog (Join-Path $logFolder $name) $baseline[$name] $since
                if ($null -ne $part) {
                    [IO.File]::WriteAllText((Join-Path $run $name), $part, $utf8)
                    $status.freshLogs += $name
                }
            }
        }
    } catch { $status.errors += $_.Exception.Message }
    if ($null -ne $boot) {
        try {
            $status.steamAppAfter = Wait-SteamAppExit
            if ($status.steamAppAfter -eq 'running') {
                throw 'Steam still reports HOI4 running after the cleanup deadline. Check Steam and any remaining processes before retrying.'
            }
        } catch { $status.errors += $_.Exception.Message }
    }
    if ($locked) { $lock.ReleaseMutex() }
    $lock.Dispose()
    $status.result = if ($status.errors.Count) { 'failed' } else { 'passed' }
    $status.finishedUtc = [datetime]::UtcNow.ToString('o')
    Save-SmokeStatus
    Write-Output "$($status.result): PID=$($status.processId) exited=$($status.exited) Steam=$($status.steamAppBefore)->$($status.steamAppAfter) config=$($status.config) evidence=$statusPath"
}
if ($status.errors.Count) { throw ($status.errors -join ' | ') }
