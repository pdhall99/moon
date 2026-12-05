# /// script
# requires-python = ">=3.9"
# dependencies = ["ephem"]
# ///
"""Check the moon maths in index.html against PyEphem.

Runs the page's astronomy code (between the `// --- astro ---` and
`// --- ui ---` markers) in Node for random times and places, and compares
the results with PyEphem. Exits non-zero if anything is out of tolerance.

Needs Node.js on the PATH. Run with `uv run check.py`, or
`pip install ephem` and then `python check.py`.
"""

import datetime as dt
import json
import math
import random
import subprocess
import sys
from pathlib import Path

import ephem

N_CASES = 300
PLACES = {
    "London": (51.5, -0.13),
    "Edinburgh": (55.95, -3.19),
    "Reykjavik": (64.15, -21.94),
    "New York": (40.71, -74.0),
    "Singapore": (1.35, 103.82),
    "Sydney": (-33.87, 151.21),
    "Ushuaia": (-54.8, -68.3),
}
# Maximum allowed differences from PyEphem
TOLERANCE = {
    "altitude (deg)": 0.1,
    "azimuth (deg)": 0.2,
    "lit (%)": 1.0,
    "sun altitude (deg)": 0.1,
    "moon-sun angle (deg)": 0.5,
    "moonrise (min)": 2.0,
    "moonset (min)": 2.0,
}

JS_RUNNER = """
const src = require('fs').readFileSync(process.argv[1], 'utf8')
  .split('// --- astro ---')[1].split('// --- ui ---')[0];
eval(src + ';globalThis.moonAt = moonAt; globalThis.riseSet = riseSet;');
const cases = JSON.parse(require('fs').readFileSync(0, 'utf8'));
console.log(JSON.stringify(cases.map(([t, lat, lon]) => {
  const m = moonAt(new Date(t), lat, lon), r = riseSet(new Date(t), lat, lon);
  return { ...m, rise: r.rise ? +r.rise : null, set: r.set ? +r.set : null };
})));
"""


def run_page_code(cases):
    html = Path(__file__).with_name("index.html")
    result = subprocess.run(
        ["node", "-e", JS_RUNNER, str(html)],
        input=json.dumps(cases),
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


def main():
    rng = random.Random(1)
    start = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
    cases = []
    for _ in range(N_CASES):
        lat, lon = rng.choice(list(PLACES.values()))
        t = start + dt.timedelta(seconds=rng.uniform(0, 4 * 365 * 86400))
        cases.append([t.timestamp() * 1000, lat, lon])

    errors = {name: [] for name in TOLERANCE}
    visibility_mismatches = 0
    for (ms, lat, lon), js in zip(cases, run_page_code(cases)):
        obs = ephem.Observer()
        obs.lat, obs.lon, obs.elevation = str(lat), str(lon), 0
        obs.date = ephem.Date(dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).replace(tzinfo=None))
        moon, sun = ephem.Moon(obs), ephem.Sun(obs)
        alt, az = math.degrees(moon.alt), math.degrees(moon.az)

        # PyEphem treats refraction differently well below the horizon, where it doesn't matter
        if alt > -1:
            errors["altitude (deg)"].append(abs(js["alt"] - alt))
        # azimuth is ill-defined near straight overhead, and only matters when the moon is up
        if 5 < alt < 85:
            errors["azimuth (deg)"].append(abs((js["az"] - az + 180) % 360 - 180))
        errors["lit (%)"].append(100 * abs(js["lit"] - moon.moon_phase))
        # the page ignores refraction for the sun, so compare away from the horizon
        if math.degrees(sun.alt) > 15:
            errors["sun altitude (deg)"].append(abs(js["sunAlt"] - math.degrees(sun.alt)))
        errors["moon-sun angle (deg)"].append(abs(js["elong"] - abs(math.degrees(moon.elong))))

        if (alt + math.degrees(moon.radius) > 0) != js["up"]:
            visibility_mismatches += 1

        for key, find_next in (("rise", obs.next_rising), ("set", obs.next_setting)):
            try:
                expected = find_next(ephem.Moon()).datetime().replace(tzinfo=dt.timezone.utc).timestamp() * 1000
            except (ephem.AlwaysUpError, ephem.NeverUpError):
                continue
            # the page looks 48 hours ahead; PyEphem may find a later event
            if js[key] is None:
                if expected - ms < 47 * 3600e3:
                    errors[f"moon{key} (min)"].append(math.inf)
            else:
                errors[f"moon{key} (min)"].append(abs(expected - js[key]) / 60000)

    failed = visibility_mismatches > 0
    for name, values in errors.items():
        worst = max(values)
        ok = worst <= TOLERANCE[name]
        failed |= not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name:22} worst {worst:.3f}  mean {sum(values) / len(values):.3f}  "
              f"(limit {TOLERANCE[name]}, n={len(values)})")
    print(f"{'ok  ' if not visibility_mismatches else 'FAIL'} up/down disagreements: {visibility_mismatches} of {N_CASES}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
