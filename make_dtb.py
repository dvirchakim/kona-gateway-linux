"""Turn the decompiled BeagleBone device tree into a cautious one for the Kona board.

usage: python make_dtb.py bone-decompiled.dts kona-test.dts
- removes every pinctrl setting, so the kernel keeps the pin setup U-Boot made
- disables the LED and USB nodes, which would drive pins or power on a different board
- disables the PRUSS and graphics blocks (starting PRUSS crashes the kernel here)
- removes the BeagleBone power-management chip and the supplies that depend on it
"""
import re
import sys


def block_end(lines, start):
    depth = 0
    for i in range(start, len(lines)):
        depth += lines[i].count("{") - lines[i].count("}")
        if depth == 0:
            return i
    raise ValueError("unbalanced braces")


src, dst = sys.argv[1:3]
bch = "--bch" in sys.argv  # our own kernel: hardware BCH8 through the ELM, as U-Boot writes
lines = open(src, encoding="utf-8").read().split("\n")

# Drop the PMIC node and remember the phandles defined inside it.
start = next(i for i, l in enumerate(lines) if l.strip() == "tps@24 {")
end = block_end(lines, start)
gone = set(re.findall(r"phandle = <(0x[0-9a-f]+)>", "\n".join(lines[start:end + 1])))
del lines[start:end + 1]

lines = [l for l in lines
         if not re.match(r"\s*pinctrl-(\d+|names) =", l)
         and not ((m := re.match(r"\s*[\w,-]+-supply = <(0x[0-9a-f]+)>;", l)) and m[1] in gone)]

# --usb: keep the second USB port, where the cellular modem sits; the first one has nothing on it.
usb = "--usb" in sys.argv
disable = [i for i, l in enumerate(lines)
           if re.match(r"\s*(leds|usb@1[48]00|usb-phy@1[3b]00|target-module@300000|target-module@56000000) \{", l)
           and not (usb and re.search(r"usb@1800|usb-phy@1b00", l))]
for start in reversed(disable):
    end = block_end(lines, start)
    depth, status = 0, None
    for i in range(start, end + 1):
        if depth == 1 and lines[i].strip().startswith("status ="):
            status = i
        depth += lines[i].count("{") - lines[i].count("}")
    indent = re.match(r"\s*", lines[start])[0] + "\t"
    if status is None:
        lines.insert(start + 1, indent + 'status = "disabled";')
    else:
        lines[status] = indent + 'status = "disabled";'

text = "\n".join(lines).replace('model = "TI AM335x BeagleBone";', 'model = "Kona test (from BeagleBone)";')
text = text.replace("reg = <0x80000000 0x10000000>;", "reg = <0x80000000 0x20000000>;")  # 512 MB
# The kernel hangs when the OMAP serial driver takes over the console, so use the plain 16550 driver
# and keep the UART's power domain from being idled underneath it.
old = """serial@0 {
						compatible = "ti,am3352-uart\\0ti,omap3-uart";"""
assert old in text
text = text.replace(old, """serial@0 {
						compatible = "ns16550a";
						reg-shift = <0x02>;
						reg-io-width = <0x04>;""", 1)  # only the first one, UART0
start = text.rindex("target-module@9000 {", 0, text.index('compatible = "ns16550a"'))
brace = start + len("target-module@9000 {")
text = text[:brace] + "\n\t\t\t\t\tti,no-idle;\n\t\t\t\t\tti,no-reset-on-init;" + text[brace:]
text = re.sub(r'(compatible = "ns16550a";.*?)\n\s*dmas = [^\n]*\n\s*dma-names = [^\n]*', r"\1", text, count=1, flags=re.S)
# The BeagleBone PHY node has the wrong address for this board and drives a reset GPIO. Drop it and give
# the MAC a fixed link, so the MDIO bus comes up and scans for whatever PHYs are really there.
rows = text.split("\n")
start = next(i for i, l in enumerate(rows) if l.strip() == "ethernet-phy@0 {")
del rows[start:block_end(rows, start) + 1]
text = "\n".join(rows)
# Properties must precede subnodes, so append fixed-link at the end of the port node.
rows = text.split("\n")
at = next(i for i, l in enumerate(rows) if l.strip() == "phy-handle = <0x4d>;")
start = next(i for i in range(at, 0, -1) if rows[i].strip() == "port@1 {")
del rows[at]
end = block_end(rows, start)
pad = re.match(r"\s*", rows[start])[0] + "\t"
rows[end:end] = ["", pad + "fixed-link {", pad + "\tspeed = <100>;", pad + "\tfull-duplex;", pad + "};"]
text = "\n".join(rows)
# Buses needed for the sensors, ID chip (I2C1) and radios (SPI1, chip select 1, as U-Boot muxed them).
rows = text.split("\n")
def enable(module, compatible, extra=()):
    for at, line in enumerate(rows):
        if line.strip() == f"target-module@{module} {{":
            end = block_end(rows, at)
            hit = [i for i in range(at, end) if f'compatible = "{compatible}' in rows[i]]
            if hit:
                stop = next(i for i in range(hit[0], end) if rows[i].strip().startswith("status ="))
                pad = re.match(r"\s*", rows[stop])[0]
                rows[stop:stop + 1] = [pad + 'status = "okay";'] + [pad + e for e in extra]
                return
    raise ValueError(module)
enable("2a000", "ti,omap4-i2c", ["clock-frequency = <100000>;"])
enable("a0000", "ti,omap4-mcspi", ["spidev@0 {", '\tcompatible = "rohm,dh2228fv";', "\treg = <0>;",
                                   "\tspi-max-frequency = <1000000>;", "};", "spidev@1 {", '\tcompatible = "rohm,dh2228fv";', "\treg = <1>;",
                                   "\tspi-max-frequency = <1000000>;", "};"])
enable("a8000", "ti,am3352-uart")  # UART4 (ttyS4), the one extra serial port that U-Boot sets up
# NAND on GPMC chip select 0, every partition read-only. Timings are those of TI's am335x-evm board.
# Software ECC is only a placeholder (Debian has no AM335x BCH): look at the flash with raw reads.
def prop(name, value):
    return f"{name} = <{value}>;"
timings = {"sync-clk-ps": 0, "cs-on-ns": 0, "cs-rd-off-ns": 44, "cs-wr-off-ns": 44, "adv-on-ns": 6,
           "adv-rd-off-ns": 34, "adv-wr-off-ns": 44, "we-on-ns": 0, "we-off-ns": 40, "oe-on-ns": 7,
           "oe-off-ns": 54, "access-ns": 64, "rd-cycle-ns": 82, "wr-cycle-ns": 82,
           "bus-turnaround-ns": 0, "cycle2cycle-delay-ns": 0, "clk-activation-ns": 0,
           "wr-access-ns": 40, "wr-data-mux-bus-ns": 0, "device-width": 1}
nand = ["ranges = <0x00 0x00 0x08000000 0x01000000>;", "nand@0,0 {", '\tcompatible = "ti,omap2-nand";',
        "\treg = <0x00 0x00 0x04>;", '\tti,nand-xfer-type = "polled";', "\tnand-bus-width = <8>;",
        '\tti,nand-ecc-opt = "sw";', '\tnand-ecc-mode = "soft";', '\tnand-ecc-algo = "hamming";']
if bch:
    # ELM: enable it and give it a phandle (0x200 is above every phandle in the source tree).
    at = next(i for i, line in enumerate(rows) if line.strip() == "elm@0 {")
    stop = next(i for i in range(at, block_end(rows, at)) if rows[i].strip().startswith("status ="))
    pad = re.match(r"\s*", rows[stop])[0]
    rows[stop:stop + 1] = [pad + 'status = "okay";', pad + "phandle = <0x200>;"]
    nand = [n for n in nand if "nand-ecc" not in n]
    nand += ['\tti,nand-ecc-opt = "bch8";', "\tti,elm-id = <0x200>;"]
nand += ["\t" + prop("gpmc," + k, v) for k, v in timings.items()]
nand += ["\tpartitions {", '\t\tcompatible = "fixed-partitions";', "\t\t#address-cells = <0x01>;",
         "\t\t#size-cells = <0x01>;"]
for name, start, size in (("recovery", 0, 192), ("backup", 192, 300), ("rootfs", 492, 300), ("logs", 792, 232)):
    # --install: the system partition may be written; the others never.
    ro = [] if "--install" in sys.argv and name == "rootfs" else ["\t\t\tread-only;"]
    nand += [f"\t\tpartition@{start << 20:x} {{", f'\t\t\tlabel = "{name}";',
             f"\t\t\treg = <{start << 20:#x} {size << 20:#x}>;", *ro, "\t\t};"]
nand += ["\t};", "};"]
enable("50000000", "ti,am3352-gpmc", nand)
text = "\n".join(rows)
open(dst, "w", encoding="utf-8", newline="\n").write(text)
print(f"disabled {len(disable)} nodes, removed PMIC ({len(gone)} references)")
