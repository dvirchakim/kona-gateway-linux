/* Create the UBI volume "rootfs" on an attached UBI device, using all free space. Run once at install. */
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include <mtd/ubi-user.h>

static long long sysfs(const char *name)
{
    char path[64];
    long long v = -1;
    snprintf(path, sizeof path, "/sys/class/ubi/ubi0/%s", name);
    FILE *f = fopen(path, "r");
    if (!f || fscanf(f, "%lld", &v) != 1) { perror(path); exit(1); }
    fclose(f);
    return v;
}

int main(void)
{
    struct ubi_mkvol_req req = {0};
    req.vol_id = UBI_VOL_NUM_AUTO;
    req.alignment = 1;
    req.bytes = sysfs("avail_eraseblocks") * sysfs("eraseblock_size");
    req.vol_type = UBI_DYNAMIC_VOLUME;
    strcpy(req.name, "rootfs");
    req.name_len = strlen(req.name);
    int fd = open("/dev/ubi0", O_RDONLY);
    if (fd < 0 || ioctl(fd, UBI_IOCMKVOL, &req)) { perror("mkvol"); return 1; }
    printf("volume %d created, %lld bytes\n", req.vol_id, (long long)req.bytes);
    close(fd);
    return 0;
}
