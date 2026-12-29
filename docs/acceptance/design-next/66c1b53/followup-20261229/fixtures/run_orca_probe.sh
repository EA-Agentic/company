#!/usr/bin/env bash
# Run only against the verified loopback preview and synthetic workspaces.
set -eu
fixture="$1"
output="$2"
python="${3:-python3}"
test -f "$output/preview-workspaces.json"
install -d -m 700 "$output/runtime" "$output/config" "$output/cache" "$output/data"
speech_root=$(mktemp -d /tmp/ac-at-speech.XXXXXX)
install -d -m 700 "$speech_root/logs" "$speech_root/conf" "$speech_root/conf/modules"
printf 'LogLevel 3\nAddModule "dummy" "sd_dummy" "dummy.conf"\nDefaultModule "dummy"\n' > "$speech_root/conf/speechd.conf"
printf '# Private test module configuration\n' > "$speech_root/conf/modules/dummy.conf"
speech-dispatcher -s -l 3 -c unix_socket -S "$speech_root/socket" -P "$speech_root/pid" -C "$speech_root/conf" -L "$speech_root/logs" > "$output/speech.log" 2>&1 &
speech_pid=$!
trap 'kill -TERM "$speech_pid" 2>/dev/null || true' EXIT
for i in $(seq 1 25); do
  test -S "$speech_root/socket" && break
  sleep .2
done
test -S "$speech_root/socket"
env XDG_RUNTIME_DIR="$output/runtime" XDG_CONFIG_HOME="$output/config" XDG_CACHE_HOME="$output/cache" XDG_DATA_HOME="$output/data" \
  NO_AT_BRIDGE=0 SPEECHD_ADDRESS="unix_socket:$speech_root/socket" \
  timeout 115 xvfb-run -a -s '-screen 0 1280x900x24' dbus-run-session -- "$python" "$fixture" "$output" > "$output/orca.json" 2> "$output/orca-launch.log"
awk '/^\{/{n=1} n { print } /^\}/{exit}' "$output/orca.json"
