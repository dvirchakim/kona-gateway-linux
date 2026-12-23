/* Feed the hardware watchdog while the system is alive. If the kernel hangs, or kona-link stops touching
 * /tmp/alive for 5 minutes, the feeding stops and the hardware restarts the gateway within a minute. */
#include <fcntl.h>
#include <stdio.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include <linux/watchdog.h>

static long now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec; }

int main(void)
{
    int fd = open("/dev/watchdog", O_WRONLY), secs = 60;
    if (fd < 0) { perror("/dev/watchdog"); sleep(30); return 1; }
    ioctl(fd, WDIOC_SETTIMEOUT, &secs);
    struct timespec last = {0, 0};
    long seen = now();
    for (;;) {
        struct stat s;
        if (!stat("/tmp/alive", &s) && (s.st_mtim.tv_sec != last.tv_sec || s.st_mtim.tv_nsec != last.tv_nsec)) {
            last = s.st_mtim;
            seen = now();
        }
        if (now() - seen < 300) ioctl(fd, WDIOC_KEEPALIVE, 0);
        sleep(10);
    }
}
