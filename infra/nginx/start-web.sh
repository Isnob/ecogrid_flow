#!/bin/sh
set -eu

# Only the host-facing network has a default route.
ingress_interface="$(awk '$2 == "00000000" { print $1; exit }' /proc/net/route)"
test -n "$ingress_interface"
iptables -I OUTPUT -o "$ingress_interface" -m conntrack ! --ctstate ESTABLISHED,RELATED -j REJECT

exec setpriv --bounding-set=-net_admin --no-new-privs /docker-entrypoint.sh "$@"
