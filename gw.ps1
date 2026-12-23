# Run shell commands on the gateway's test Linux over the serial console.
param([string[]]$Commands, [string]$Port = 'COM3', [int]$TimeoutSec = 30)
$p = New-Object System.IO.Ports.SerialPort $Port,115200,'None',8,'One'
$p.ReadBufferSize = 1MB
$p.Open()
$null = $p.ReadExisting()
foreach ($cmd in $Commands) {
    # The marker is split so the echoed command line does not match it.
    $line = "$cmd; echo __DO''NE__"
    foreach ($ch in $line.ToCharArray()) { $p.Write([string]$ch); Start-Sleep -Milliseconds 2 }
    $p.Write("`r")
    $buf = ''
    $sw = [Diagnostics.Stopwatch]::StartNew()
    while ($sw.Elapsed.TotalSeconds -lt $TimeoutSec -and $buf -notmatch '__DONE__\r?\n' -and $buf -notmatch 'U-Boot') {
        $buf += $p.ReadExisting(); Start-Sleep -Milliseconds 40
    }
    $buf -replace '__DONE__', ''
    if ($buf -match 'U-Boot') { "*** the gateway reset ***"; break }
}
$p.Close()
