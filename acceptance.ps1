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
$exe = (Resolve-Path dist/TubeDrop.exe).Path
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
  foreach ($w in 1280,1140) {
    if (![WindowTest]::MoveWindow($h,10,10,$w,800,$true)) { throw "MoveWindow failed" }
    Start-Sleep -Milliseconds 500
    $r = [WindowTest+Rect]::new()
    $ui.Refresh()
    if (![WindowTest]::GetWindowRect($h,[ref]$r) -or
        [Math]::Abs($r.Right-$r.Left-$w) -gt 3 -or !$ui.Responding -or
        ![WindowTest]::IsWindowEnabled($h)) { throw "Resize or response failed at $w" }
    Write-Host "Visible and responsive: $($ui.MainWindowTitle) $w x 800"
  }
  if (!$ui.CloseMainWindow() -or !$boot.WaitForExit(15000) -or $boot.ExitCode -ne 0) {
    throw "Application failed to close cleanly"
  }
  Write-Host "Clean exit"
} finally {
  if (!$boot.HasExited) { $boot.Kill($true) }
}
