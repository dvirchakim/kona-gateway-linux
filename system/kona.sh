# Shared by the Kona scripts: the settings file and the band table.
CONF=/data/kona.conf
KEYS="HOSTNAME_ SERVER PORT_UP PORT_DOWN GATEWAY_ID REGION FREQ0 FREQ1 TX NET IP PREFIX GATEWAY DNS UPLINK APN GPS"

# The ID on the label: the MAC address with FFFE in the middle.
own_id() { tr -d : < /sys/class/net/eth0/address | tr a-f A-F | sed 's/^\(......\)/\1FFFE/'; }

defaults() {
    HOSTNAME_=kona SERVER=lora.example.com PORT_UP=1700 PORT_DOWN=1700 GATEWAY_ID=$(own_id)
    REGION=AS923-4 FREQ0=917600000 FREQ1=918400000 TX=off
    NET=dhcp IP=192.168.1.222 PREFIX=24 GATEWAY=192.168.1.1 DNS=192.168.1.1
    UPLINK=auto APN=internet GPS=on
}

# Letters, digits, dot, underscore and dash only: values end up in a script and in JSON.
clean() { case $1 in ''|*[!A-Za-z0-9._-]*) return 1;; *) return 0;; esac; }

load_settings() {
    defaults
    [ -f "$CONF" ] || return 0
    while IFS='=' read -r k v; do
        case " $KEYS " in *" $k "*) clean "$v" && eval "$k=\$v";; esac
    done < "$CONF"
}

save_settings() {
    for k in $KEYS; do eval "echo \"$k=\$$k\""; done > "$CONF.new" && sync && mv "$CONF.new" "$CONF" && sync
}

# region name -> the two radio centre frequencies (each covers 4 channels, 200 kHz apart) and transmit range
region() {
    case $1 in
        AS923-1) echo "922300000 923100000 920000000 925000000";;
        AS923-2) echo "920500000 921300000 920000000 923000000";;
        AS923-3) echo "916900000 917700000 915000000 921000000";;
        AS923-4) echo "917600000 918400000 917000000 920000000";;
        AU915)   echo "917100000 917900000 923000000 928000000";;
        US915)   echo "904200000 905000000 923000000 928000000";;
        EU868)   echo "867400000 868200000 863000000 870000000";;
        CUSTOM)  echo "$FREQ0 $FREQ1 $(($FREQ0 - 400000)) $(($FREQ1 + 400000))";;
        *) return 1;;
    esac
}

uptime_s() { cut -d. -f1 /proc/uptime; }

log_line() { # log_line FILE TEXT: append with the uptime, keeping the file short
    echo "$(uptime_s)s $2" >> "$1"
    if [ "$(wc -l < "$1")" -gt 400 ]; then tail -n 200 "$1" > "$1.cut"; mv "$1.cut" "$1"; fi
}

# Does this way out (eth0 or wwan0) reach the server or, failing that, the internet?
reach() { ping -I "$1" -c 1 -W 4 "$SERVER" >/dev/null 2>&1 || ping -I "$1" -c 2 -W 4 1.1.1.1 >/dev/null 2>&1; }

# Name servers that belong to the way out in use.
use_dns() {
    if [ "$(cat /tmp/link 2>/dev/null)" = wwan0 ] && [ -f /tmp/mobile ]; then
        cut -d' ' -f4,5 /tmp/mobile | tr ' ' '\n' | sed 's/^/nameserver /' > /etc/resolv.conf
    elif [ -f /tmp/resolv.eth ]; then
        cat /tmp/resolv.eth > /etc/resolv.conf
    fi
}

fixed_address() {
    ip addr flush dev eth0
    ip addr add "$IP/$PREFIX" dev eth0
    ip route replace default via "$GATEWAY" dev eth0 metric 100
    echo "nameserver $DNS" > /tmp/resolv.eth
    use_dns
}

restart_service() { p=$(cat /tmp/run/$1.pid 2>/dev/null); [ -n "$p" ] && kill $p 2>/dev/null; }

restart_pktfwd() { # kona-run starts it again; a stuck one is killed the hard way
    p=$(pidof pktfwd) || return 0
    kill $p; n=0
    while [ $n -lt 8 ] && kill -0 $p 2>/dev/null; do sleep 1; n=$((n + 1)); done
    kill -9 $p 2>/dev/null
    return 0
}

at() { # at COMMAND -> the modem's reply
    stty -F /dev/ttyUSB2 115200 raw -echo 2>/dev/null
    cat /dev/ttyUSB2 > /tmp/at.$$ 2>/dev/null & c=$!
    sleep 1; printf '%s\r' "$1" > /dev/ttyUSB2; sleep 1; kill $c 2>/dev/null
    tr -d '\r' < /tmp/at.$$; rm -f /tmp/at.$$
}
