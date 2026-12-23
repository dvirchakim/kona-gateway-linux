# Check the shell scripts and build the small C programs that go into the system.
set -e
cd "$(dirname "$0")"
out=tftp-root/kona-test
for f in system/* mux.sh; do sh -n "$f" </dev/null || echo "BAD $f"; done
for t in kona-watch kona-qmi mkvol nandpeek spit; do
    arm-linux-gnueabihf-gcc -static -O2 -s -Wall -o $out/$t $t.c
done
# The password tool uses the libcrypt that the system ships.
[ -f $out/libcrypt.so.1 ] && arm-linux-gnueabihf-gcc -O2 -s -Wall -o $out/kona-passwd kona-passwd.c $out/libcrypt.so.1
ls -l $out/kona-watch $out/kona-qmi $out/kona-passwd
