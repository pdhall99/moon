# Where's the Moon?

[![Page size](https://img.shields.io/github/size/pdhall99/moon/index.html?label=page%20size)](https://github.com/pdhall99/moon/blob/main/index.html)
![Runtime dependencies](https://img.shields.io/badge/runtime%20dependencies-0-brightgreen)
[![License](https://img.shields.io/github/license/pdhall99/moon)](https://github.com/pdhall99/moon/blob/main/LICENSE)

Check whether the Moon is up and which way to look.

This repository is the source for https://pdhall99.github.io/moon/.
The webpage is a single, self-contained HTML file with no runtime dependencies, adverts or tracking scripts.
All astronomical calculations run in the browser, and your location is stored locally.

## Usage

Open the [webpage](https://pdhall99.github.io/moon/) and tap **Use my location**, or type in a latitude and longitude.
Once you've allowed location access, the page automatically tries to update your location each time you open it.

The page shows:

- the Moon's current phase
- whether the Moon is up
- which direction to look and how many fists above the horizon (a fist at arm's length is about 10°)
- when it next rises or sets
- a warning when it's hard to see, or too close to the Sun to look for

## Accuracy

The Moon's position is calculated using a truncated version of the method described in Jean Meeus's [*Astronomical Algorithms*](https://openlibrary.org/books/OL389940M/Astronomical_algorithms) (2nd edition, 1998, chapter 47), with corrections for the observer's position on Earth and for atmospheric refraction.

The astronomy is tested against [PyEphem](https://github.com/brandon-rhodes/pyephem), with tolerances of 0.1° for altitude, 0.2° for azimuth and 2 minutes for rise and set times.
The comparisons exclude certain cases near the horizon, near the zenith and at high latitudes, where the quantities are less well defined or particularly sensitive to small errors.

"Up" means that the top of the Moon is above an ideal, unobstructed horizon.
The page does not account for clouds, hills, trees or buildings.
Times are shown in the device's time zone.

## Checking the astronomy

`check.py` compares the page's astronomy with [PyEphem](https://rhodesmill.org/pyephem/) at about 1,900 times and places, including what the page reports.
It exits with status 1 if anything is out of tolerance.
To run the checks, you'll need [uv](https://docs.astral.sh/uv/) and [Node.js](https://nodejs.org/):

```shell
uv run check.py
```

## Acknowledgements

This project was developed with AI coding tools.

## Contributing

The webpage is a personal tool, so pull requests and feature requests aren't accepted.
Bug reports are welcome as [issues](https://github.com/pdhall99/moon/issues).
You're welcome to fork the repository and adapt it.

## License

[MIT-0](LICENSE) © 2026 PD Hall
