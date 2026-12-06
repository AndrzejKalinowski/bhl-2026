#!/usr/bin/env bash
# Autostart radaru na Raspberry Pi: usluga systemd "radar" + Wi-Fi bez usypiania.
# Uruchom raz:  sudo bash deploy/install_autostart.sh
# Potem:        sudo systemctl status radar | restart radar | stop radar ;  journalctl -u radar -f
set -euo pipefail
cd "$(dirname "$0")"
install -m 644 radar.service /etc/systemd/system/radar.service
systemctl daemon-reload
systemctl enable radar.service
# usypianie Wi-Fi powodowalo skoki opoznien do 0,6 s i "szarpanie" interfejsu
for c in $(nmcli -t -f NAME,TYPE con show | awk -F: '$2 ~ /wireless/ {print $1}'); do
  nmcli con mod "$c" 802-11-wireless.powersave 2 || true
done
/sbin/iw dev wlan0 set power_save off 2>/dev/null || true
pkill -f "^python3 radar_live" || true        # wersja uruchomiona recznie
systemctl restart radar.service
sleep 3
systemctl --no-pager --lines=3 status radar.service || true
echo "Interfejs: http://$(hostname -I | awk '{print $1}'):8080  lub  http://$(hostname).local:8080"
