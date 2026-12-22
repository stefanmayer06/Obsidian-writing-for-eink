#!/bin/bash
# Runs a command in a sandbox without a way out, to show that on-device
# recognition needs none:
#   ./scripts/offline.sh bash -c './scripts/fresh.sh && node scripts/local.mjs'
# There is localhost (for DevTools and the model) and a network interface that
# leads nowhere: it only makes Obsidian believe it is online while the model is
# "downloaded" from localhost. local.mjs then takes it down.
# Works without root where unprivileged user namespaces are allowed.
export OFFLINE_IF=wlan0
exec unshare --user --map-root-user --net bash -c '
  ip link set lo up &&
  { ip link add "$OFFLINE_IF" type dummy || ip link add "$OFFLINE_IF" type veth peer name peer0; } &&
  ip addr add 10.9.9.2/24 dev "$OFFLINE_IF" && ip link set "$OFFLINE_IF" up && ip route add default via 10.9.9.1 &&
  exec "$@"' offline "$@"
