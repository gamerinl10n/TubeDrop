$ErrorActionPreference = 'Stop'
Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class WindowTest {
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern bool IsWindowEnabled(IntPtr h);
  [DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr h,int x,int y,int w,int ht,bool paint);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h,out Rect r);
  public struct Rect { public int Left,Top,Right,Bottom; }
}
'@
$exe = (Resolve-Path dist/TubeDrop/TubeDrop.exe).Path
$boot = Start-Process -FilePath $exe -PassThru
try {
  $until = (Get-Date).AddSeconds(45)
  do {
    Start-Sleep -Milliseconds 300
    $ui = Get-Process -Name TubeDrop -ErrorAction SilentlyContinue |
      Where-Object { $_.Path -eq $exe -and $_.MainWindowHandle -ne 0 } |
      Select-Object -First 1
  } until ($ui -or $boot.HasExited -or (Get-Date) -gt $until)
  if (!$ui) { throw "No application window" }
  Start-Sleep -Seconds 1
  $ui.Refresh()
  $h = $ui.MainWindowHandle
  if ($ui.MainWindowTitle -notmatch 'TubeDrop' -or ![WindowTest]::IsWindowVisible($h) -or ![WindowTest]::IsWindowEnabled($h)) {
    throw "Missing or blocked main window"
  }
  $r = [WindowTest+Rect]::new()
  if (![WindowTest]::GetWindowRect($h,[ref]$r)) { throw "Initial window bounds unavailable" }
  $initial = $r.Right - $r.Left
  Write-Host "Initial width: $initial"
  $widths = @([int]($initial - 90), [int]($initial - 20))
  $prev = $initial
  foreach ($w in $widths) {
    if (![WindowTest]::MoveWindow($h,10,10,$w,800,$true)) { throw "MoveWindow failed" }
    $deadline = (Get-Date).AddSeconds(10)
    do {
      Start-Sleep -Milliseconds 300
      $ui.Refresh()
      if (![WindowTest]::GetWindowRect($h,[ref]$r)) { throw 'Window bounds unavailable' }
      $actual = $r.Right - $r.Left
      $enabled = [WindowTest]::IsWindowEnabled($h)
      $responsive = $ui.Responding
      $moved = ($actual - $prev) * ($w - $prev) -gt 0
    } until (($moved -and $responsive -and $enabled) -or (Get-Date) -gt $deadline)
    Write-Host "Target=$w width=$actual previous=$prev responsive=$responsive enabled=$enabled"
    if (!$moved -or !$responsive -or !$enabled) { throw "Window did not resize or respond" }
    $prev = $actual
    Write-Host "Visible and responsive: $($ui.MainWindowTitle) width $actual"
  }
  if (!$ui.CloseMainWindow() -or !$boot.WaitForExit(15000) -or $boot.ExitCode -ne 0) {
    throw "Application failed to close cleanly"
  }
  Write-Host "Clean exit"
} finally {
  if (!$boot.HasExited) { $boot.Kill($true) }
}
