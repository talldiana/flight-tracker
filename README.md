# Flight tracker

> Work in progress: the software works, the 3D-printed case is still being designed, final touch-ups needed.

A small Raspberry Pi display that shows which planes are flying overhead right now, in the style of an airport departure board with amber dot-matrix letters.

![Screenshot of the display](screenshot.png)

## What it does

- Gets live positions of planes within a set radius (default 15 km) from [adsb.lol](https://adsb.lol), or from your own ADS-B antenna (readsb / dump1090).
- Looks up each flight's route (from → to) using [adsbdb](https://www.adsbdb.com).
- Shows the closest plane with its flight number and route. Long route names scroll across the screen.
- Shows the clock on the top line.
- Colours flights to or from Estonia in blue and Poland in red, everything else in amber.

## How it works

- **Python + pygame** draws the board. Every letter is built from a 5×7 dot font defined in the code, so the display looks like a real LED board.
- A background thread fetches new data every 10 seconds, so the clock and scrolling never freeze while waiting for the network.
- On the Pi it writes straight to the screen's framebuffer (`/dev/fb0`), no desktop needed. Only the parts of the image that changed are sent, because small SPI screens are slow.
- Distances are computed with the haversine formula.

## Hardware

- Raspberry Pi with a small SPI display (480×320 tested)
- 3D-printed case (in progress)

## Run it on a computer

```sh
pip install -r requirements.txt
python flight_tracker.py                  # opens a 480x320 window
python flight_tracker.py --window 800x480
```

## Install on a Raspberry Pi

```sh
git clone https://github.com/talldiana/flight-tracker.git
cd flight-tracker
sh install.sh
```

It runs as a system service and starts automatically on boot.

## Settings

Everything is in [`config.ini`](config.ini): location and radius, data source, number of planes on screen, scroll speed, colours and texts. After a change, run `sudo systemctl restart flight-tracker`.

## To do

- [ ] 3D-printed case
- [ ] Photos of the finished device
- [ ] Final design touch ups
- [ ] Final code touch ups
