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

## Discover power sensors

Once Device Cost is loaded, Home Assistant checks for watt sensors at startup and when new readings appear. Use **Configure** or **Ignore** under **Settings → Devices & services → Discovered**. No costs are created until you submit the form. Home Assistant remembers ignored sensors until you stop ignoring them.

Use **Developer tools → Actions → Device Cost: Rescan power sensors** to scan again. **Add device** also lists eligible sensors for batch setup. Review the tariff suggested from the first configured appliance. Changes apply only to the devices selected in that form.

Discovery uses the entity ID. Renaming a source can make it appear new. Sensors reporting kW, Wh or kWh are excluded.

## Accounting limits

The last power reading applies until the next update. Missing readings and downtime are skipped. Tracking begins at setup. Standing charges are excluded. Negative tariffs are supported. Totals are estimates.

## Development

Run `PYTHONPATH=custom_components/device_cost python -m pytest test_ledger.py test_migration.py test_discovery.py` with pytest and voluptuous installed.
