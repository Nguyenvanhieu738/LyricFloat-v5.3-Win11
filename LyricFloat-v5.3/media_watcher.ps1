# LyricFloat v5.2 - Universal Windows 11 Media Watcher
# Ho tro moi app phat nhac: Spotify, 汽水音乐 (Soda Music), 网易云音乐 (NetEase), QQ音乐, 酷狗,
# YouTube / YouTube Music, Zing MP3, SoundCloud, Bilibili, Apple Music, VLC, PotPlayer, WMP, foobar2000...
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'SilentlyContinue'

Add-Type -AssemblyName System.Runtime.WindowsRuntime

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and
    $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]

function Await-WinRT($WinRtTask, $ResultType) {
    if ($null -eq $WinRtTask) { return $null }
    try {
        $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
        $netTask = $asTask.Invoke($null, @($WinRtTask))
        $netTask.Wait(2500) | Out-Null
        if ($netTask.IsCompleted -and -not $netTask.IsFaulted) {
            return $netTask.Result
        }
    } catch {}
    return $null
}

[Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType = WindowsRuntime] | Out-Null
[Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties, Windows.Media.Control, ContentType = WindowsRuntime] | Out-Null

function Emit-Json($obj) {
    try {
        $json = $obj | ConvertTo-Json -Compress -Depth 5
        if ($json) {
            $bytes = [System.Text.Encoding]::UTF8.GetBytes($json)
            [Console]::Out.WriteLine([Convert]::ToBase64String($bytes))
            [Console]::Out.Flush()
        }
    } catch {}
}

function Get-FriendlyAppName([string]$appId) {
    $id = ($appId + "").ToLowerInvariant()
    if ($id -match "soda|qishui|luna") { return "汽水音乐 (Soda Music)" }
    if ($id -match "cloudmusic|netease") { return "网易云音乐 (NetEase)" }
    if ($id -match "qqmusic") { return "QQ音乐 (QQ Music)" }
    if ($id -match "kugou") { return "酷狗音乐 (KuGou)" }
    if ($id -match "kwmusic|kuwo") { return "酷我音乐 (KuWo)" }
    if ($id -match "spotify") { return "Spotify" }
    if ($id -match "applemusic|itunes") { return "Apple Music" }
    if ($id -match "chrome") { return "Chrome (Web)" }
    if ($id -match "msedge|edge") { return "Edge (Web)" }
    if ($id -match "firefox") { return "Firefox (Web)" }
    if ($id -match "brave") { return "Brave (Web)" }
    if ($id -match "opera") { return "Opera (Web)" }
    if ($id -match "vlc") { return "VLC Media Player" }
    if ($id -match "potplayer") { return "PotPlayer" }
    if ($id -match "foobar") { return "foobar2000" }
    if ($id -match "musicbee") { return "MusicBee" }
    if ($id -match "aimp") { return "AIMP" }
    if ($id -match "zunemusic|mediaplayer|wmplayer") { return "Windows Media Player" }
    if ($id -match "bilibili") { return "Bilibili" }
    if ($id -match "youtube") { return "YouTube Music" }
    if ($id -match "tidal") { return "TIDAL" }
    if ($id -match "deezer") { return "Deezer" }
    if ($id -match "soundcloud") { return "SoundCloud" }
    if ($appId) {
        $clean = ($appId -split '[\\!.]') | Where-Object { $_ -and $_ -notmatch '^(exe|com|app|microsoft|windows)$' } | Select-Object -First 1
        if ($clean) { return $clean }
    }
    return "Trình phát nhạc"
}

function Get-AppPriority([string]$appId) {
    $id = ($appId + "").ToLowerInvariant()
    if ($id -match "soda|qishui|cloudmusic|qqmusic|kugou|kwmusic|spotify|applemusic|itunes|foobar|musicbee|aimp|tidal|deezer|zunemusic|mediaplayer|wmplayer") { return 20 }
    if ($id -match "vlc|potplayer|mpv") { return 15 }
    if ($id -match "chrome|msedge|edge|firefox|brave|opera|arc") { return 10 }
    return 5
}

$KnownPlayers = @(
    @{ proc = "SodaMusic";       label = "汽水音乐 (Soda Music)" },
    @{ proc = "QishuiMusic";     label = "汽水音乐 (Soda Music)" },
    @{ proc = "cloudmusic";      label = "网易云音乐 (NetEase)" },
    @{ proc = "QQMusic";         label = "QQ音乐 (QQ Music)" },
    @{ proc = "KuGou";           label = "酷狗音乐 (KuGou)" },
    @{ proc = "kwmusic";         label = "酷我音乐 (KuWo)" },
    @{ proc = "foobar2000";      label = "foobar2000" },
    @{ proc = "MusicBee";        label = "MusicBee" },
    @{ proc = "AIMP";            label = "AIMP" },
    @{ proc = "vlc";             label = "VLC Media Player" },
    @{ proc = "PotPlayerMini64"; label = "PotPlayer" },
    @{ proc = "PotPlayerMini";   label = "PotPlayer" }
)

function Get-WindowTitleFallbackSessions() {
    $found = @()
    foreach ($kp in $KnownPlayers) {
        $procs = Get-Process -Name $kp.proc -ErrorAction SilentlyContinue
        foreach ($p in $procs) {
            $wt = ($p.MainWindowTitle + "").Trim()
            if (-not $wt) { continue }
            if ($wt -match '^(汽水音乐|网易云音乐|QQ音乐|酷狗音乐|酷我音乐|VLC media player|PotPlayer|foobar2000|MusicBee|AIMP)$') { continue }
            $found += @{
                appId = "win:" + $kp.proc
                appName = $kp.label
                title = $wt
                artist = ""
                album = ""
                status = "Playing"
                position = 0.0
                duration = 0.0
                lastUpdated = ""
                sampledAt = [DateTimeOffset]::UtcNow.ToString("o")
                priority = 12
                sourceKind = "window_title"
            }
            break
        }
    }
    return $found
}

$manager = $null
for ($i = 0; $i -lt 4 -and -not $manager; $i++) {
    $manager = Await-WinRT ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]::RequestAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager])
    if (-not $manager) { Start-Sleep -Milliseconds 600 }
}

while ($true) {
    try {
        $list = @()
        if ($manager) {
            $sessions = $null
            try { $sessions = $manager.GetSessions() } catch {}
            if ($sessions -and $sessions.Count -gt 0) {
                foreach ($s in $sessions) {
                    $props = Await-WinRT ($s.TryGetMediaPropertiesAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties])
                    $pb = $null
                    $tl = $null
                    try { $pb = $s.GetPlaybackInfo() } catch {}
                    try { $tl = $s.GetTimelineProperties() } catch {}

                    $title = if ($props -and $props.Title) { [string]$props.Title } else { "" }
                    if (-not $title.Trim()) { continue }
                    $artist = if ($props -and $props.Artist) { [string]$props.Artist } else { "" }
                    $album = if ($props -and $props.AlbumTitle) { [string]$props.AlbumTitle } else { "" }
                    $appId = if ($s.SourceAppUserModelId) { [string]$s.SourceAppUserModelId } else { "unknown" }
                    $status = if ($pb -and $pb.PlaybackStatus) { [string]$pb.PlaybackStatus } else { "Unknown" }
                    $pos = if ($tl) { [double]$tl.Position.TotalSeconds } else { 0.0 }
                    $dur = if ($tl) { [double]$tl.EndTime.TotalSeconds } else { 0.0 }
                    $lastUpd = ""
                    try {
                        if ($tl -and $tl.LastUpdatedTime.Year -gt 2000) {
                            $lastUpd = $tl.LastUpdatedTime.ToUniversalTime().ToString("o")
                        }
                    } catch {}

                    $list += @{
                        appId = $appId
                        appName = (Get-FriendlyAppName $appId)
                        title = $title
                        artist = $artist
                        album = $album
                        status = $status
                        position = [math]::Round($pos, 3)
                        duration = [math]::Round($dur, 3)
                        lastUpdated = $lastUpd
                        sampledAt = [DateTimeOffset]::UtcNow.ToString("o")
                        priority = (Get-AppPriority $appId)
                        sourceKind = "gsmtc"
                    }
                }
            }
        }

        $existingNames = @{}
        foreach ($item in $list) { $existingNames[$item.appName] = $true }
        $fallbacks = Get-WindowTitleFallbackSessions
        foreach ($fb in $fallbacks) {
            if (-not $existingNames.ContainsKey($fb.appName)) {
                $list += $fb
            }
        }

        Emit-Json @{
            ok = $true
            hasSession = ($list.Count -gt 0)
            sessions = $list
            sampledAt = [DateTimeOffset]::UtcNow.ToString("o")
        }
    } catch {
        Emit-Json @{ ok = $false; state = "poll_error"; error = [string]$_.Exception.Message }
    }
    Start-Sleep -Milliseconds 600
}
