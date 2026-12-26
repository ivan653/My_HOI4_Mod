param(
    [switch]$NoLaunch,
    [string]$IconPath = (Join-Path $PSScriptRoot "prykarpattia_hoi4.ico")
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $IconPath)) {
    throw "Icon file not found: $IconPath"
}

$IconPath = (Resolve-Path $IconPath).Path

Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;

public static class Win32IconHelper
{
    public const int WM_SETICON = 0x0080;
    public const int ICON_SMALL = 0;
    public const int ICON_BIG = 1;
    public const uint IMAGE_ICON = 1;
    public const uint LR_LOADFROMFILE = 0x00000010;
    public const uint SM_CXICON = 11;
    public const uint SM_CYICON = 12;
    public const uint SM_CXSMICON = 49;
    public const uint SM_CYSMICON = 50;

    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern IntPtr LoadImage(IntPtr hInst, string lpszName, uint uType, int cxDesired, int cyDesired, uint fuLoad);

    [DllImport("user32.dll")]
    public static extern int GetSystemMetrics(int nIndex);

    [DllImport("user32.dll", SetLastError = true)]
    public static extern IntPtr SendMessageTimeout(IntPtr hWnd, uint Msg, IntPtr wParam, IntPtr lParam, uint fuFlags, uint uTimeout, out IntPtr lpdwResult);

    [DllImport("user32.dll")]
    public static extern bool IsWindow(IntPtr hWnd);

    [DllImport("user32.dll")]
    public static extern bool DestroyIcon(IntPtr hIcon);

    public static bool ApplyIcon(IntPtr hWnd, IntPtr hBig, IntPtr hSmall)
    {
        if (hWnd == IntPtr.Zero || !IsWindow(hWnd)) return false;
        IntPtr res;
        if (hBig != IntPtr.Zero)
            SendMessageTimeout(hWnd, WM_SETICON, (IntPtr)ICON_BIG, hBig, 0x0002, 2000, out res);
        if (hSmall != IntPtr.Zero)
            SendMessageTimeout(hWnd, WM_SETICON, (IntPtr)ICON_SMALL, hSmall, 0x0002, 2000, out res);
        return true;
    }
}
"@

$bigW = [Win32IconHelper]::GetSystemMetrics(11)
$bigH = [Win32IconHelper]::GetSystemMetrics(12)
$smallW = [Win32IconHelper]::GetSystemMetrics(49)
$smallH = [Win32IconHelper]::GetSystemMetrics(50)

$hBig = [Win32IconHelper]::LoadImage([IntPtr]::Zero, $IconPath, 1, $bigW, $bigH, 0x10)
$hSmall = [Win32IconHelper]::LoadImage([IntPtr]::Zero, $IconPath, 1, $smallW, $smallH, 0x10)

if ($hBig -eq [IntPtr]::Zero -and $hSmall -eq [IntPtr]::Zero) {
    throw "Failed to load icon via Win32 LoadImage: $IconPath"
}

try {
    $existing = Get-Process -Name "hoi4" -ErrorAction SilentlyContinue
    if (-not $existing -and -not $NoLaunch) {
        Start-Process "steam://rungameid/394360"
    }

    # Wait up to 10 minutes for HOI4 (Paradox launcher may stay open first)
    $deadline = (Get-Date).AddMinutes(10)
    $appliedHwnds = @{}
    $everSawGame = $false

    while ($true) {
        $procs = Get-Process -Name "hoi4" -ErrorAction SilentlyContinue
        if ($procs) {
            $everSawGame = $true
            foreach ($p in $procs) {
                $hwnd = $p.MainWindowHandle
                if ($hwnd -ne [IntPtr]::Zero) {
                    $key = $hwnd.ToInt64()
                    if (-not $appliedHwnds.ContainsKey($key)) {
                        if ([Win32IconHelper]::ApplyIcon($hwnd, $hBig, $hSmall)) {
                            $appliedHwnds[$key] = $true
                        }
                    } else {
                        # Re-apply periodically in case game resets window icon during mode switch
                        [void][Win32IconHelper]::ApplyIcon($hwnd, $hBig, $hSmall)
                    }
                }
            }
            Start-Sleep -Seconds 2
        } elseif ($everSawGame) {
            # Game closed cleanly
            break
        } elseif ((Get-Date) -gt $deadline) {
            break
        } else {
            Start-Sleep -Milliseconds 500
        }
    }
}
finally {
    if ($hBig -ne [IntPtr]::Zero) { [void][Win32IconHelper]::DestroyIcon($hBig) }
    if ($hSmall -ne [IntPtr]::Zero) { [void][Win32IconHelper]::DestroyIcon($hSmall) }
}
