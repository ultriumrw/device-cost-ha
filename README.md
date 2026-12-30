# Device Cost for Home Assistant

<img src="custom_components/device_cost/brand/icon.png" width="96" alt="Device Cost">

Track daily, weekly, monthly and total electricity costs for each appliance using an existing power sensor in watts. Choose a fixed price or a live tariff sensor. No Powercalc installation is required.

## Install through HACS

[Add Device Cost as a HACS custom repository](https://my.home-assistant.io/redirect/hacs_repository/?owner=ultriumrw&repository=device-cost-ha&category=integration)

1. In HACS, open the menu and select **Custom repositories**.
2. Enter `https://github.com/ultriumrw/device-cost-ha` and select **Integration**.
3. Add the repository, download **Device Cost** and restart Home Assistant.

For manual installation, extract `device-cost.zip` from [Releases](https://github.com/ultriumrw/device-cost-ha/releases) into your Home Assistant configuration directory and restart.

## Add an appliance

On first install, open **Settings → Devices & services → Add integration → Device Cost**. Select one or more W sensors and provide one price per kWh. Leave the name blank for multiple appliances. Each gets its own independent entry. For 25p, enter 0.25 GBP or enter 25 and enable the pence setting. Use **Add device** for each additional appliance.

Costs reset at local midnight, on Mondays and on the first of each month. The total continues across periods. Its attributes include yesterday, year, last cycle and hourly running cost. A cycle ends when power falls to or below the configured threshold.

Home Assistant may display a separate device record for the same hardware. The original power sensor is read-only. Removing an appliance entry deletes its saved ledger.

## Find settings and appliances

Home Assistant lists the shared entry and individual appliances under **Devices**. The **All appliances · Settings & summary** entry has the integration's settings cog. It also holds the existing monthly summary for each currency.

An appliance entry such as **Aircon costs** contains the device **Aircon** and its four cost sensors. Suggested appliance names omit trailing measurement labels such as “Current consumption”. The original watt sensor keeps its name. All existing W sensors, including test sensors, remain eligible for discovery.

## Edit an appliance

Under **Settings → Devices & services → Device Cost**, open the appliance's three-dot menu and choose **Reconfigure**. Change its name, cycle threshold, price, shared tariff preference or exclusion from combined totals. The source and currency stay fixed so existing cost history retains its meaning.

Excluded appliances still track all four costs. The summary, chart, ranking, hourly rate and budget use only currently included appliances. Excluding a meter also removes its earlier readings from the combined view. This is useful when a parent meter already includes several monitored smart plugs.

## Dashboard card and monthly budget

After restarting Home Assistant, refresh your browser. Edit a dashboard, select **Add card → Device Cost**, and choose a monthly summary entity. The integration loads the card automatically. If using a manual card, replace the example entity ID with your own.

```yaml
type: custom:device-cost-card
entity: sensor.device_cost_monthly_summary_gbp
title: Electricity costs
```

Use the cog beside **All appliances · Settings & summary** to set a monthly budget for the currency you monitor. If you use more than one currency, choose one before editing its budget. The budget covers all monitored appliances in that currency. A zero budget hides the progress bar. Changing a budget does not reset any cost history.

The card shows the five highest month-to-date costs. The live cost per hour requires a valid power reading and price on every included appliance. The price per kWh is shown only when all included rates match. Costs exclude standing charges and unmonitored devices.

Summary attributes include `hourly`, `rate`, `monthly_budget`, `budget_remaining`, `budget_percent` and `top_five`. Each ranked item contains its name, power source and month-to-date cost.

### Alerts, graph and sensor health

Enable notifications beside the monthly budget to receive a Home Assistant notification at 75%, 90% and 100%. This is off by default. Only the highest newly reached threshold is shown. The same notification updates as spending rises, and saved thresholds prevent repeated alerts after restarts.

Select a bar on the 30-day chart to see that date's recorded cost. Credits appear below zero. Missing days have no cost value. Partial indicates that some currently included appliances lack a reading that day. History accumulates locally from this update onward. The chart does not import recorder history.

Each cost sensor has a `health` attribute for missing or invalid power and tariff readings. Check the card for affected appliances or the summary's `issues` attribute. A valid unchanged reading is not considered a fault. Missing intervals are skipped.

## Monthly summary and comparisons

The **Device Cost monthly summary** sensor shows the current calendar month's cost across loaded appliances. Each currency has a separate summary. Adding or removing an appliance changes the combined amount. Avoid tracking both a whole-house meter and its individual loads if you want to prevent double counting.

Open the sensor attributes to see the appliance count, today, week, year, total, yesterday, last week, last month and projected month. The four existing sensors per appliance keep their IDs. Daily, weekly and monthly sensors also show the previous period and the difference between the current partial period and the entire previous period. Negative differences mean lower spending so far.

The monthly projection adds recorded costs to the estimated cost of the remaining time, based on the average observed cost per second this month. It needs 24 measured hours after installation or upgrade and after each monthly reset. It does not predict future tariff changes. The combined projection waits until every included appliance has enough data. No historical readings are imported. Previous periods may be partial if monitoring started mid-period.

## Shared live price

Open **Settings → Devices & services → Device Cost** and click the cog beside **All appliances · Settings & summary**. This row appears after an appliance loads and also holds the combined summary. Individual appliance entries use the three-dot menu for reconfiguration. Choose the live price per kWh sensor once. Select the pence option only if the reading is in minor currency units. A price of 25 p/kWh and a price of 0.25 GBP/kWh are equivalent.

New forms suggest this sensor. Appliances saved with the suggested live sensor and units follow changes to the shared price source. To use a fixed price instead, clear the live sensor. Select **Apply to all existing appliances** only to replace existing prices. Clearing the shared setting leaves the last tariff on each appliance. Currency labels and past costs are unchanged. No currency conversion is performed.

## Discover power sensors

Once Device Cost is loaded, Home Assistant checks for watt sensors at startup and when new readings appear. Use **Configure** or **Ignore** under **Settings → Devices & services → Discovered**. No costs are created until you submit the form. Home Assistant remembers ignored sensors until you stop ignoring them.

Use **Developer tools → Actions → Device Cost: Rescan power sensors** to scan again. **Add device** also lists eligible sensors for batch setup. Review the suggested tariff before saving.

Discovery uses the entity ID. Renaming a source can make it appear new. Sensors reporting kW, Wh or kWh are excluded.

## Accounting limits

The last power reading applies until the next update. Missing readings and downtime are skipped. Tracking begins at setup. Standing charges are excluded. Negative tariffs are supported. Totals are estimates.

## Development

Run `PYTHONPATH=custom_components/device_cost python -m pytest test_ledger.py test_migration.py test_discovery.py test_summary.py` with pytest and voluptuous installed.
