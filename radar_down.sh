#!/usr/bin/env bash
# Wylacza mostek i nosna nRF24.
cd "$(dirname "$0")"
pkill -f esp-sdr-bridge && echo "mostek zatrzymany" || echo "mostek nie dzialal"
python3 tx.py OFF
