# /// script
# requires-python = ">=3.9"
# dependencies = ["ephem"]
# ///
"""Check the moon maths in index.html against PyEphem.

Runs the page's astronomy code (between the `// --- astro ---` and
`// --- ui ---` markers) in Node and compares the results with PyEphem for:

- random times and places,
- 2 minutes either side of real moonrises and moonsets,
- new and full moons, and the days around them when the moon is about
  30 degrees from the sun (where the page's sun warning switches),
- a year of times in Svalbard, where the moon can stay up or down for days.

Exits non-zero if anything is out of tolerance.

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
ARCTIC = (78.22, 15.65)  # Longyearbyen, Svalbard
LONDON = PLACES["London"]
START = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
# Maximum allowed differences from PyEphem
TOLERANCE = {
    "altitude (deg)": 0.1,
    "azimuth (deg)": 0.2,
    "lit (%)": 1.0,
    "sun altitude (deg)": 0.1,
    "moon-sun angle (deg)": 0.5,
    # outside the Arctic; there the moon can skim along the horizon for hours, so
    # a tiny difference in height becomes a big difference in time
    "rise/set time (min)": 2.0,
    # at each rise or set either side reports, how much the two disagree about the moon's height
    "rise/set height (deg)": 0.05,
}
DAY_MS = 86400e3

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


def to_ms(date):
    """ephem.Date or datetime -> milliseconds since the epoch"""
    if isinstance(date, float):
        date = ephem.Date(date).datetime().replace(tzinfo=dt.timezone.utc)
    return date.timestamp() * 1000


def observer(lat, lon, ms):
    obs = ephem.Observer()
    obs.lat, obs.lon, obs.elevation = str(lat), str(lon), 0
    obs.date = ephem.Date(dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).replace(tzinfo=None))
    return obs


def margin(moon):
    """Height of the top of the moon above the horizon, as the page defines being up"""
    return math.degrees(moon.alt) + math.degrees(moon.radius)


def random_cases():
    rng = random.Random(1)
    for _ in range(N_CASES):
        lat, lon = rng.choice(list(PLACES.values()))
        yield [to_ms(START + dt.timedelta(seconds=rng.uniform(0, 4 * 365 * 86400))), lat, lon]


def rise_set_cases(events_per_place=4):
    for lat, lon in PLACES.values():
        obs = ephem.Observer()
        obs.lat, obs.lon, obs.date = str(lat), str(lon), START.replace(tzinfo=None)
        found = 0
        while found < 2 * events_per_place:
            for find_next in (obs.next_rising, obs.next_setting):
                try:
                    event = find_next(ephem.Moon())
                except (ephem.AlwaysUpError, ephem.NeverUpError):  # e.g. Reykjavik, some days
                    obs.date += 1
                    continue
                for offset in (-2, 2):
                    yield [to_ms(event) + offset * 60000, lat, lon]
                obs.date = event
                found += 1


def phase_cases(months=12):
    date = ephem.Date(START.replace(tzinfo=None))
    for _ in range(months):
        new, full = ephem.next_new_moon(date), ephem.next_full_moon(date)
        for t in (new - 2.5, new, new + 2.5, full):
            yield [to_ms(float(t)), *LONDON]
        date = ephem.Date(full + 1)


def arctic_cases():
    for hours in range(0, 365 * 24, 6):
        yield [to_ms(START + dt.timedelta(hours=hours)), *ARCTIC]


def main():
    groups = {
        "random": list(random_cases()),
        "near rise/set": list(rise_set_cases()),
        "new/full moon": list(phase_cases()),
        "Svalbard": list(arctic_cases()),
    }
    cases = [case for group in groups.values() for case in group]
    group_of = [name for name, group in groups.items() for _ in group]

    errors = {name: [] for name in TOLERANCE}
    visibility_mismatches = {name: 0 for name in groups}
    pyephem_events = []  # PyEphem's rises and sets, to check against the page afterwards
    for group, (ms, lat, lon), js in zip(group_of, cases, run_page_code(cases)):
        obs = observer(lat, lon, ms)
        moon, sun = ephem.Moon(obs), ephem.Sun(obs)
        alt, az = math.degrees(moon.alt), math.degrees(moon.az)

        # PyEphem treats refraction differently below the horizon, where it doesn't matter
        # (the moon's centre is about 0.25 degrees down when its top edge sets)
        if alt > -0.5:
            errors["altitude (deg)"].append(abs(js["alt"] - alt))
        # azimuth is ill-defined near straight overhead, and only matters when the moon is up
        if 5 < alt < 85:
            errors["azimuth (deg)"].append(abs((js["az"] - az + 180) % 360 - 180))
        errors["lit (%)"].append(100 * abs(js["lit"] - moon.moon_phase))
        # the page ignores refraction for the sun, so compare away from the horizon
        if math.degrees(sun.alt) > 15:
            errors["sun altitude (deg)"].append(abs(js["sunAlt"] - math.degrees(sun.alt)))
        errors["moon-sun angle (deg)"].append(abs(js["elong"] - abs(math.degrees(moon.elong))))

        # disagreeing within a hair's breadth of the horizon doesn't count
        if (margin(moon) > 0) != js["up"] and abs(margin(moon)) > TOLERANCE["rise/set height (deg)"]:
            visibility_mismatches[group] += 1

        for key, find_next in (("rise", obs.next_rising), ("set", obs.next_setting)):
            if js[key] is not None:
                errors["rise/set height (deg)"].append(abs(margin(ephem.Moon(observer(lat, lon, js[key])))))
            try:
                expected = to_ms(float(find_next(ephem.Moon())))
            except (ephem.AlwaysUpError, ephem.NeverUpError):
                continue
            # the page looks 48 hours ahead, so ignore PyEphem's later events
            if expected - ms < 1.95 * DAY_MS:
                # PyEphem's own height at its own rises and sets can be up to 0.1 degrees off zero
                # when the moon skims the horizon, so compare heights rather than assume zero
                pyephem_events.append(([expected, lat, lon], margin(ephem.Moon(observer(lat, lon, expected)))))
                if group != "Svalbard":
                    found = js[key] is not None
                    errors["rise/set time (min)"].append(abs(expected - js[key]) / 60000 if found else math.inf)

    page_at_events = run_page_code([case for case, _ in pyephem_events])
    for (_, pyephem_height), js in zip(pyephem_events, page_at_events):
        errors["rise/set height (deg)"].append(abs(js["margin"] - pyephem_height))

    print(", ".join(f"{name}: {len(group)}" for name, group in groups.items()), "cases")
    failed = any(visibility_mismatches.values())
    for name, values in errors.items():
        worst = max(values)
        ok = worst <= TOLERANCE[name]
        failed |= not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name:22} worst {worst:.3f}  mean {sum(values) / len(values):.3f}  "
              f"(limit {TOLERANCE[name]}, n={len(values)})")
    for name, count in visibility_mismatches.items():
        print(f"{'ok  ' if not count else 'FAIL'} up/down disagreements ({name}): {count} of {len(groups[name])}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
