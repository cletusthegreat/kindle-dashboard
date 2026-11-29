#!/usr/bin/env python3
"""Draws the Kindle dashboard: Bloomfield, NY weather + history facts.

Output: dash.png (8-bit grayscale, no alpha) sized for the Kindle screen.
Data: Open-Meteo (weather, no API key) and Wikipedia "On this day" (history).
Optional news: add RSS feeds to NEWS_FEEDS.
Run with --mock to draw from sample data without internet.
"""
import json
import os
import sys
import textwrap
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont

# ---------- settings you might change ----------
PLACE = "Bloomfield, NY"
LAT, LON = 42.894, -77.430
TZ = "America/New_York"
WIDTH, HEIGHT = int(os.getenv("DASH_W", 1072)), int(os.getenv("DASH_H", 1448))  # Paperwhite 4
NEWS_FEEDS = []  # e.g. [("NPR", "https://feeds.npr.org/1001/rss.xml")]
HEADLINES_PER_FEED = 2
HISTORY_LINES = 6  # max lines per history fact
# ------------------------------------------------

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIRS = [os.path.join(HERE, "fonts"), "/usr/share/fonts/truetype/dejavu"]


def F(name, size):
    for d in FONT_DIRS:
        if os.path.exists(os.path.join(d, name)):
            return ImageFont.truetype(os.path.join(d, name), size)
    raise FileNotFoundError(name)
S = WIDTH / 1072  # scale factor so other screen sizes still look right

WMO = {
    0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Cloudy",
    45: "Fog", 48: "Freezing fog", 51: "Light drizzle", 53: "Drizzle",
    55: "Heavy drizzle", 56: "Freezing drizzle", 57: "Freezing drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain",
    67: "Freezing rain", 71: "Light snow", 73: "Snow", 75: "Heavy snow",
    77: "Snow grains", 80: "Rain showers", 81: "Rain showers",
    82: "Heavy showers", 85: "Snow showers", 86: "Heavy snow showers",
    95: "Thunderstorms", 96: "T-storms, hail", 99: "T-storms, hail",
}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "kindle-dashboard/1.0 (https://github.com/cletusthegreat/kindle-dashboard)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def fetch_weather():
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={LAT}&longitude={LON}&timezone={TZ}"
        "&temperature_unit=fahrenheit&wind_speed_unit=mph&precipitation_unit=inch"
        "&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m,relative_humidity_2m"
        "&hourly=temperature_2m,precipitation_probability,weather_code"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset"
        "&forecast_days=6"
    )
    return json.loads(get(url))


def fetch_news():
    out = []
    for name, url in NEWS_FEEDS:
        try:
            root = ET.fromstring(get(url))
            titles = [i.findtext("title", "").strip() for i in root.iter("item")]
            titles = [t for t in titles if t][:HEADLINES_PER_FEED]
            if titles:
                out.append((name, titles))
        except Exception as e:  # one bad feed shouldn't kill the dashboard
            print(f"news feed {name} failed: {e}", file=sys.stderr)
    return out


US_WORDS = (
    "United States", "U.S.", "American", "Congress", "Senate", "Supreme Court",
    "President", "White House", "Washington", "New York", "California", "Texas", "Chicago",
    "Boston", "Philadelphia", "Virginia", "Florida", "Ohio", "Pennsylvania", "Massachusetts",
    "Michigan", "Georgia", "Carolina", "Kentucky", "Tennessee", "Alabama", "Mississippi",
    "Louisiana", "Missouri", "Illinois", "Union Army", "Confederate", "NASA", "Apollo",
    "Alaska", "Hawaii", "Los Angeles", "Detroit", "Pearl Harbor", "Lincoln", "Roosevelt",
)
FUN_WORDS = (
    "film", "movie", "premiere", "television", "TV ", "broadcast", "radio", "album", "song",
    "Billboard", "Broadway", "musical", "Beatles", "Elvis", "Disney", "Hollywood",
    "Academy Award", "Oscar", "Grammy", "Emmy", "comic", "cartoon", "sitcom", "rock and roll", "rock band",
    "concert", "World Series", "Super Bowl", "NFL", "baseball", "video game", "Nintendo",
    "debut",
)


def _score(text):
    us = any(w in text for w in US_WORDS)
    fun = any(w.lower() in text.lower() for w in FUN_WORDS)
    return (4 if us else 0) + (3 if fun else 0)


def fetch_history():
    """Two facts, new each refresh: one from today's date, one from another day this month.
    Leans toward U.S. history and entertainment (movies, TV, music, sports)."""
    import calendar
    import random
    import time
    now = datetime.now(ZoneInfo(TZ))
    rng = random.Random(int(time.time() // 1800))  # changes every 30 minutes
    last = calendar.monthrange(now.year, now.month)[1]
    other = rng.choice([d for d in range(1, last + 1) if d != now.day])
    picks = [(now.day, "ON THIS DAY"),
             (other, f"THIS MONTH IN HISTORY · {now.strftime('%B')} {other}")]
    out = []
    for day, label in picks:
        url = f"https://api.wikimedia.org/feed/v1/wikipedia/en/onthisday/all/{now.month:02d}/{day:02d}"
        try:
            data = json.loads(get(url))
            events = data.get("events", []) + data.get("selected", [])
            seen, pool = set(), []
            for e in events:
                if e.get("text") and e.get("year") and e["text"] not in seen:
                    seen.add(e["text"])
                    pool.append(e)
            weights = [1 + _score(e["text"]) * 3 for e in pool]  # US/entertainment ~10-20x likelier
            e = rng.choices(pool, weights=weights, k=1)[0]
            out.append((label, f"{e['year']}: {e['text']}"))
        except Exception as ex:
            print(f"history failed: {ex}", file=sys.stderr)
    return out


def mock_data():
    now = datetime.now(ZoneInfo(TZ)).replace(minute=0, second=0, microsecond=0)
    from datetime import timedelta
    hourly_times = [(now + timedelta(hours=h)).strftime("%Y-%m-%dT%H:00") for h in range(24)]
    days = [(now.date().toordinal() + i) for i in range(6)]
    from datetime import date
    w = {
        "current": {"temperature_2m": 34.2, "apparent_temperature": 27.0, "weather_code": 71,
                    "wind_speed_10m": 9.4, "relative_humidity_2m": 81},
        "hourly": {"time": hourly_times, "temperature_2m": [30 + (h % 8) for h in range(24)],
                   "precipitation_probability": [20 + 3 * h for h in range(24)],
                   "weather_code": [71, 3, 2, 1] * 6},
        "daily": {"time": [date.fromordinal(d).isoformat() for d in days],
                  "weather_code": [71, 3, 0, 61, 2, 73],
                  "temperature_2m_max": [36, 38, 42, 45, 40, 33],
                  "temperature_2m_min": [25, 27, 30, 35, 31, 22],
                  "precipitation_probability_max": [80, 30, 5, 70, 20, 60],
                  "sunrise": [now.strftime("%Y-%m-%dT07:12")], "sunset": [now.strftime("%Y-%m-%dT16:38")]},
    }
    n = [("NPR", ["Lawmakers reach tentative deal on year-end spending package after weeks of talks",
                  "Holiday travel sets record as millions hit the roads and airports",
                  "Scientists report new findings on long-term effects of air pollution",
                  "How small towns are using broadband grants to bring people back"]),
         ("BBC World", ["Leaders gather for climate summit as pledges come under scrutiny",
                        "Storm brings heavy flooding to coastal regions",
                        "Central bank holds interest rates steady",
                        "Archaeologists uncover ancient city beneath farmland"])]
    hist = [("ON THIS DAY", "1905: Irish nationalist Arthur Griffith founds Sinn Féin as a political party with the main aim of establishing a dual monarchy in Ireland."),
            ("THIS MONTH IN HISTORY · November 9", "1989: The Berlin Wall falls as East German officials open border crossings, allowing citizens to travel freely to West Berlin for the first time in decades, a turning point that leads to German reunification.")]
    return w, n, hist


def fmt_hour(iso):
    return datetime.fromisoformat(iso).strftime("%-I%p").lower().replace("m", "")  # 3p, 11a


def draw(weather, news, history=None):
    img = Image.new("L", (WIDTH, HEIGHT), 255)
    d = ImageDraw.Draw(img)
    M = int(48 * S)  # margin
    now = datetime.now(ZoneInfo(TZ))
    y = int(78 * S)  # top strip left blank for the Kindle's battery readout

    # Header: date + place
    d.text((M, y), now.strftime("%A, %B %-d"), font=F("DejaVuSerif-Bold.ttf", int(52 * S)), fill=0)
    y += int(66 * S)
    d.text((M, y), f"{PLACE}  ·  updated {now.strftime('%-I:%M %p')}", font=F("DejaVuSans.ttf", int(26 * S)), fill=90)
    y += int(50 * S)
    d.line((M, y, WIDTH - M, y), fill=0, width=max(2, int(3 * S)))
    y += int(30 * S)

    # Current conditions
    c = weather["current"]
    temp = f"{round(c['temperature_2m'])}°"
    big = F("DejaVuSans-Bold.ttf", int(190 * S))
    d.text((M - int(8 * S), y - int(20 * S)), temp, font=big, fill=0)
    tw = d.textlength(temp, font=big)
    x2 = M + tw + int(30 * S)
    dl = weather["daily"]
    d.text((x2, y + int(10 * S)), WMO.get(c["weather_code"], "—"), font=F("DejaVuSans-Bold.ttf", int(44 * S)), fill=0)
    small = F("DejaVuSans.ttf", int(30 * S))
    d.text((x2, y + int(72 * S)), f"Feels like {round(c['apparent_temperature'])}°", font=small, fill=40)
    d.text((x2, y + int(112 * S)), f"High {round(dl['temperature_2m_max'][0])}°  Low {round(dl['temperature_2m_min'][0])}°", font=small, fill=40)
    d.text((x2, y + int(152 * S)), f"Wind {round(c['wind_speed_10m'])} mph  ·  Humidity {c['relative_humidity_2m']}%", font=small, fill=40)
    try:
        sr = datetime.fromisoformat(dl["sunrise"][0]).strftime("%-I:%M")
        ss = datetime.fromisoformat(dl["sunset"][0]).strftime("%-I:%M")
        d.text((x2, y + int(192 * S)), f"Sunrise {sr}  ·  Sunset {ss}", font=small, fill=40)
    except Exception:
        pass
    y += int(250 * S)

    # Next 12 hours (every 2 hours)
    h = weather["hourly"]
    nowkey = now.strftime("%Y-%m-%dT%H:00")
    start = h["time"].index(nowkey) if nowkey in h["time"] else 0
    idx = [start + 2 * i for i in range(1, 7) if start + 2 * i < len(h["time"])]
    colw = (WIDTH - 2 * M) / max(1, len(idx))
    lab, val, sm = F("DejaVuSans.ttf", int(26 * S)), F("DejaVuSans-Bold.ttf", int(40 * S)), F("DejaVuSans.ttf", int(24 * S))
    for k, i in enumerate(idx):
        cx = M + colw * k + colw / 2
        for text, font, dy, fill in (
            (fmt_hour(h["time"][i]), lab, 0, 60),
            (f"{round(h['temperature_2m'][i])}°", val, int(34 * S), 0),
            (f"{h['precipitation_probability'][i] or 0}% ☂", sm, int(86 * S), 60),
        ):
            d.text((cx - d.textlength(text, font=font) / 2, y + dy), text, font=font, fill=fill)
    y += int(135 * S)
    d.line((M, y, WIDTH - M, y), fill=150, width=max(1, int(2 * S)))
    y += int(24 * S)

    # 5-day forecast
    dayf, condf = F("DejaVuSans-Bold.ttf", int(30 * S)), F("DejaVuSans.ttf", int(28 * S))
    for i in range(1, min(6, len(dl["time"]))):
        name = datetime.fromisoformat(dl["time"][i]).strftime("%a")
        d.text((M, y), name, font=dayf, fill=0)
        d.text((M + int(110 * S), y), WMO.get(dl["weather_code"][i], "—"), font=condf, fill=30)
        hl = f"{round(dl['temperature_2m_max'][i])}° / {round(dl['temperature_2m_min'][i])}°"
        pp = f"{dl['precipitation_probability_max'][i] or 0}%"
        d.text((WIDTH - M - int(150 * S) - d.textlength(hl, font=dayf), y), hl, font=dayf, fill=0)
        d.text((WIDTH - M - d.textlength(pp, font=condf), y), pp, font=condf, fill=60)
        y += int(44 * S)
    y += int(10 * S)
    d.line((M, y, WIDTH - M, y), fill=0, width=max(2, int(3 * S)))
    y += int(28 * S)

    src, hed = F("DejaVuSans-Bold.ttf", int(26 * S)), F("DejaVuSerif.ttf", int(30 * S))
    wrap_chars = int((WIDTH - 2 * M - 30 * S) / (30 * S * 0.57))

    # History facts
    for label, fact in (history or []):
        room = int((HEIGHT - M - y - 40 * S) // (40 * S))
        if room < 1:
            break
        d.text((M, y), label, font=src, fill=70)
        y += int(40 * S)
        lines = textwrap.wrap(fact, wrap_chars)
        keep = min(HISTORY_LINES, room)
        if len(lines) > keep:
            lines = lines[:keep]
            lines[-1] = lines[-1].rstrip(" ,;.") + "…"
        hist_f = F("DejaVuSerif-Italic.ttf", int(31 * S)) if any(
            os.path.exists(os.path.join(dd, "DejaVuSerif-Italic.ttf")) for dd in FONT_DIRS) else hed
        for ln in lines:
            d.text((M, y), ln, font=hist_f, fill=0)
            y += int(40 * S)
        y += int(30 * S)

    # News (only if feeds are configured)
    line_h = int(38 * S)
    bottom = HEIGHT - M
    for name, titles in news:
        if y + int(40 * S) + line_h * 2 > bottom:
            break
        d.text((M, y), name.upper(), font=src, fill=70)
        y += int(40 * S)
        for t in titles[:HEADLINES_PER_FEED]:
            lines = textwrap.wrap(t, wrap_chars)[:2]
            if y + line_h * len(lines) > bottom:
                break
            d.text((M, y), "•", font=hed, fill=0)
            for ln in lines:
                d.text((M + int(30 * S), y), ln, font=hed, fill=0)
                y += line_h
            y += int(8 * S)
        y += int(10 * S)
    if NEWS_FEEDS and not news:
        d.text((M, y), "News unavailable right now.", font=hed, fill=80)

    return img


def main():
    if "--mock" in sys.argv:
        weather, news, history = mock_data()
        if not NEWS_FEEDS:
            news = []
    else:
        weather, news, history = fetch_weather(), fetch_news() if NEWS_FEEDS else [], fetch_history()
    out = os.path.join(HERE, "out", "dash.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    draw(weather, news, history).save(out, optimize=True)
    print("wrote", out)


if __name__ == "__main__":
    main()
