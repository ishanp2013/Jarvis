# Moves files to and from the Jarvis app over the USB cable ("File transfer" mode). No developer options needed.
#   pair.ps1 get <folder>    copies the app's token.txt and uid.txt into <folder>
#   pair.ps1 put <file>      copies <file> into the app's folder
param([string]$Action, [string]$Path)
$shell = New-Object -ComObject Shell.Application
function Find-Part($from, [string[]]$parts) {
    foreach ($part in $parts) {
        if ($from) { $from = $from.GetFolder.Items() | Where-Object { $_.Name -eq $part } | Select-Object -First 1 }
    }
    $from
}
# The storage is called "Internal shared storage" on some phones and something else on others, so look inside each one.
$devices = @($shell.Namespace(17).Items() | Where-Object { $_.IsFolder -and -not $_.IsFileSystem })
if (-not $devices) { Write-Output "No phone found. Plug it in, unlock it and choose File transfer."; exit 1 }
$storages = @($devices | ForEach-Object { $_.GetFolder.Items() } | Where-Object { $_.IsFolder })
if (-not $storages) { Write-Output "The phone isn't sharing its files. Unlock it and choose File transfer."; exit 1 }
$folder = $storages | ForEach-Object { Find-Part $_ "Android", "data", "com.jarvis.phone", "files" } | Select-Object -First 1
if (-not $folder) { Write-Output "Couldn't find the Jarvis app's folder on the phone. Open the Jarvis app once, then try again."; exit 1 }
if ($Action -eq "put") {
    $name = [IO.Path]::GetFileNameWithoutExtension($Path)
    # one that is still there from last time must not be taken for the new copy
    if ($folder.GetFolder.Items() | Where-Object { $_.Name -eq $name -or $_.Name -eq "$name.json" }) {
        Write-Output "The phone hasn't taken in the last pairing yet. Close the Jarvis app on the phone, open it again, then try again."; exit 1
    }
    $folder.GetFolder.CopyHere($Path, 16)
    foreach ($i in 1..40) {
        Start-Sleep -Milliseconds 500
        if ($folder.GetFolder.Items() | Where-Object { $_.Name -eq $name -or $_.Name -eq "$name.json" }) { exit 0 }
    }
    Write-Output "The file didn't copy to the phone."; exit 1
}
foreach ($name in "token", "uid") {
    $item = $folder.GetFolder.Items() | Where-Object { $_.Name -eq $name -or $_.Name -eq "$name.txt" } | Select-Object -First 1
    if (-not $item) { Write-Output "The app hasn't written $name yet. Open it, wait for 'Ready', then try again."; exit 1 }
    $shell.Namespace($Path).CopyHere($item, 16)
    foreach ($i in 1..40) {
        if ((Get-Item (Join-Path $Path "$name.txt") -ErrorAction SilentlyContinue).Length) { break }
        Start-Sleep -Milliseconds 500
    }
    if (-not (Get-Item (Join-Path $Path "$name.txt") -ErrorAction SilentlyContinue).Length) { Write-Output "Couldn't copy $name."; exit 1 }
}
