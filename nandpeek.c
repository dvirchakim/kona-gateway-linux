/* nandpeek /dev/mtdN... : read-only look at NAND. Opens O_RDONLY, reads raw (no ECC). Looks at the
 * first page of every block: bad-block marks, how many are not blank, and the OOB of the first written one. */
#include <fcntl.h>
#include <mtd/mtd-user.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

static int blank(const unsigned char *p, int n) { while (n--) if (*p++ != 0xff) return 0; return 1; }

int main(int argc, char **argv)
{
    static unsigned char page[8192], oob[640];
    for (int a = 1; a < argc; a++) {
        struct mtd_info_user mi;
        int fd = open(argv[a], O_RDONLY), bad = 0, used = 0, ubi = 0, errors = 0, shown = 0;
        if (fd < 0 || ioctl(fd, MEMGETINFO, &mi) || ioctl(fd, MTDFILEMODE, MTD_FILE_MODE_RAW)) {
            perror(argv[a]);
            return 1;
        }
        for (uint32_t off = 0; off < mi.size; off += mi.erasesize) {
            long long at = off;
            struct mtd_oob_buf64 o = { .start = off, .length = mi.oobsize, .usr_ptr = (uintptr_t)oob };
            if (ioctl(fd, MEMGETBADBLOCK, &at) > 0) bad++;
            if (pread(fd, page, mi.writesize, off) != (ssize_t)mi.writesize || ioctl(fd, MEMREADOOB64, &o)) {
                errors++;
                continue;
            }
            if (blank(page, mi.writesize)) continue;
            used++;
            if (!memcmp(page, "UBI#", 4)) ubi++;
            if (!shown++) {
                printf("  first written block at 0x%x, data %02x %02x %02x %02x, oob:", off, page[0], page[1], page[2], page[3]);
                for (uint32_t i = 0; i < mi.oobsize; i++) printf("%s%02x", i % 16 ? " " : "\n   ", oob[i]);
                printf("\n");
            }
        }
        printf("%s: size %u MiB, block %u, page %u, oob %u, blocks %u, bad %d, written %d (UBI %d), read errors %d\n",
               argv[a], mi.size >> 20, mi.erasesize, mi.writesize, mi.oobsize, mi.size / mi.erasesize, bad, used, ubi, errors);
        close(fd);
    }
    return 0;
}
