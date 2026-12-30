"""Names for Device Cost entries and their appliance rows."""

import re

SETTINGS_TITLE = "All appliances · Settings & summary"


def appliance_name(label):
    """Shorten only trailing measurement text, preserving test and source names."""
    clean = re.sub(
        r"(?:\s+|\s*[-–—:]\s*)(?:current consumption|power consumption|active power|current power)(?:\s*\(W\))?$",
        "",
        label.strip(),
        flags=re.IGNORECASE,
    ).strip()
    return clean or label


def cost_title(name):
    return (
        f"{name} costs"
        if not name.casefold().endswith((" cost", " costs"))
        else f"Costs for {name}"
    )


def display_update(entry):
    """Change generated titles once, leaving independently renamed entries alone."""
    data = entry.data
    if data.get("settings_only"):
        return (
            {"title": SETTINGS_TITLE} if entry.title == "Shared tariff settings" else {}
        )
    if "source" not in data or data.get("layout_version") == 1:
        return {}
    name = data.get("name", entry.title)
    if entry.title != name:
        return {}
    source_label = data["source"].split(".", 1)[-1].replace("_", " ")
    if name.casefold() == source_label.casefold():
        name = appliance_name(name)
    return {"title": cost_title(name), "data": dict(data, name=name, layout_version=1)}
