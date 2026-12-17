from __future__ import annotations

import datetime as _dt
import math
import sys

BEFORE_SUNRISE = _dt.timedelta(hours=1)
FALLBACK = _dt.time(6, 0)
_ZENITH = 90.833


def _solar(jd):
    t = (jd - 2451545.0) / 36525.0
    l0 = (280.46646 + t * (36000.76983 + t * 0.0003032)) % 360.0
    m = 357.52911 + t * (35999.05029 - 0.0001537 * t)
    e = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    mr = math.radians(m)
    c = (math.sin(mr) * (1.914602 - t * (0.004817 + 0.000014 * t))
         + math.sin(2 * mr) * (0.019993 - 0.000101 * t)
         + math.sin(3 * mr) * 0.000289)
    omega = math.radians(125.04 - 1934.136 * t)
    lam = math.radians(l0 + c - 0.00569 - 0.00478 * math.sin(omega))
    eps0 = 23 + (26 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813)))
                 / 60.0) / 60.0
    eps = math.radians(eps0 + 0.00256 * math.cos(omega))
    decl = math.asin(math.sin(eps) * math.sin(lam))
    y = math.tan(eps / 2) ** 2
    l0r = math.radians(l0)
    eqt = 4 * math.degrees(
        y * math.sin(2 * l0r) - 2 * e * math.sin(mr)
        + 4 * e * y * math.sin(mr) * math.cos(2 * l0r)
        - 0.5 * y * y * math.sin(4 * l0r) - 1.25 * e * e * math.sin(2 * mr))
    return decl, eqt


def sunrise(day, lat, lon):
    midnight_jd = day.toordinal() + 1721424.5
    minutes = 720.0 - 4.0 * lon
    phi = math.radians(lat)
    for _ in range(3):
        decl, eqt = _solar(midnight_jd + minutes / 1440.0)
        cos_h = ((math.cos(math.radians(_ZENITH))
                  - math.sin(phi) * math.sin(decl))
                 / (math.cos(phi) * math.cos(decl)))
        if not -1.0 <= cos_h <= 1.0:
            return None
        h = math.degrees(math.acos(cos_h))
        minutes = 720.0 - 4.0 * (lon + h) - eqt
    start = _dt.datetime(day.year, day.month, day.day,
                         tzinfo=_dt.timezone.utc)
    return start + _dt.timedelta(minutes=minutes)


def _place():
    try:
        from . import weather
        p = weather.where()
        if p and p.get("latitude") is not None:
            return float(p["latitude"]), float(p["longitude"])
    except Exception:
        pass
    return None


def morning_at(day=None, place=None):
    day = day or _dt.datetime.now().astimezone().date()
    place = place if place is not None else _place()
    if place:
        up = sunrise(day, *place)
        if up is not None:
            return (up - BEFORE_SUNRISE).astimezone()
    return _dt.datetime.combine(day, FALLBACK).astimezone()


def main():
    day = _dt.datetime.now().astimezone().date()
    place = _place()
    if place:
        up = sunrise(day, *place)
        print(f"  sunrise {up.astimezone():%H:%M}" if up else "  no sunrise today")
    else:
        print("  no place saved")
    print(f"  morning {morning_at(day, place):%a %-d %b %H:%M}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
