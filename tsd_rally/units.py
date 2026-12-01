"""Distances on screen. Everything is stored in meters, as phone GPS reports it; each event shows
feet and miles by default, or meters and kilometers (settings_json "units": "metric")."""

FT = 0.3048
MI = 1609.344
SYSTEMS = {"imperial": "Feet and miles", "metric": "Meters and km"}


def system(value):
    return value if value in SYSTEMS else "imperial"


def fmt_distance(meters, units="imperial"):
    """'656 ft', '1.2 mi', '200 m', '1.5 km'; '' for None. Short distances are whole feet or meters."""
    if meters is None:
        return ""
    if system(units) == "metric":
        return f"{meters / 1000:.1f} km" if meters >= 1000 else f"{round(meters):,} m"
    feet = meters / FT
    return f"{meters / MI:.1f} mi" if feet >= 5280 else f"{round(feet):,} ft"
