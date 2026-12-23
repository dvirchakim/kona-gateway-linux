# Read the boot area of the SPI NOR (SPL, U-Boot, env) over the serial console and verify it.
# Read-only for the flash. Run with the gateway sitting at the U-Boot# prompt.
param([string]$Port = 'COM3', [int]$Length = 0x180000)

$p = New-Object System.IO.Ports.SerialPort $Port,115200,'None',8,'One'
$p.ReadBufferSize = 1MB
$p.Open()

function Invoke-UBoot([string]$cmd, [int]$timeout = 120) {
    $p.DiscardInBuffer()
    foreach ($ch in $cmd.ToCharArray()) { $p.Write([string]$ch); Start-Sleep -Milliseconds 4 }
    $p.Write("`r")
    $sb = New-Object System.Text.StringBuilder
    $sw = [Diagnostics.Stopwatch]::StartNew()
    while ($sw.Elapsed.TotalSeconds -lt $timeout) {
        $c = $p.ReadExisting()
        if ($c) {
            [void]$sb.Append($c)
            $tail = $sb.ToString([Math]::Max(0, $sb.Length - 16), [Math]::Min(16, $sb.Length))
            if ($tail.EndsWith('U-Boot# ')) { return $sb.ToString() }
        }
        Start-Sleep -Milliseconds 20
    }
    throw "Timed out on: $cmd"
}

function Get-Crc32([byte[]]$data) {
    $table = New-Object 'uint32[]' 256
    for ($i = 0; $i -lt 256; $i++) {
        [uint32]$c = $i
        for ($k = 0; $k -lt 8; $k++) {
            if ($c -band 1) { $c = [uint32](3988292384 -bxor ($c -shr 1)) } else { $c = $c -shr 1 }
        }
        $table[$i] = $c
    }
    [uint32]$crc = 4294967295
    foreach ($b in $data) { $crc = $table[($crc -bxor $b) -band 255] -bxor ($crc -shr 8) }
    '{0:x8}' -f [uint32]($crc -bxor 4294967295)
}

try {
    # The gateway can reboot at any moment, which scrambles RAM. So each block is re-read from
    # flash just before it is copied, and a block counts only if no reboot happened meanwhile.
    function Test-Reboot([string]$text) {
        if ($text -match 'U-Boot SPL') { "$((Get-Date).ToString('HH:mm:ss')) gateway rebooted" | Out-Host; return $true }
        $false
    }
    function Get-FlashCrc {
        $t = (Invoke-UBoot 'sf probe 0:0') + (Invoke-UBoot ('sf read 0x82000000 0x0 0x{0:x}' -f $Length)) +
             (Invoke-UBoot ('crc32 0x82000000 0x{0:x}' -f $Length))
        if ((Test-Reboot $t) -or $t -notmatch '==>\s*([0-9a-f]{8})') { return $null }
        $Matches[1]
    }
    # Whole-area checksum: accept it once two separate reads agree.
    $want = $null; $seen = @{}
    for ($n = 0; $n -lt 8 -and -not $want; $n++) {
        $c = Get-FlashCrc
        if ($c) { if ($seen[$c]) { $want = $c } else { $seen[$c] = $true } }
    }
    if (-not $want) { throw 'No two flash reads agreed' }
    "flash CRC32 $want"

    $data = New-Object 'byte[]' $Length
    $chunk = 0x4000
    $retries = 0
    for ($off = 0; $off -lt $Length; $off += $chunk) {
        for ($try = 1; ; $try++) {
            $pre = (Invoke-UBoot 'sf probe 0:0') + (Invoke-UBoot ('sf read 0x82000000 0x{0:x} 0x{1:x}' -f $off, $chunk))
            $ref = Invoke-UBoot ('crc32 0x82000000 0x{0:x}' -f $chunk)
            $text = Invoke-UBoot ('md.b 0x82000000 0x{0:x}' -f $chunk)
            $rows = [regex]::Matches($text, '(?m)^([0-9a-f]{8}):((?: [0-9a-f]{2}){16}) ')
            if (-not (Test-Reboot ($pre + $ref + $text)) -and $rows.Count -eq $chunk / 16) {
                $block = New-Object 'byte[]' $chunk
                $i = 0
                foreach ($row in $rows) {
                    foreach ($h in $row.Groups[2].Value.Trim().Split(' ')) { $block[$i++] = [Convert]::ToByte($h, 16) }
                }
                if ($ref -match '==>\s*([0-9a-f]{8})' -and $Matches[1] -eq (Get-Crc32 $block)) { break }
            }
            $retries++
            "$((Get-Date).ToString('HH:mm:ss')) retry at 0x{0:x}" -f $off
            if ($try -ge 5) { throw ('Block at 0x{0:x} failed 5 times' -f $off) }
        }
        [Array]::Copy($block, 0, $data, $off, $chunk)
        '{0:P0} retries={1}' -f (($off + $chunk) / $Length), $retries
    }

    $got = Get-Crc32 $data
    $out = Join-Path $PSScriptRoot 'nor-boot-backup.bin'
    [IO.File]::WriteAllBytes($out, $data)
    if ($got -ne $want) { throw "CRC MISMATCH: gateway $want, file $got" }
    "OK: $out ($Length bytes, CRC32 $got matches the gateway)"
}
finally { $p.Close() }
