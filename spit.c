/* spit [-s hz] [-m mode] [-c chipselect] hex... [: hex...] : each ':' group is one SPI transaction (one chip select). */
#include <fcntl.h>
#include <linux/spi/spidev.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>

int main(int argc, char **argv)
{
    uint32_t speed = 1000000;
    uint8_t mode = 0, tx[256], rx[256];
    int a = 1, fd;
    char dev[] = "/dev/spidev1.1";
    for (; a + 1 < argc && argv[a][0] == '-'; a += 2) {
        if (argv[a][1] == 's') speed = strtoul(argv[a + 1], 0, 0);
        else if (argv[a][1] == 'c') dev[13] = argv[a + 1][0];
        else mode = strtoul(argv[a + 1], 0, 0);
    }
    fd = open(dev, O_RDWR);
    if (fd < 0 || ioctl(fd, SPI_IOC_WR_MODE, &mode) < 0) { perror("spidev"); return 1; }
    while (a < argc) {
        int n = 0, i;
        for (; a < argc && strcmp(argv[a], ":"); a++) if (n < 256) tx[n++] = strtoul(argv[a], 0, 16);
        a++;
        struct spi_ioc_transfer t = { .tx_buf = (uintptr_t)tx, .rx_buf = (uintptr_t)rx, .len = n, .speed_hz = speed };
        if (ioctl(fd, SPI_IOC_MESSAGE(1), &t) != n) { perror("transfer"); return 1; }
        for (i = 0; i < n; i++) printf("%02x%c", rx[i], i == n - 1 ? '\n' : ' ');
    }
    return 0;
}
