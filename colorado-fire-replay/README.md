# South Rim fire replay

Can terrain, fuel and recent wind improve a forecast of the next day's mapped wildfire growth? This project replays the July 2025 South Rim fire on real Colorado terrain with the entire fire held out.

Open [web/index.html](web/index.html) after extracting the project. Rotate the surface and select a day or model to see which forecast cells later appeared in the mapped growth. Turn off the next-day overlay to view the issue-time forecast by itself.

![South Rim terrain and the held-out comparison](screenshots/holdout.png)

## Held-out result

Training used 43 days from Cameron Peak, Colorado, and 54 from Cedar Creek, Oregon. The held-out South Rim case has nine daily pairs, including eight with new growth. Across the holdout, each model nominated 200 cells per day and the archive mapped 193 newly burned cells.

| Policy | Mean average precision ↑ | Mean intersection over union ↑ | New cells found |
| --- | ---: | ---: | ---: |
| Distance only · locked baseline | 10.6% | **6.7%** | **128** |
| Burn geometry | 10.4% | 5.9% | 115 |
| Terrain, fuel and wind | **10.7%** | 6.2% | 120 |

The full model missed the preset rule. The paired day-bootstrap interval for its average precision difference was **−2.4 to +2.6 percentage points**. At the same review budget it found eight fewer newly mapped cells than the distance baseline. Mean average precision excludes the one day with no positives. Intersection over union includes it.

![July 14 under the simple distance baseline](screenshots/day-detail.png)

## How it works

1. Rasterize public progression polygons and accumulate the burned footprint through each issue date.
2. Rank cells within six ground kilometers of the mapped footprint for the next date. On the holdout all 193 new cells were inside that domain. The projected 300 m grid is about 235 m on the ground at South Rim.
3. Compare distance, recent burn geometry, or the same geometry plus terrain, fixed 2016 fuel categories and wind observed at the regional airport during the issue day's daylight window.

This is a replay of dated, retrospectively assembled polygons using assumed day-end availability. The archive supplies no independent timestamps for when each polygon was first usable. Airport winds do not directly measure wind at the fire front. One held-out fire and correlated days limit generalization. The 3D mesh is sampled for display. Scores use the full evaluation grid.

## Reproduce

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python sources.py
shasum -a 256 -c sources.sha256
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python replay.py
```

- Historical progression polygons from the National Interagency Fire Center. [Cameron Peak](https://www.arcgis.com/home/item.html?id=eb42fe7222234fd69caddad3cf39b300), [Cedar Creek](https://services3.arcgis.com/T4QMspbfLg3qTGWY/arcgis/rest/services/2022_Cedar_Creek_Fire_Progression/FeatureServer), [South Rim](https://services3.arcgis.com/T4QMspbfLg3qTGWY/arcgis/rest/services/2025_SouthRim_COBCP000068_Progression/FeatureServer)
- Fixed pre-event fire behavior fuel categories from [LANDFIRE LF2016](https://landfire.gov/fuel/fbfm40)
- Elevations from the [AWS Open Data terrain tiles](https://registry.opendata.aws/terrain-tiles/), wind observations via the [Iowa Environmental Mesonet](https://mesonet.agron.iastate.edu/request/download.phtml)
- [Frozen evaluation protocol](PROTOCOL.md)

## Interview prompts

- Why rank cells close to the old perimeter? Explain what this cohort can miss and where to report out-of-domain growth.
- Why evaluate the entire South Rim fire as one holdout? Explain why random cell splits would leak information across one incident.
- Why might observed airport wind make a prediction worse in steep terrain?
- What observed frontier timestamps, additional fires, and regional weather would improve the study?

Built with AI assistance.
