/* Minimal QMI client for the Kona's modem: start a mobile data call and report its IP settings.
 *   kona-qmi up APN   -> prints "address mask gateway dns1 dns2 mtu"
 *   kona-qmi status   -> exit 0 while the call is connected
 * The data client stays allocated (its number is kept in /tmp/qmi.cid), which keeps the call up. */
#include <fcntl.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

enum { CTL = 0x00, WDS = 0x01, WDA = 0x1a };
#define CIDFILE "/tmp/qmi.cid"

static int fd;
static uint8_t msg[4096];

static void put16(uint8_t *p, unsigned v) { p[0] = v; p[1] = v >> 8; }
static unsigned get16(const uint8_t *p) { return p[0] | p[1] << 8; }
static uint32_t get32(const uint8_t *p) { return get16(p) | (uint32_t)get16(p + 2) << 16; }

/* Append one TLV to buf and return the new length. */
static int tlv(uint8_t *buf, int n, int type, const void *val, int len)
{
    buf[n] = type;
    put16(buf + n + 1, len);
    memcpy(buf + n + 3, val, len);
    return n + 3 + len;
}

/* Find a TLV in the last reply; returns its value or NULL. */
static const uint8_t *find(const uint8_t *t, int total, int type, int *len)
{
    for (int i = 0; i + 3 <= total; i += 3 + get16(t + i + 1))
        if (t[i] == type) {
            if (len) *len = get16(t + i + 1);
            return t + i + 3;
        }
    return NULL;
}

/* Send a request and wait for its reply. Returns the QMI error code, or -1 if nothing answered. */
static int call(int service, int client, int id, const uint8_t *tlvs, int n, const uint8_t **out, int *outlen)
{
    static unsigned txid;
    int head = service == CTL ? 6 : 7;          /* flags, transaction, message, length */
    uint8_t *s = msg + 6;
    txid++;
    msg[0] = 1;
    put16(msg + 1, 5 + head + n);
    msg[3] = 0;
    msg[4] = service;
    msg[5] = client;
    s[0] = 0;
    if (service == CTL) s[1] = txid; else put16(s + 1, txid);
    put16(s + head - 4, id);
    put16(s + head - 2, n);
    memcpy(s + head, tlvs, n);
    if (write(fd, msg, 6 + head + n) != 6 + head + n) { perror("write"); exit(1); }

    /* Starting a data call can take a while; anything else unanswered means the modem is not ready yet. */
    time_t end = time(NULL) + (service == WDS && id == 0x0020 ? 90 : 8);
    while (time(NULL) < end) {
        struct pollfd p = { fd, POLLIN, 0 };
        if (poll(&p, 1, 1000) <= 0) continue;
        int got = read(fd, msg, sizeof msg);
        if (got <= 0) { fprintf(stderr, "the modem stopped answering\n"); exit(1); }
        if (got < 6 + head || msg[4] != service || msg[5] != client) continue;
        int response = service == CTL ? 0x01 : 0x02;
        unsigned t = service == CTL ? s[1] : get16(s + 1);
        if (s[0] != response || t != (txid & (service == CTL ? 0xff : 0xffff)) || get16(s + head - 4) != id) continue;
        *out = s + head;
        *outlen = get16(s + head - 2);
        const uint8_t *r = find(*out, *outlen, 0x02, NULL);
        return r && get16(r) ? (int)get16(r + 2) : 0;
    }
    return -1;
}

static int new_client(int service)
{
    uint8_t q[8], want = service;
    const uint8_t *r, *v;
    int len, err = call(CTL, 0, 0x0022, q, tlv(q, 0, 0x01, &want, 1), &r, &len);
    if (err || !(v = find(r, len, 0x01, NULL))) { fprintf(stderr, "no client for service %d (error %d)\n", service, err); exit(1); }
    return v[1];
}

static void release(int service, int client)
{
    uint8_t q[8], v[2] = { service, client };
    const uint8_t *r;
    int len;
    call(CTL, 0, 0x0023, q, tlv(q, 0, 0x01, v, 2), &r, &len);
}

static int connected(int client)
{
    const uint8_t *r, *v;
    int len;
    return !call(WDS, client, 0x0022, msg + 2048, 0, &r, &len) && (v = find(r, len, 0x01, NULL)) && v[0] == 2;
}

static void ip(const uint8_t *r, int len, int type)
{
    const uint8_t *v = find(r, len, type, NULL);
    uint32_t a = v ? get32(v) : 0;
    printf("%u.%u.%u.%u ", a >> 24, a >> 16 & 255, a >> 8 & 255, a & 255);
}

int main(int argc, char **argv)
{
    fd = open("/dev/cdc-wdm0", O_RDWR);
    if (fd < 0) { perror("/dev/cdc-wdm0"); return 1; }

    int cid = 0;
    FILE *f = fopen(CIDFILE, "r");
    if (f) { if (fscanf(f, "%d", &cid) != 1) cid = 0; fclose(f); }

    if (argc == 2 && !strcmp(argv[1], "status"))
        return cid && connected(cid) ? 0 : 1;
    if (argc != 3 || strcmp(argv[1], "up")) { fputs("usage: kona-qmi up APN | status\n", stderr); return 2; }

    uint8_t q[256];
    const uint8_t *r, *v;
    int len, n, err;

    if (cid) release(WDS, cid);                 /* end any earlier call of ours */

    /* The Linux driver is set to bare IP packets; tell the modem the same. */
    int wda = new_client(WDA);
    uint8_t rawip[4] = { 2, 0, 0, 0 };
    err = call(WDA, wda, 0x0020, q, tlv(q, 0, 0x11, rawip, 4), &r, &len);
    if (err) fprintf(stderr, "data format not set (error %d)\n", err);
    release(WDA, wda);

    cid = new_client(WDS);
    f = fopen(CIDFILE, "w");
    if (f) { fprintf(f, "%d\n", cid); fclose(f); }

    uint8_t v4 = 4;
    n = tlv(q, 0, 0x14, argv[2], strlen(argv[2]) > 100 ? 100 : strlen(argv[2]));
    n = tlv(q, n, 0x19, &v4, 1);
    err = call(WDS, cid, 0x0020, q, n, &r, &len);
    if (err) {
        v = find(r, len, 0x10, NULL);
        fprintf(stderr, "could not start data (error %d, call end reason %d)\n", err, err > 0 && v ? (int)get16(v) : 0);
        release(WDS, cid);
        unlink(CIDFILE);
        return 1;
    }

    uint8_t wanted[4] = { 0x10, 0x23, 0, 0 };   /* DNS, address, gateway, MTU */
    err = call(WDS, cid, 0x002d, q, tlv(q, 0, 0x10, wanted, 4), &r, &len);
    if (err || !find(r, len, 0x1e, NULL)) { fprintf(stderr, "no IP settings (error %d)\n", err); return 1; }
    ip(r, len, 0x1e);
    ip(r, len, 0x21);
    ip(r, len, 0x20);
    ip(r, len, 0x15);
    ip(r, len, 0x16);
    v = find(r, len, 0x29, NULL);
    printf("%u\n", v ? (unsigned)get32(v) : 1500);
    return 0;
}
