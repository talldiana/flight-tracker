#!/usr/bin/env python3
"""Flight tracker: an airport departure-board style display of planes flying nearby.

On a Raspberry Pi 3B it draws directly to /dev/fb0. On a computer it opens a window.
    python flight_tracker.py                 # Pi: framebuffer, computer: 480x320 window
    python flight_tracker.py --window 800x480
"""
import configparser
import json
import math
import os
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "flight-tracker/1.0"}

#---------------------------------------------------------------- settings
def load_config():
    cfg = configparser.ConfigParser()
    cfg.read(os.path.join(HERE, "config.ini"), encoding="utf-8")
    return cfg

#---------------------------------------------------------------- data
def get_json(url, timeout=10):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))

def distance_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


def fetch_aircraft(cfg):
    """Return airborne planes within the radius, closest first.

    source = adsblol  -> from the internet (api.adsb.lol)
    source = local    -> own antenna (readsb/dump1090 aircraft.json, local_url)
    """
    loc = cfg["location"]
    lat, lon, radius = loc.getfloat("lat"), loc.getfloat("lon"), loc.getfloat("radius_km")
    src = cfg["data"].get("source", "adsblol")
    if src == "local":
        raw = get_json(cfg["data"]["local_url"]).get("aircraft", [])
    else:
        nm = max(1, round(radius / 1.852))
        raw = get_json(f"https://api.adsb.lol/v2/point/{lat}/{lon}/{nm}").get("ac", [])

    planes = []
    for a in raw:
        if "lat" not in a or "lon" not in a or a.get("alt_baro") == "ground":
            continue
        d = distance_km(lat, lon, a["lat"], a["lon"])
        if d > radius:
            continue
        planes.append({
            "callsign": (a.get("flight") or "").strip(),
            "type": a.get("t", ""),
            "reg": a.get("r", ""),
            "dist": d,
        })
    planes.sort(key=lambda p: p["dist"])
    return planes

_routes = {}  # callsign -> route, or None (unknown)


def fetch_route(callsign):
    if callsign in _routes:
        return _routes[callsign]
    route = None
    try:
        fr = get_json(f"https://api.adsbdb.com/v0/callsign/{callsign}")["response"]["flightroute"]
        route = {
            "flight": fr.get("callsign_iata") or callsign,
            "from_city": fr["origin"].get("municipality") or fr["origin"].get("iata_code", ""),
            "from_cc": fr["origin"].get("country_iso_name", ""),
            "from_code": fr["origin"].get("iata_code") or fr["origin"].get("icao_code", ""),
            "to_code": fr["destination"].get("iata_code") or fr["destination"].get("icao_code", ""),
            "to_city": fr["destination"].get("municipality") or fr["destination"].get("iata_code", ""),
            "to_cc": fr["destination"].get("country_iso_name", ""),
        }
    except urllib.error.HTTPError as e:
        if e.code != 404:   # 404 = route unknown; other errors -> try again later
            return None
    except Exception:
        return None
    if len(_routes) > 2000:
        _routes.clear()
    _routes[callsign] = route
    return route


class Feed(threading.Thread):
    """Updates data in the background so the clock and screen never wait for the network."""
    
    def __init__(self, cfg):
        super().__init__(daemon=True)
        self.cfg = cfg
        self.planes = []
        self.ok = None  # None = not tried yet, False = error
        self.interval = cfg["data"].getint("refresh_seconds", 10)

    def run(self):
        while True:
            try:
                planes = fetch_aircraft(self.cfg)
                for p in planes[:15]:
                    if p["callsign"]:
                        p["route"] = fetch_route(p["callsign"])
                self.planes, self.ok = planes, True
            except Exception as e:
                print("Data error:", e, file=sys.stderr)
                self.ok = False
            time.sleep(self.interval)


# ---------------------------------------------------------------- dot-matrix font

FONT = {
    "A": "01110 10001 10001 11111 10001 10001 10001", "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01110 10001 10000 10000 10000 10001 01110", "D": "11100 10010 10001 10001 10001 10010 11100",
    "E": "11111 10000 10000 11110 10000 10000 11111", "F": "11111 10000 10000 11110 10000 10000 10000",
    "G": "01110 10001 10000 10111 10001 10001 01111", "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "01110 00100 00100 00100 00100 00100 01110", "J": "00111 00010 00010 00010 00010 10010 01100",
    "K": "10001 10010 10100 11000 10100 10010 10001", "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001", "N": "10001 10001 11001 10101 10011 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110", "P": "11110 10001 10001 11110 10000 10000 10000",
    "Q": "01110 10001 10001 10001 10101 10010 01101", "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110", "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110", "V": "10001 10001 10001 10001 10001 01010 00100",
    "W": "10001 10001 10001 10101 10101 10101 01010", "X": "10001 10001 01010 00100 01010 10001 10001",
    "Y": "10001 10001 10001 01010 00100 00100 00100", "Z": "11111 00001 00010 00100 01000 10000 11111",
    "0": "01110 10001 10011 10101 11001 10001 01110", "1": "00100 01100 00100 00100 00100 00100 01110",
    "2": "01110 10001 00001 00010 00100 01000 11111", "3": "11111 00010 00100 00010 00001 10001 01110",
    "4": "00010 00110 01010 10010 11111 00010 00010", "5": "11111 10000 11110 00001 00001 10001 01110",
    "6": "00110 01000 10000 11110 10001 10001 01110", "7": "11111 00001 00010 00100 01000 01000 01000",
    "8": "01110 10001 10001 01110 10001 10001 01110", "9": "01110 10001 10001 01111 00001 00010 01100",
    "-": "00000 00000 00000 11111 00000 00000 00000", ".": "00000 00000 00000 00000 00000 01100 01100",
    ":": "00000 01100 01100 00000 01100 01100 00000", ">": "01000 00100 00010 00001 00010 00100 01000",
    "/": "00000 00001 00010 00100 01000 10000 00000", "?": "01110 10001 00001 00010 00100 00000 00100",
    ",": "00000 00000 00000 00000 01100 00100 01000",
}
FONT = {ch: [row for row in rows.split()] for ch, rows in FONT.items()}
CHAR_W, CHAR_H, LINE_H = 6, 7, 9   #in dots for visual effect: letter 5 + 1 gap, line 7 + 2 gap


def plain(text):
    """'Václav Havel' -> 'VACLAV HAVEL' (strip accents so the board font can show them)."""
    t = unicodedata.normalize("NFKD", str(text))
    return "".join(c for c in t if not unicodedata.combining(c)).upper()


def hex_color(s):
    s = s.strip().lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


class Board:
    def __init__(self, size, cfg):
        self.w, self.h = size
        self.planes = cfg["display"].getint("planes", 2)
        self.lines = 1 + 2 * self.planes   # clock + 2 lines per plane
        self.pitch = max(2, self.h // (self.lines * LINE_H))          # dot pitch in pixels
        self.cols = (self.w // self.pitch) // CHAR_W
        grid_w = self.cols * CHAR_W * self.pitch
        grid_h = self.lines * LINE_H * self.pitch
        self.ox, self.oy = (self.w - grid_w) // 2, (self.h - grid_h) // 2
        c = cfg["colors"]
        self.colors = {k: hex_color(c[k]) for k in ("amber", "blue", "red", "off")}
        self.sprites = {k: self._dot(v, self.pitch) for k, v in self.colors.items()}
        # the clock line uses smaller dots
        self.sp = max(2, self.pitch * 3 // 5)
        self.small = {k: self._dot(v, self.sp) for k, v in self.colors.items()}
        self.s_cols = grid_w // self.sp
        self.s_rows = (LINE_H * self.pitch) // self.sp
        # draw the background (unlit dots) only once
        self.base = pygame.Surface((self.w, self.h))
        self.base.fill((0, 0, 0))
        for gy in range(self.s_rows):
            for gx in range(self.s_cols):
                self.base.blit(self.small["off"], (self.ox + gx * self.sp, self.oy + gy * self.sp))
        for gy in range(LINE_H, self.lines * LINE_H):
            for gx in range(self.cols * CHAR_W):
                self.base.blit(self.sprites["off"], self._xy(gx, gy))

    def header(self, surf, txt, color):
        """Small text centred on the top line."""
        txt = plain(txt)
        x0 = (self.s_cols - len(txt) * CHAR_W + 1) // 2
        y0 = (self.s_rows - CHAR_H) // 2
        for i, ch in enumerate(txt):
            for ry, row in enumerate(FONT.get(ch, [])):
                for rx, bit in enumerate(row):
                    if bit == "1":
                        surf.blit(self.small[color], (self.ox + (x0 + i * CHAR_W + rx) * self.sp,
                                                      self.oy + (y0 + ry) * self.sp))

    def _dot(self, color, p):
        s = pygame.Surface((p, p))
        s.fill((0, 0, 0))
        if p <= 3:
            s.fill(color, (0, 0, p - 1, p - 1))
        else:
            pygame.draw.circle(s, color, (p / 2, p / 2), p * 0.42)
        return s

    def _xy(self, gx, gy):
        return self.ox + gx * self.pitch, self.oy + gy * self.pitch

    def text(self, surf, line, col, txt, color, shift=0):
        """Write text on a line. shift = offset in dots (for scrolling)."""
        lo, hi = 0, self.cols * CHAR_W
        dot = self.sprites[color]
        x0 = col * CHAR_W - shift
        for i, ch in enumerate(plain(txt)):
            cx = x0 + i * CHAR_W
            if cx >= hi:
                break
            glyph = FONT.get(ch)
            if not glyph or cx + CHAR_W <= lo:
                continue
            for ry, row in enumerate(glyph):
                for rx, bit in enumerate(row):
                    if bit == "1" and lo <= cx + rx < hi:
                        surf.blit(dot, self._xy(cx + rx, line * LINE_H + ry))

    def line(self, surf, line, txt, color, step):
        """Short text is centred; long text scrolls from the right edge to the left edge."""
        txt = plain(txt)
        if len(txt) <= self.cols:
            self.text(surf, line, (self.cols - len(txt)) // 2, txt, color)
            return
        period = (len(txt) + self.cols) * CHAR_W
        shift = step % period - self.cols * CHAR_W   # moves 1 dot per frame
        self.text(surf, line, 0, txt, color, shift)

    def render(self, title, planes, status, texts, step):
        surf = self.base.copy()
        clock = datetime.now().strftime("%H:%M")
        head = f"{title}  {clock}" if (len(title) + 7) * CHAR_W <= self.s_cols else clock
        self.header(surf, head, "amber")
        if status is False and not planes:
            self.line(surf, 2, texts["no_connection"], "amber", step)
        elif status is None:
            self.line(surf, 2, texts["loading"], "amber", step)
        elif not planes:
            self.line(surf, 2, texts["no_planes"], "amber", step)
        for i, p in enumerate(planes[: self.planes]):
            flight, info, color = format_row(p)
            self.line(surf, 1 + 2 * i, flight, color, step)
            self.line(surf, 2 + 2 * i, info, color, step)
        return surf


def format_row(p):
    """Return (flight number, route, colour). The route scrolls if it does not fit."""
    r = p.get("route")
    if r:
        info = f"{r['from_city'] or r['from_code']} > {r['to_city'] or r['to_code']}"
        ccs = (r["from_cc"], r["to_cc"])
        color = "blue" if "EE" in ccs else "red" if "PL" in ccs else "amber"
        return plain(r["flight"])[:7], info, color
    return (p["callsign"][:7] or "???"), f"{p['type']} {p['reg']}".strip(), "amber"


# ---------------------------------------------------------------- output

class Framebuffer:
    """Writes the image directly to /dev/fb0 (16- or 32-bit)."""

    def __init__(self, dev="/dev/fb0"):
        sysd = "/sys/class/graphics/" + os.path.basename(dev)
        read = lambda n: open(f"{sysd}/{n}").read().strip()  # noqa: E731
        self.w, self.h = (int(x) for x in read("virtual_size").split(","))
        self.bpp = int(read("bits_per_pixel"))
        self.stride = int(read("stride"))
        masks = {16: (0xF800, 0x07E0, 0x001F, 0), 32: (0xFF0000, 0x00FF00, 0x0000FF, 0)}[self.bpp]
        self.target = pygame.Surface((self.w, self.h), 0, self.bpp, masks)
        self.f = open(dev, "wb")
        self.prev = b""

    @property
    def size(self):
        return self.w, self.h

    def show(self, surf):
        self.target.blit(surf, (0, 0))
        data = self.target.get_buffer().raw
        pitch = self.target.get_pitch()
        if pitch != self.stride:
            row = self.w * self.bpp // 8
            pad = b"\0" * (self.stride - row)
            data = b"".join(data[y * pitch:y * pitch + row] + pad for y in range(self.h))
        # only send changed bands to the screen (the SPI display is slow)
        band = self.stride * 16
        for off in range(0, len(data), band):
            chunk = data[off:off + band]
            if chunk != self.prev[off:off + band]:
                self.f.seek(off)
                self.f.write(chunk)
        self.f.flush()
        # every now and then send the full image to wipe other text (e.g. the console)
        self.count = getattr(self, "count", 0) + 1
        self.prev = data if self.count % 100 else b""


class Window:
    def __init__(self, size):
        pygame.display.init()
        pygame.display.set_caption("Flight tracker")
        self.screen = pygame.display.set_mode(size)
        self.size = size

    def show(self, surf):
        for e in pygame.event.get():
            if e.type == pygame.QUIT or (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE):
                sys.exit(0)
        self.screen.blit(surf, (0, 0))
        pygame.display.flip()


def main():
    cfg = load_config()
    args = sys.argv[1:]
    if "--window" in args or not os.path.exists("/dev/fb0"):
        i = args.index("--window") + 1 if "--window" in args else len(args)
        size = tuple(int(x) for x in args[i].split("x")) if i < len(args) else (480, 320)
        out = Window(size)
    else:
        out = Framebuffer(cfg["display"].get("framebuffer", "/dev/fb0"))

    board = Board(out.size, cfg)
    feed = Feed(cfg)
    feed.start()
    title = cfg["location"].get("title", "PRAHA")
    texts = cfg["texts"]
    fps = cfg["display"].getfloat("fps", 25)
    step = 0
    while True:
        t0 = time.monotonic()
        out.show(board.render(title, feed.planes, feed.ok, texts, step))
        step += 1
        time.sleep(max(0.0, 1 / fps - (time.monotonic() - t0)))


if __name__ == "__main__":
    main()
