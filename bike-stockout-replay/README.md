# Oslo bike stockout replay

Which actively renting Oslo bike-share stations will have zero bikes in 30 minutes? This offline project joins archived station status, readings from the nearest four peer stations, Oslo local time, and weather reports from Gardermoen airport. It ranks stations under an eight-nomination inspection budget.

Download the project and open [web/index.html](web/index.html). Pick a September day to see how often the nominated stations were actually empty.

![September holdout scores and daily nomination precision](screenshots/holdout.png)

## Held-out result

September 2025 contributed **80,283 forecasts**, with **2,466 stockout outcomes** across 267 stations. The station-trend baseline was selected on August data. All policies were then fitted through August.

| Policy | Brier ↓ | Log loss ↓ | Average precision ↑ | Top-eight precision ↑ | Top-eight recall ↑ |
| --- | ---: | ---: | ---: | ---: | ---: |
| Inventory | 0.02502 | 0.08731 | 21.7% | 20.4% | 33.7% |
| Station trend | 0.02411 | 0.08280 | 29.9% | 23.8% | 39.3% |
| Peers + weather | **0.02379** | **0.08172** | **32.0%** | **25.6%** | **42.3%** |

The full model met the preset rule. At identical budgets, it identified 1,042 stockout outcomes in 4,069 nominations, versus 969 for the baseline. Precision gained **1.8 percentage points** with a paired day-bootstrap interval of **+0.9 to +2.6 points**. Brier fell by 0.00031, with an interval of −0.00046 to −0.00017. The gain is small and comes from one month in one network.

![September 18 detail with 43 observed stockouts caught versus 36 under the selected baseline](screenshots/day-detail.png)

## How it works

- **Inventory** uses the latest bikes and docks available at the issue time.
- **Station trend** adds recent inventory changes, age of the latest snapshot, and local calendar features.
- **Peers + weather** adds nearby bike availability, neighbor inventory changes, and weather reported at least 20 minutes before issue.
- Every model uses the same gradient boosting settings and the same eligible station-hours. The label is whether an actively renting station had zero bikes at 30 minutes after issue.

The archive records station updates at irregular intervals. An observation expires after 90 minutes. Of the 86,157 station-hours that were eligible at issue, 80,283 later had an eligible outcome, or 93.2%. The ranking replay uses that common scored cohort. Its quota describes which sites a team would inspect. The available data do not establish unobserved trip demand, action feasibility, or the effect of moving bikes.

## Reproduce

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python prepare.py
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python evaluate.py
```

The five station files and METAR responses total about 12 MB. The pipeline verifies SHA-256 before reading them. The portfolio contains generated model summaries and daily aggregate counts.

- Bike-share data by CityBikes contributors and available under [ODbL v1.0](https://opendatacommons.org/licenses/odbl/1-0/). [CityBikes archive](https://data.citybik.es/)
- The upstream Oslo City Bike station feed is published under the Norwegian Licence for Open Government Data 2.0. [Oslo City Bike open data](https://oslobysykkel.no/en/open-data/realtime)
- Gardermoen METAR observations are from the Iowa Environmental Mesonet historical ASOS station archive. They describe regional conditions rather than readings at each dock. The release lag is an explicit assumption. [IEM weather archive](https://mesonet.agron.iastate.edu/request/download.phtml)

## Interview prompts

- How do you join sparse status events to a forecast time? Walk through the row used at issue and the different row used as its future label.
- Why use both Brier loss and a fixed nomination budget? Explain how calibrated probability and alert ranking answer different operational questions.
- Why can 30 days of this replay show ranking improvement without validating actual rebalancing routes?
- Where could the estimate fail to generalize? Discuss duration-dependent missingness, different stockout prevalence, seasonality, and the airport proxy.

Built with AI assistance. See [the frozen protocol](PROTOCOL.md) for the cutoff, split and win rule.
