# LyricFloat v5.3 - Native Windows System Tray Icon
param([int]$ParentPid = 0)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'SilentlyContinue'

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

function Send-Cmd([string]$cmd) {
    try {
        [Console]::Out.WriteLine($cmd)
        [Console]::Out.Flush()
    } catch {}
}

$bmp = New-Object System.Drawing.Bitmap(32, 32)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
$g.Clear([System.Drawing.Color]::Transparent)

$bgBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(255, 15, 23, 42))
$ringPen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(255, 34, 197, 94), 2.5)
$g.FillEllipse($bgBrush, 2, 2, 28, 28)
$g.DrawEllipse($ringPen, 2, 2, 28, 28)

$noteBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(255, 74, 222, 128))
$font = New-Object System.Drawing.Font("Segoe UI Symbol", 15, [System.Drawing.FontStyle]::Bold)
$sf = New-Object System.Drawing.StringFormat
$sf.Alignment = [System.Drawing.StringAlignment]::Center
$sf.LineAlignment = [System.Drawing.StringAlignment]::Center
$rect = New-Object System.Drawing.RectangleF(0, 1, 32, 31)
$g.DrawString([char]0x266A, $font, $noteBrush, $rect, $sf)
$g.Dispose()

$hIcon = $bmp.GetHicon()
$icon = [System.Drawing.Icon]::FromHandle($hIcon)

$tray = New-Object System.Windows.Forms.NotifyIcon
$tray.Icon = $icon
$tray.Text = "LyricFloat v5.3 — Bấm trái để Bật/Ẩn lời"
$tray.Visible = $true

$menu = New-Object System.Windows.Forms.ContextMenuStrip

$miToggle = $menu.Items.Add("Bật / Ẩn lời nhạc")
$miToggle.Add_Click({ Send-Cmd "toggle_hide" })

$miGallery = $menu.Items.Add("Kho nhân vật & hoạt ảnh...")
$miGallery.Add_Click({ Send-Cmd "open_gallery" })

$miSources = $menu.Items.Add("Nguồn nhạc & Lời (Mọi app)...")
$miSources.Add_Click({ Send-Cmd "open_sources" })

$miResize = $menu.Items.Add("Chỉnh kích cỡ khung (kéo viền)")
$miResize.Add_Click({ Send-Cmd "toggle_resize" })

$miLock = $menu.Items.Add("Khóa / Mở khóa xuyên chuột")
$miLock.Add_Click({ Send-Cmd "toggle_lock" })

$miSearch = $menu.Items.Add("Tìm lời / Nạp file .lrc...")
$miSearch.Add_Click({ Send-Cmd "open_search" })

$menu.Items.Add("-") | Out-Null

$miRandomNow = $menu.Items.Add("Đổi ngẫu nhiên nhân vật ngay")
$miRandomNow.Add_Click({ Send-Cmd "random_pack" })

$miToggleRandom = $menu.Items.Add("Bật / Tắt tự đổi khi sang bài mới")
$miToggleRandom.Add_Click({ Send-Cmd "toggle_random_mascot" })

$miNextPack = $menu.Items.Add("Đổi nhân vật tiếp theo")
$miNextPack.Add_Click({ Send-Cmd "next_pack" })

$miMascot = $menu.Items.Add("Bật / Tắt nhân vật pixel")
$miMascot.Add_Click({ Send-Cmd "toggle_mascot" })

$mi3D = $menu.Items.Add("Đổi kiểu chữ 3D")
$mi3D.Add_Click({ Send-Cmd "cycle_3d" })

$miReset = $menu.Items.Add("Đưa về góc nhỏ mặc định")
$miReset.Add_Click({ Send-Cmd "reset_corner" })

$menu.Items.Add("-") | Out-Null

$miQuit = $menu.Items.Add("Thoát LyricFloat")
$miQuit.Add_Click({
    Send-Cmd "quit_app"
    $tray.Visible = $false
    [System.Windows.Forms.Application]::Exit()
})

$tray.ContextMenuStrip = $menu

$tray.Add_MouseClick({
    param($sender, $e)
    if ($e.Button -eq [System.Windows.Forms.MouseButtons]::Left) {
        Send-Cmd "toggle_hide"
    }
})

$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 900
$timer.Add_Tick({
    if ($ParentPid -gt 0) {
        $p = Get-Process -Id $ParentPid -ErrorAction SilentlyContinue
        if (-not $p) {
            $timer.Stop()
            $tray.Visible = $false
            $tray.Dispose()
            [System.Windows.Forms.Application]::Exit()
        }
    }
})
$timer.Start()

[System.Windows.Forms.Application]::Run()
$tray.Visible = $false
$tray.Dispose()
