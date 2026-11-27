# Shared helpers for driving the tablet from Windows (PowerShell 5.1).
# Dot-source:  . .\tools\windows\dev.ps1
# The device serial is read from the gitignored config/device.local.conf in the
# WSL checkout and is never printed (Mask). Set BOOKOS_REPO if the checkout is
# not at \\wsl.localhost\debian\home\bookos\BookOS.
# Continue: adb/fastboot print progress on stderr; failures are checked explicitly.
$ErrorActionPreference = 'Continue'
$PT = "$env:LOCALAPPDATA\Android\Sdk\platform-tools"
$ADB = "$PT\adb.exe"; $FB = "$PT\fastboot.exe"
$S = if ($env:BOOKOS_WORK) { $env:BOOKOS_WORK } else { Join-Path $env:TEMP 'bookos-work' }
New-Item -ItemType Directory -Force $S | Out-Null
$REPO = if ($env:BOOKOS_REPO) { $env:BOOKOS_REPO } else { '\\wsl.localhost\debian\home\bookos\BookOS' }
$EXP = (Select-String -Path "$REPO\config\device.local.conf" -Pattern '^BOOKOS_DEVICE_SERIAL=(.+)$').Matches[0].Groups[1].Value.Trim()
if (-not $EXP) { throw "no expected serial in config" }

function Mask([string]$t) { if ($t) { $t.Replace($EXP, '<serial>') } }

function AdbGate {
    $got = ((& $ADB get-serialno 2>$null) | Out-String).Trim()
    if ($got -ne $EXP) { throw "adb identity gate failed" }
    $p = ((& $ADB -s $EXP shell getprop ro.product.vendor.device) | Out-String).Trim()
    if ($p -ne 'yunluo') { throw "adb product gate failed: $p" }
}

# Run a local POSIX script on the device as adb shell (LF endings).
function AdbScript([string]$file) {
    (Get-Content -Raw $file) -replace "`r`n", "`n" | Set-Content -NoNewline -Encoding ascii "$file.lf"
    Push-Location C:\
    try { $o = cmd /c "`"$ADB`" -s $EXP shell sh -s < `"$file.lf`"" 2>&1 } finally { Pop-Location }
    Mask ($o | Out-String)
}

# Native stderr lines arrive as ErrorRecords in PS 5.1; stringify each one.
function FbRun { (& $FB -s $EXP @args 2>&1) | ForEach-Object { "$_" } | Out-String }
function FbVar([string]$name) {
    $o = FbRun getvar $name
    if ($o -match "(?m)^$([regex]::Escape($name)):\s*(.*)$") { $Matches[1].Trim() } else { "<none>" }
}

# Full gate before any fastboot write. Never write slot B, preloader, lk, GPT,
# nvram/nvdata or userdata.
function FbGate {
    $list = (& $FB devices 2>&1 | Out-String)
    if ($list -notmatch [regex]::Escape($EXP)) { throw "fastboot identity gate failed (device not listed)" }
    $g = [ordered]@{
        product = FbVar 'product'; unlocked = FbVar 'unlocked'; 'is-userspace' = FbVar 'is-userspace'
        'current-slot' = FbVar 'current-slot'; 'slot-count' = FbVar 'slot-count'
        'unbootable:a' = FbVar 'slot-unbootable:a'; 'successful:a' = FbVar 'slot-successful:a'; 'retry:a' = FbVar 'slot-retry-count:a'
        'unbootable:b' = FbVar 'slot-unbootable:b'; 'successful:b' = FbVar 'slot-successful:b'; 'retry:b' = FbVar 'slot-retry-count:b'
    }
    Write-Host (($g.GetEnumerator() | ForEach-Object { "{0}={1}" -f $_.Key, $_.Value }) -join '  ')
    if ($g.product -ne 'yunluo') { throw "gate: product" }
    if ($g.unlocked -ne 'yes') { throw "gate: not unlocked" }
    if ($g.'is-userspace' -eq 'yes') { throw "gate: in fastbootd userspace" }
    if ($g.'slot-count' -ne '2') { throw "gate: slot-count" }
    $g
}

function WaitFor([scriptblock]$cond, [int]$seconds, [string]$what) {
    $t = 0
    while ($t -lt $seconds) { if (& $cond) { return $true }; Start-Sleep 5; $t += 5 }
    Write-Output "timeout waiting for $what after ${seconds}s"; return $false
}
