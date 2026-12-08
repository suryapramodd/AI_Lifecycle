"""Environmental data: synthetic generator and CSV parser.
Both return rows shaped (recorded_at, pm25, pm10, temperature, humidity, wind_speed)."""
import re
from datetime import datetime, timedelta

import numpy as np
import pandas as pd


def generate(n=3000, start=None, drift="none", seed=None):
    """Synthetic hourly air-quality readings sampled across one year.
    drift: 'none' | 'mild' | 'strong'  -> shifts weather and the PM10/PM2.5 relationship."""
    rng = np.random.default_rng(seed)
    start = start or datetime(2024, 1, 1)
    offsets = np.sort(rng.integers(0, 365 * 24, n))
    ts = [start + timedelta(hours=int(h)) for h in offsets]
    hour = np.array([t.hour for t in ts])
    month = np.array([t.month for t in ts])
    season = np.cos((month - 1) / 12 * 2 * np.pi)            # +1 winter, -1 summer
    daily = np.sin((hour - 9) / 24 * 2 * np.pi)
    temp = 25 - 8 * season + 5 * daily + rng.normal(0, 2, n)
    hum = 60 + 15 * season - 12 * daily + rng.normal(0, 8, n)
    wind = rng.gamma(2.2, 1.6, n)
    ratio, extra = 1.6, 0.0
    if drift == "mild":
        temp += 4; wind *= 0.8; extra, ratio = 12, 1.35
    elif drift == "strong":
        temp += 8; hum += 12; wind *= 0.6; extra, ratio = 30, 1.1
    hum = np.clip(hum, 10, 100)
    wind = np.clip(wind, 0.2, 25)
    rush = np.exp(-((hour - 9) / 2.5) ** 2) + np.exp(-((hour - 20) / 3) ** 2)
    pm25 = np.clip(25 + 30 * season + 25 * rush - 4.5 * wind + 0.25 * (hum - 60)
                   + extra + rng.normal(0, 8, n), 3, 400)
    pm10 = np.clip(pm25 * ratio + rng.normal(10, 10, n), 5, 600)
    return [(ts[i], round(float(pm25[i]), 2), round(float(pm10[i]), 2), round(float(temp[i]), 2),
             round(float(hum[i]), 2), round(float(wind[i]), 2)) for i in range(n)]


_ALIASES = {
    "recorded_at": {"timestamp", "datetime", "date", "time", "recordedat", "datetimeutc"},
    "pm25": {"pm25", "pm2_5", "pm25ugm3"},
    "pm10": {"pm10", "pm10ugm3"},
    "temperature": {"temperature", "temp", "tempc"},
    "humidity": {"humidity", "hum", "rh"},
    "wind_speed": {"windspeed", "wind", "windspeedms"},
}


def parse_csv(file):
    """Read an uploaded CSV with flexible headers (PM2.5, PM10, temperature, humidity, wind speed, timestamp)."""
    df = pd.read_csv(file)
    rename = {}
    for col in df.columns:
        key = re.sub(r"[^a-z0-9]", "", str(col).lower())
        for target, names in _ALIASES.items():
            if key in names or key.replace("_", "") in names:
                rename[col] = target
    df = df.rename(columns=rename)
    missing = [c for c in _ALIASES if c not in df.columns]
    if missing:
        raise ValueError("CSV is missing columns: " + ", ".join(missing))
    df = df[list(_ALIASES)].copy()
    df["recorded_at"] = pd.to_datetime(df["recorded_at"], errors="coerce")
    df = df.dropna(subset=["recorded_at", "pm25"])
    for c in ("pm10", "temperature", "humidity", "wind_speed"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
        df[c] = df[c].fillna(df[c].median())
    df["pm25"] = pd.to_numeric(df["pm25"], errors="coerce")
    df = df.dropna(subset=["pm25"])
    df = df[(df.pm25 >= 0) & (df.pm10 >= 0) & df.humidity.between(0, 100) & (df.wind_speed >= 0)]
    if df.empty:
        raise ValueError("No valid rows found in the CSV after cleaning.")
    return [(r.recorded_at.to_pydatetime(), float(r.pm25), float(r.pm10), float(r.temperature),
             float(r.humidity), float(r.wind_speed)) for r in df.itertuples()]
