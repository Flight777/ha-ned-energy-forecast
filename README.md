# NED Energy Forecast for Home Assistant

[![HACS Custom][hacs-badge]][hacs]
[![Validate][validate-badge]][validate]
[![Tests][tests-badge]][tests]

Unofficial Home Assistant integration for the [Nationaal Energie Dashboard](https://ned.nl) (NED).
It brings the Dutch national **wind and solar production** and **electricity demand** into Home
Assistant: measured values for the current hour and an hourly forecast **up to 7 days ahead**.

The most useful number is the **residual load**: demand minus wind and solar. When it is high,
gas plants set the price, so it is a good early indicator for expensive days on a dynamic
(day-ahead) energy contract, days before the actual prices are published.

> This project is not affiliated with or endorsed by NED. Data © Nationaal Energie Dashboard.

## Sensors

All values are for the Netherlands as a whole, hourly averages, in MW.

| Sensor | Description |
|---|---|
| Wind onshore | Onshore wind production |
| Wind offshore | Offshore wind production |
| Solar | Solar production |
| Electricity load | Total electricity demand on the grid |
| Wind and solar | Sum of the three production series |
| Residual load | Electricity load − wind and solar |
| Wind and solar share | Wind and solar as % of the load |

The state is the value for the current hour: measured where NED has it, forecast otherwise
(attribute `source`). Every sensor has a `forecast` attribute with hourly values from the
current hour onward. *Residual load* and *Wind and solar share* also have a `daily` attribute
with min/mean/max per local day. These attributes are not stored in the recorder.

### Action: `ned_energy_forecast.get_forecast`

Returns hourly values for one or more series, for use in automations and scripts:

```yaml
action: ned_energy_forecast.get_forecast
data:
  series: [residual_load, renewable_share]
  start: "2026-12-04 00:00:00"   # optional, default now
  end: "2026-12-05 00:00:00"     # optional, default end of forecast
response_variable: ned
```

Example: warn when tomorrow's average residual load is high.

```yaml
triggers:
  - trigger: time
    at: "18:00:00"
actions:
  - action: ned_energy_forecast.get_forecast
    data:
      series: [residual_load]
      start: "{{ today_at() + timedelta(days=1) }}"
      end: "{{ today_at() + timedelta(days=2) }}"
    response_variable: ned
  - variables:
      avg: "{{ (ned.residual_load | map(attribute='value') | sum) / (ned.residual_load | count) }}"
  - if: "{{ avg > 13000 }}"
    then:
      - action: notify.notify
        data:
          message: "Tomorrow looks expensive: residual load {{ avg | round(0) }} MW"
```

## Installation

### HACS

1. In HACS, open the menu (⋮) → **Custom repositories**, add
   `https://github.com/Flight777/ha-ned-energy-forecast` as type **Integration**.
2. Download **NED Energy Forecast** and restart Home Assistant.

### Manual

Copy `custom_components/ned_energy_forecast` into your `config/custom_components` folder and
restart Home Assistant.

## Configuration

1. Create a free account on [ned.nl](https://ned.nl) and generate an API key
   (account → API keys). The "usage purposes" you tick there do not limit access.
2. In Home Assistant go to **Settings → Devices & services → Add integration**, search for
   **NED Energy Forecast** and enter the key.

To change the key later use **Reconfigure** on the integration.

## How it works

- Polls the NED API once an hour: forecast (`classification=1`) and measured
  (`classification=2`) values at hourly granularity for onshore wind (type 1), offshore wind
  (type 51, the series ned.nl itself shows), solar (type 2) and electricity load (type 59).
- About 8 requests per hour, far below NED's rate limit.
- If one source fails, its previous values are kept and the other sources still update.

## Removal

Go to **Settings → Devices & services**, open **NED Energy Forecast**, and delete the entry.
Then remove the integration in HACS (or delete the `custom_components/ned_energy_forecast` folder)
and restart.

## License

MIT

[hacs]: https://hacs.xyz
[hacs-badge]: https://img.shields.io/badge/HACS-Custom-41BDF5.svg
[validate]: https://github.com/Flight777/ha-ned-energy-forecast/actions/workflows/validate.yml
[validate-badge]: https://github.com/Flight777/ha-ned-energy-forecast/actions/workflows/validate.yml/badge.svg
[tests]: https://github.com/Flight777/ha-ned-energy-forecast/actions/workflows/tests.yml
[tests-badge]: https://github.com/Flight777/ha-ned-energy-forecast/actions/workflows/tests.yml/badge.svg
