# SSH helpers for the tablet (key login through adb forward). Dot-source after dev.ps1.
# Key: %USERPROFILE%\.ssh\bookos_yunluo (never committed). Host keys are pinned in
# $S\bookos_known_hosts; create it once with a verified first connection.
$KEY = "$env:USERPROFILE\.ssh\bookos_yunluo"
$SSHOPT = @('-i', $KEY, '-o', 'IdentitiesOnly=yes', '-o', 'PreferredAuthentications=publickey', '-o', 'BatchMode=yes',
            '-o', 'StrictHostKeyChecking=yes', '-o', "UserKnownHostsFile=$S\bookos_known_hosts", '-o', 'ConnectTimeout=15')
function Fwd { $null = & $ADB -s $EXP forward tcp:2222 tcp:2222 2>&1 }
function Ssh([string]$cmd) { (& ssh.exe @SSHOPT -p 2222 bookos@127.0.0.1 $cmd 2>&1) | ForEach-Object { Mask "$_" } }
function Scp([string]$local, [string]$remote) { (& scp.exe @SSHOPT -P 2222 $local "bookos@127.0.0.1:$remote" 2>&1) | ForEach-Object { Mask "$_" } }
# Run a local script as root on the tablet: copy, then sudo -n sh.
function RootScript([string]$file) {
    (Get-Content -Raw $file) -replace "`r`n", "`n" | Set-Content -NoNewline -Encoding ascii "$file.lf"
    $name = [IO.Path]::GetFileName($file)
    Scp "$file.lf" "/tmp/$name" | Out-Null
    Ssh "sudo -n sh /tmp/$name; rc=`$?; rm -f /tmp/$name; exit `$rc"
}
