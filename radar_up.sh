#!/usr/bin/env bash
# Wlacza radar: nosna nRF24 + mostek esp-sdr-bridge (rtl_tcp na 127.0.0.1:1234) w tle.
# Uzycie: ./radar_up.sh [gain=5] [moc nRF 0..3 = 0 (-18 dBm)]
set -euo pipefail
cd "$(dirname "$0")"
G=${1:-5}
P=${2:-0}
RX=${RX_PORT:-/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_44:1B:F6:90:A1:10-if00}

pkill -f esp-sdr-bridge || true
sleep 0.5
python3 tx.py "CW 83 $P" STATUS
nohup ~/.local/bin/esp-sdr-bridge --port "$RX" --rtltcp 127.0.0.1:1234 --spyserver "" --gain "$G" \
  > /tmp/bridge.log 2>&1 &
sleep 4
tail -2 /tmp/bridge.log
echo "Radar wlaczony: gain $G, moc $P. Wylaczenie: ./radar_down.sh"
