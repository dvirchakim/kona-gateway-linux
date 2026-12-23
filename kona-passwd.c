/* Set the root login password: ask twice without echo, store a SHA-512 hash in /data/shadow. */
char *crypt(const char *key, const char *salt);   /* from the libcrypt.so.1 the system ships */
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <termios.h>
#include <unistd.h>

static void ask(const char *prompt, char *out, size_t size)
{
    struct termios old, quiet;
    if (tcgetattr(0, &old)) { fputs("Run this from a terminal (ssh -t).\n", stderr); exit(1); }
    quiet = old;
    quiet.c_lflag &= ~ECHO;
    fputs(prompt, stdout);
    fflush(stdout);
    tcsetattr(0, TCSAFLUSH, &quiet);
    char *got = fgets(out, size, stdin);
    tcsetattr(0, TCSAFLUSH, &old);
    putchar('\n');
    if (!got) exit(1);
    out[strcspn(out, "\r\n")] = 0;
}

int main(void)
{
    static const char set[] = "./0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz";
    char first[128], second[128], salt[20] = "$6$";
    unsigned char rnd[16];

    ask("New password: ", first, sizeof first);
    ask("Again: ", second, sizeof second);
    if (!first[0] || strcmp(first, second)) { puts("Empty or not the same. Nothing changed."); return 1; }

    int fd = open("/dev/urandom", O_RDONLY);
    if (fd < 0 || read(fd, rnd, sizeof rnd) != sizeof rnd) { perror("urandom"); return 1; }
    close(fd);
    for (int i = 0; i < 16; i++) salt[3 + i] = set[rnd[i] & 63];

    const char *hash = crypt(first, salt);
    if (!hash || hash[0] != '$') { puts("Hashing failed. Nothing changed."); return 1; }
    umask(077);
    FILE *f = fopen("/data/shadow.new", "w");
    if (!f || fprintf(f, "root:%s:19000:0:99999:7:::\n", hash) < 0 || fclose(f) ||
        rename("/data/shadow.new", "/data/shadow")) { perror("/data/shadow"); return 1; }
    sync();
    puts("Password saved. It works at once.");
    return 0;
}
