#!/bin/sh
# Installs the flight tracker as a service on a Raspberry Pi.
# Run from inside the cloned repository:  sh install.sh
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
sudo apt-get install -y python3-pygame
sed -e "s|__USER__|$USER|" -e "s|__DIR__|$DIR|" "$DIR/flight-tracker.service" \
    | sudo tee /etc/systemd/system/flight-tracker.service > /dev/null
sudo systemctl daemon-reload
sudo systemctl enable flight-tracker
sudo systemctl restart flight-tracker
echo "Done. The display should start in a few seconds."
