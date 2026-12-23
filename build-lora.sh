set -e
proj=$(cd "$(dirname "$0")" && pwd)
cd "$proj"
rm -rf /tmp/lora && cp -r third_party/lora_gateway /tmp/lora && cd /tmp/lora
# Git on Windows checked the files out with CRLF line endings; Linux tools need LF.
find . -type f -exec sed -i 's/\r$//' {} +
# Only board change: the radios are on SPI1 chip select 0 (/dev/spidev1.0).
sed -i 's#^\#define SPI_DEV_PATH    "/dev/spidev0.0"#\#define SPI_DEV_PATH    "/dev/spidev1.0"#' libloragw/src/loragw_spi.native.c
grep -n '^#define SPI_DEV_PATH' libloragw/src/loragw_spi.native.c
python3 "$proj/gps-clock.py" libloragw/src/loragw_gps.c
export CROSS_COMPILE=arm-linux-gnueabihf-
export CC_STATIC="arm-linux-gnueabihf-gcc -static"
make -C libloragw all CC="$CC_STATIC" > build.log 2>&1 || { tail -20 build.log; exit 1; }
make -C util_pkt_logger all CC="$CC_STATIC" >> build.log 2>&1 || { tail -20 build.log; exit 1; }
out=$proj/tftp-root/kona-test
cp util_pkt_logger/util_pkt_logger $out/pktlog
cp libloragw/test_loragw_reg $out/regtest
arm-linux-gnueabihf-strip $out/pktlog $out/regtest
ls -l $out/pktlog $out/regtest
file $out/pktlog | cut -d, -f1-4
ls util_pkt_logger/*.json

# Packet forwarder (Lora-net/packet_forwarder v4.0.1), linked against the driver built above.
rm -rf /tmp/pfwd && cp -r $proj/third_party/packet_forwarder /tmp/pfwd
cd /tmp/pfwd && find . -type f -exec sed -i 's/\r$//' {} +
# Write the log line by line; otherwise it lags minutes behind when it goes to a file.
sed -i '/^int main(void)/,/^{/ s/^{/{\n    setvbuf(stdout, NULL, _IOLBF, 0);/' lora_pkt_fwd/src/lora_pkt_fwd.c
grep -q '_IOLBF' lora_pkt_fwd/src/lora_pkt_fwd.c
# Without a fix this would be written every second; the regular report already says so.
sed -i '/could not get GPS time from GPS/d' lora_pkt_fwd/src/lora_pkt_fwd.c
make -C lora_pkt_fwd all CC="$CC_STATIC" LGW_PATH=/tmp/lora/libloragw > build.log 2>&1 || { tail -20 build.log; exit 1; }
arm-linux-gnueabihf-strip -o $out/pktfwd lora_pkt_fwd/lora_pkt_fwd
ls -l $out/pktfwd
