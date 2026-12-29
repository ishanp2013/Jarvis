$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0].MakeGenericMethod([Windows.Media.Ocr.OcrResult])
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
$in = [Console]::OpenStandardInput(); $out = New-Object IO.StreamWriter([Console]::OpenStandardOutput(), (New-Object Text.UTF8Encoding $false)); $out.AutoFlush = $true
function Read-Exact($n) { $b = New-Object byte[] $n; $o = 0; while ($o -lt $n) { $r = $in.Read($b, $o, $n - $o); if ($r -le 0) { exit }; $o += $r }; , $b }
$out.WriteLine('ready')
while ($true) {
  $h = Read-Exact 8; $w = [BitConverter]::ToInt32($h, 0); $hh = [BitConverter]::ToInt32($h, 4)
  $px = Read-Exact ($w * $hh)
  $buf = [System.Runtime.InteropServices.WindowsRuntime.WindowsRuntimeBufferExtensions]::AsBuffer([byte[]]$px)
  $bmp = [Windows.Graphics.Imaging.SoftwareBitmap]::CreateCopyFromBuffer($buf, [Windows.Graphics.Imaging.BitmapPixelFormat]::Gray8, $w, $hh)
  $t = $asTask.Invoke($null, @($engine.RecognizeAsync($bmp))); $null = $t.Wait(10000)
  $sb = New-Object Text.StringBuilder
  foreach ($l in $t.Result.Lines) { foreach ($k in $l.Words) { $r = $k.BoundingRect; $null = $sb.Append([int]$r.X).Append(',').Append([int]$r.Y).Append(',').Append([int]$r.Width).Append(',').Append([int]$r.Height).Append(',').Append($k.Text).Append([char]9) }; $null = $sb.Append([char]30) }
  $bmp.Dispose(); $out.WriteLine($sb.ToString())
}
