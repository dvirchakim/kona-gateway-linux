# . /mux.sh ; then "mux sx1301" etc. Pin states copied from the U-Boot "mux*" variables
# (U-Boot GPIO 75/76/77 = sysfs 555/556/557). All three high (upgrade path) is never offered.
pin() { [ -d /sys/class/gpio/gpio$1 ] || echo $1 > /sys/class/gpio/export; echo $2 > /sys/class/gpio/gpio$1/direction; }
set3() { pin 555 low; pin 556 low; pin 557 low; [ $1 = 1 ] && pin 555 high; [ $2 = 1 ] && pin 556 high; [ $3 = 1 ] && pin 557 high; true; }
mux() { case $1 in sx1301) set3 1 0 0;; sx1272) set3 0 0 1;; temp) set3 0 1 0;; gpiofpga) set3 0 1 1;; sync) set3 1 0 1;; none) set3 0 0 0;; esac; }
