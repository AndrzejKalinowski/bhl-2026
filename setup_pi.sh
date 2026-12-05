#!/usr/bin/env bash
# Przygotowanie Raspberry Pi (Raspberry Pi OS / Debian) do radaru.
set -euo pipefail

sudo apt update
sudo apt install -y git pipx python3-numpy python3-scipy python3-serial python3-pyqtgraph esptool

# Mostek ESP-SDR -> rtl_tcp / SpyServer (na ARM nie ma gotowej binarki, instalacja ze zrodel)
pipx ensurepath
pipx install git+https://github.com/z2labs/esp-sdr-bridge

# Dostep do /dev/ttyACM* bez roota
sudo usermod -aG dialout "$USER"

# ModemManager potrafi "sondowac" i resetowac plytki Espressif
sudo systemctl disable --now ModemManager 2>/dev/null || true

echo "Gotowe. Wyloguj sie i zaloguj ponownie (grupa dialout), potem: esp-sdr-bridge --help"
