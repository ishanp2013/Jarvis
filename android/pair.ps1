# Moves files to and from the Jarvis app over the USB cable ("File transfer" mode). No developer options needed.
#   pair.ps1 get <folder>    copies the app's token.txt and uid.txt into <folder>
#   pair.ps1 put <file>      copies <file> into the app's folder
param([string]$Action, [string]$Path)
$shell = New-Object -ComObject Shell.Application
$folder = $shell.Namespace(17).Items() | Where-Object { -not $_.IsFileSystem } | Select-Object -First 1
if (-not $folder) { Write-Output "No phone found. Plug it in, unlock it and choose File transfer."; exit 1 }
foreach ($part in "Internal shared storage", "Android", "data", "com.jarvis.phone", "files") {
    $folder = $folder.GetFolder.Items() | Where-Object { $_.Name -eq $part } | Select-Object -First 1
    if (-not $folder) { Write-Output "Couldn't find '$part' on the phone. Open the Jarvis app once, then try again."; exit 1 }
}
if ($Action -eq "put") {
    $folder.GetFolder.CopyHere($Path, 16)
    $name = [IO.Path]::GetFileNameWithoutExtension($Path)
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
