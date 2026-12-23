# Fetch the test Linux over TFTP into RAM and boot it. Writes nothing to the gateway's flash.
# Needs tftp_server.py running and the gateway at the U-Boot# prompt. A power cycle undoes it all.
param([string]$Port = 'COM3', [string]$GatewayIp = '192.168.1.222', [string]$ServerIp = '192.168.1.10',
      [switch]$NoInitrd, [string]$Ramdisk = 'uMini',
      [string]$Kernel = 'uImage', [string]$Dtb = 'kona-test.dtb',
      [switch]$AsNand)  # load and start exactly as the stored boot command does from flash

$p = New-Object System.IO.Ports.SerialPort $Port,115200,'None',8,'One'
$p.ReadBufferSize = 1MB
$p.Open()
$log = Join-Path $PSScriptRoot 'boot-test.log'

function Send-Line([string]$cmd, [string]$until, [int]$timeout = 60) {
    foreach ($ch in $cmd.ToCharArray()) { $p.Write([string]$ch); Start-Sleep -Milliseconds 4 }
    $p.Write("`r")
    $buf = ''
    $sw = [Diagnostics.Stopwatch]::StartNew()
    while ($sw.Elapsed.TotalSeconds -lt $timeout -and $buf -notmatch $until) {
        $buf += $p.ReadExisting()
        Start-Sleep -Milliseconds 30
    }
    Add-Content $log $buf -Encoding utf8
    if ($buf -notmatch $until) { throw "Timed out on '$cmd'. Last output:`n$buf" }
    $buf
}

function Get-File([string]$address, [string]$name) {
    $out = Send-Line "tftpboot $address kona-test/$name" 'U-Boot# ' 240
    if ($out -notmatch 'Bytes transferred = (\d+)') { throw "Transfer of $name failed:`n$out" }
    "$name : $($Matches[1]) bytes"
}

try {
    $p.DiscardInBuffer()
    # The gateway resets about every 3 minutes. Start just after a reset to get the longest run.
    "waiting for the next gateway reset..."
    $buf = ''; $stopped = $false
    $sw = [Diagnostics.Stopwatch]::StartNew()
    while ($buf -notmatch '(?s)U-Boot SPL.*U-Boot# ') {
        if ($sw.Elapsed.TotalSeconds -gt 420) { throw "No reset seen in 420 s. Received:`n$buf" }
        $buf += $p.ReadExisting()
        # Since the install the gateway boots from flash by itself: stop it with Z.
        if (-not $stopped -and $buf -match 'stop autoboot') { $p.Write('Z'); $stopped = $true }
        Start-Sleep -Milliseconds 50
    }
    "reset seen at $((Get-Date).ToString('HH:mm:ss'))"
    $null = Send-Line "setenv ipaddr $GatewayIp" 'U-Boot# '
    $null = Send-Line 'setenv netmask 255.255.255.0' 'U-Boot# '
    $null = Send-Line "setenv serverip $ServerIp" 'U-Boot# '
    if ($AsNand) {
        Get-File '0x80200000' $Kernel
        Get-File '0x80f80000' $Dtb
        $null = Send-Line 'fdt addr 0x80f80000' 'U-Boot# '
        Send-Line 'bootm 0x80200000 - 0x80f80000' 'SURVEY-END ===|end Kernel panic|U-Boot SPL' 180
        return
    }
    Get-File '0x82000000' $Kernel
    Get-File '0x88000000' $Dtb
    $rd = '-'
    if (-not $NoInitrd) { Get-File '0x88080000' $Ramdisk; $rd = '0x88080000' }
    $null = Send-Line 'setenv bootargs console=ttyS0,115200n8 earlycon=uart8250,mmio32,0x44e09000 panic=0' 'U-Boot# '
    # Keep the device tree and initrd where they were loaded.
    $null = Send-Line 'setenv fdt_high 0xffffffff' 'U-Boot# '
    $null = Send-Line 'setenv initrd_high 0xffffffff' 'U-Boot# '
    # bootz is broken in this U-Boot ("Invalid OS"), so use bootm with wrapped images.
    Send-Line "bootm 0x82000000 $rd 0x88000000" 'SURVEY-END ===|end Kernel panic|U-Boot SPL' 180
}
finally { $p.Close() }
