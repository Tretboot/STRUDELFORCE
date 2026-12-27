# win_capture.ps1 - Window screenshot helper for tools/emu_capture.
# Captures the window of a process (by PID or process name) as PNG via
# Graphics.CopyFromScreen. No SendKeys, no keystrokes; foreground is only
# forced with -BringToFront. Exit codes: 0 ok, 2 no window, 3 bad rect.
param(
    [int]$TargetPid = 0,
    [string]$ProcName = "",
    [string]$OutDir = ".",
    [string]$Name = "shot",
    [switch]$BringToFront,
    [switch]$ProbeOnly
)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public class W32Cap {
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
}
"@
$proc = $null
if ($TargetPid -gt 0) {
    $proc = Get-Process -Id $TargetPid -ErrorAction SilentlyContinue
} elseif ($ProcName) {
    $proc = Get-Process $ProcName -ErrorAction SilentlyContinue |
            Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
}
if (-not $proc -or $proc.MainWindowHandle -eq 0) { Write-Output "NO_WIN"; exit 2 }
if ($BringToFront) {
    [W32Cap]::SetForegroundWindow($proc.MainWindowHandle) | Out-Null
    Start-Sleep -Milliseconds 900
}
$r = New-Object W32Cap+RECT
[W32Cap]::GetWindowRect($proc.MainWindowHandle, [ref]$r) | Out-Null
$w = $r.Right - $r.Left
$h = $r.Bottom - $r.Top
if ($w -le 0 -or $h -le 0) { Write-Output "BAD_RECT ${w}x${h}"; exit 3 }
if ($ProbeOnly) {
    Write-Output ("PROBE_OK {0}x{1} title='{2}'" -f $w, $h, $proc.MainWindowTitle)
    exit 0
}
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$bmp = New-Object System.Drawing.Bitmap $w, $h
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($r.Left, $r.Top, 0, 0, $bmp.Size)
$path = Join-Path $OutDir ($Name + ".png")
$bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
Write-Output ("CAPTURED {0} {1}x{2}" -f $path, $w, $h)