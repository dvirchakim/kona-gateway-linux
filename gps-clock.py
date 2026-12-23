"""Patch Semtech's loragw_gps.c (path given) to set the system clock from a valid GPS fix.
The gateway has no clock of its own and starts in the year 2000."""
import sys

path = sys.argv[1]
s = open(path, encoding="utf-8").read()
mark = "enum gps_msg lgw_parse_nmea(const char *serial_buff, int buff_size) {"
fix = "                gps_time_ok = true;\n"
i = s.index(mark)
assert s.count(fix, i) == 1
j = s.index(fix, i) + len(fix)
s = s[:j] + "                set_clock();\n" + s[j:]
s = s[:i] + """#include <sys/time.h>
static void set_clock(void) {
    struct tm t = {0};
    struct timeval now = {0};
    t.tm_year = gps_yea + 100;
    t.tm_mon = gps_mon - 1;
    t.tm_mday = gps_day;
    t.tm_hour = gps_hou;
    t.tm_min = gps_min;
    t.tm_sec = gps_sec;
    time_t gps = timegm(&t), diff = gps - time(NULL);
    if (gps_yea < 26 || gps_yea > 79 || (diff >= -2 && diff <= 2)) return;
    now.tv_sec = gps;
    if (settimeofday(&now, NULL) == 0) printf("INFO: [gps] clock set from GPS\\n");
}

""" + s[i:]
open(path, "w", encoding="utf-8", newline="\n").write(s)
