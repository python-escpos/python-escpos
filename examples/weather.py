# /// script
# requires-python = ">=3.11"
# dependencies = ["python-escpos"]
# [tool.uv.sources]
# python-escpos = { path = "../", editable = true }
# ///
"""Weather forecast example.

Adapted script from Adafruit
Weather forecast for Raspberry Pi w/Adafruit Mini Thermal Printer.
Retrieves data from the Open-Meteo API (https://open-meteo.com/), prints
current conditions and forecasts for the next two days.
Open-Meteo is free for non-commercial use and needs no API key.
Weather example using nice bitmaps.
Written by Adafruit Industries.  MIT license.
Adapted and enhanced for escpos library by MrWunderbar666

Icons are Climacons by Adam Whitcroft. The original website and repository
are no longer online; an archived copy of the website is available at
https://web.archive.org/web/2020/https://adamwhitcroft.com/climacons/
"""

import calendar
import json
import time
from datetime import date
from pathlib import Path
from typing import Any, Dict
from urllib.parse import urlencode
from urllib.request import urlopen

from escpos.escpos import Escpos
from escpos.printer import Usb

GRAPHICS_PATH = Path(__file__).resolve().parent / "graphics" / "climacons"
"""Path to the graphics directory"""
DEG = " C"
"""Degree symbol on thermal printer, need to find a
better way to use a proper degree symbol"""
LAT = "22.345490"
"""Latitude of the location"""
LONG = "114.189945"
"""Longitude of the location"""
TEMPERATURE_UNIT = "celsius"
"""Temperature unit; change to "fahrenheit" (and DEG to " F") for Fahrenheit.
Technically you can use any other weather service, of course :)"""

WMO_CODES: Dict[int, tuple[str, str]] = {
    0: ("Clear sky", "clear"),
    1: ("Mainly clear", "partly-cloudy"),
    2: ("Partly cloudy", "partly-cloudy"),
    3: ("Overcast", "cloudy"),
    45: ("Fog", "fog"),
    48: ("Depositing rime fog", "fog"),
    51: ("Light drizzle", "rain"),
    53: ("Moderate drizzle", "rain"),
    55: ("Dense drizzle", "rain"),
    56: ("Light freezing drizzle", "sleet"),
    57: ("Dense freezing drizzle", "sleet"),
    61: ("Slight rain", "rain"),
    63: ("Moderate rain", "rain"),
    65: ("Heavy rain", "rain"),
    66: ("Light freezing rain", "sleet"),
    67: ("Heavy freezing rain", "sleet"),
    71: ("Slight snow fall", "snow"),
    73: ("Moderate snow fall", "snow"),
    75: ("Heavy snow fall", "snow"),
    77: ("Snow grains", "snow"),
    80: ("Slight rain showers", "rain"),
    81: ("Moderate rain showers", "rain"),
    82: ("Violent rain showers", "rain"),
    85: ("Slight snow showers", "snow"),
    86: ("Heavy snow showers", "snow"),
    95: ("Thunderstorm", "rain"),
    96: ("Thunderstorm with slight hail", "rain"),
    99: ("Thunderstorm with heavy hail", "rain"),
}
"""WMO weather interpretation codes used by Open-Meteo,
mapped to a description and the name of a Climacons icon."""


def describe(code: int, is_day: bool = True) -> tuple[str, Path]:
    """Return the description and icon path for a WMO weather code."""
    summary, icon = WMO_CODES.get(code, ("Unknown", "cloudy"))
    if icon in ("clear", "partly-cloudy"):
        icon += "-day" if is_day else "-night"
    return summary, GRAPHICS_PATH / f"{icon}.png"


def forecast(idx: int, data: Dict[str, Any], printer: Escpos) -> None:
    """Dump one forecast line to the printer."""
    daily = data["daily"]
    day = calendar.day_name[date.fromisoformat(daily["time"][idx]).weekday()]
    lo = daily["temperature_2m_min"][idx]
    hi = daily["temperature_2m_max"][idx]
    cond, image = describe(daily["weather_code"][idx])
    print(day, lo, hi, cond)
    printer.set(font="a", height=2, align="left", bold=False, double_height=False)
    printer.text(day + " \n ")
    time.sleep(5)  # Sleep to prevent printer buffer overflow
    printer.text("\n")
    printer.image(str(image))
    printer.text(f"low {lo}{DEG}\n")
    printer.text(f" high {hi}{DEG}\n")
    printer.text(cond)
    printer.text("\n \n")


def fetch_forecast() -> Dict[str, Any]:
    """Fetch the current conditions and a three day forecast from Open-Meteo."""
    params = {
        "latitude": LAT,
        "longitude": LONG,
        "current": "temperature_2m,weather_code,is_day",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min",
        "temperature_unit": TEMPERATURE_UNIT,
        "timezone": "auto",
        "forecast_days": 3,
    }
    url = "https://api.open-meteo.com/v1/forecast?" + urlencode(params)
    with urlopen(url) as response:
        return json.loads(response.read())


def print_weather(data: Dict[str, Any], printer: Escpos) -> None:
    """Print the current conditions and the forecast."""
    printer.print_and_feed(n=1)
    printer.control("LF")
    printer.set(font="a", height=2, align="center", bold=True, double_height=True)
    printer.text("Weather Forecast")
    printer.text("\n")
    printer.set(align="center")

    # Print current conditions
    printer.set(font="a", height=2, align="center", bold=True, double_height=False)
    printer.text("Current conditions: \n")
    current = data["current"]
    cond, image = describe(current["weather_code"], bool(current["is_day"]))
    printer.image(str(image))
    printer.text("\n")

    printer.set(font="a", height=2, align="left", bold=False, double_height=False)
    printer.text(f"{current['temperature_2m']}{DEG} \n")
    printer.text("Sky: " + cond)
    printer.text("\n")
    printer.text("\n")

    # Print forecast for the next two days
    printer.set(font="a", height=2, align="center", bold=True, double_height=False)
    printer.text("Forecast: \n")
    forecast(1, data, printer)
    forecast(2, data, printer)
    printer.cut()
    printer.control("LF")


def main() -> None:
    """Run the example."""
    # Adapt to your needs
    printer = Usb(0x0416, 0x5011, profile="POS-5890")
    print_weather(fetch_forecast(), printer)


if __name__ == "__main__":
    main()
