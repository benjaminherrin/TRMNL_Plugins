#!/usr/bin/env python3
"""A random Tesla for the Tessie previews: a model, paint and wheels Tesla's image address is known to draw together, and
random readings, as Tessie's four answers. TESSIE_CAR="Model Y 2025/UltraRed/Crossflow19" repeats a particular one (a part left
out is random). check_layouts.sh uses it on every run; by hand, it prints a car and the readings the preview would show:
    python3 scripts/random_tesla.py
Standard library only."""

import json
import os
import pathlib
import random
import time

OLD_PAINTS = "PearlWhite SolidBlack MidnightSilver DeepBlue RedMulticoat"
# car: (car_type, the VIN's fourth character, its model years, paints, wheels), all as Tesla's API names them
CARS = {
    "Model 3": ("model3", "3", "HJKLMNP", OLD_PAINTS + " SilverMetallic ObsidianBlack",
                "Pinwheel18 PinwheelRefresh18 Stiletto19 StilettoRefresh19 Stiletto20 UberTurbine20Gunpowder"),
    "Model 3 2024": ("model3", "3", "RST", "PearlWhite SolidBlack DeepBlue StealthGrey UltraRed Quicksilver DiamondBlack MarineBlue",
                     "Photon18 Glider18 Helix19 Nova19"),
    "Model Y": ("modely", "Y", "LMNPR", OLD_PAINTS + " Quicksilver MidnightCherryRed StealthGrey UltraRed",
                "Gemini19Square Apollo19 Apollo19MetallicShadow Induction20Black UberTurbine21Black"),
    "Model Y 2025": ("modely", "Y", "ST", "PearlWhite DiamondBlack StealthGrey Quicksilver UltraRed GlacierBlue MarineBlue DeepBlue",
                     "Crossflow19 HelixV220 HelixV220Dark ArachnidV221"),
    "Model S": ("models", "S", "CDEFG", "White Black Silver Grey Green Brown Blue SigRed Pearl",
                "Base19 Turbine19 Aero19 Silver21 Super21Gray"),
    "Model S 2016": ("models2", "S", "GHJKL", OLD_PAINTS + " ObsidianBlack TitaniumCopper SilverMetallic",
                     "Slipstream19Carbon AeroTurbine19 TwinTurbine21Carbon Arachnid21Grey"),
    "Model S 2021": ("lychee", "S", "MNPR", OLD_PAINTS + " UltraRed StealthGrey LunarSilver", "Tempest19SonicSilver Arachnid21"),
    "Model S 2025": ("lychee", "S", "T", "PearlWhite DiamondBlack FrostBlue UltraRed StealthGrey LunarSilver", "Standard19"),
    "Model X": ("modelx", "X", "GHJKL", OLD_PAINTS + " ObsidianBlack TitaniumCopper SilverMetallic",
                "AeroTurbine20 Slipstream20Carbon Helix20 Turbine22 Turbine22Dark"),
    "Model X 2021": ("tamarind", "X", "MNPR", OLD_PAINTS + " UltraRed StealthGrey LunarSilver", "Cyberstream NewTurbine22Black"),
    "Model X 2025": ("tamarind", "X", "T", "PearlWhite DiamondBlack FrostBlue UltraRed StealthGrey LunarSilver", "Riptide20 Halo22"),
    "Cybertruck": ("cybertruck", "C", "PRST", "DefaultColor", "CtBase20 CtPremium20"),
}
NAMES = "Ember Comet Juniper Biscuit Nimbus Pepper Atlas Mochi Falcon Willow Domino Maple".split()


def answers(fixtures: pathlib.Path) -> tuple[list, str]:
    """Tessie's four answers, in the polling URL's order, and the car's name."""
    data = [json.loads((fixtures / f"{n}.json").read_text()) for n in ("state", "drives", "battery_health", "location")]
    state, drives, health, _ = data
    asked = (os.environ.get("TESSIE_CAR", "") + "//").split("/")
    car = asked[0] or random.choice(list(CARS))
    if car not in CARS:
        raise SystemExit(f"TESSIE_CAR: no {car!r}; one of: {', '.join(CARS)}")
    kind, letter, years, paints, wheels = CARS[car]
    paint, wheel = asked[1] or random.choice(paints.split()), asked[2] or random.choice(wheels.split())
    now, vin = int(time.time()), f"5YJ{letter}E1EA1{random.choice(years)}F000000"  # not a real car's
    charging, limit = random.random() < 0.5, random.choice([80, 80, 90, 100])
    battery = random.randint(18, limit - 2)
    state.update(vin=vin, display_name=random.choice(NAMES), vehicle_config={"car_type": kind, "exterior_color": paint, "wheel_type": wheel})
    state["vehicle_state"].update(vehicle_name=state["display_name"], odometer=round(random.uniform(900, 88000), 1),
                                  locked=random.random() < 0.9, sentry_mode=random.random() < 0.6)
    miles = round(battery * random.uniform(2.6, 3.3), 1)
    state["charge_state"].update(battery_level=battery, usable_battery_level=battery - 1, battery_range=miles, ideal_battery_range=miles,
                                 est_battery_range=round(miles * 0.85, 1), charge_limit_soc=limit)
    if not charging:
        state["charge_state"].update(charging_state="Disconnected", minutes_to_full_charge=0, time_to_full_charge=0, charger_power=0,
                                     charge_rate=0, charger_actual_current=0, charge_port_door_open=False, conn_charge_cable="<invalid>")
    else:
        minutes = (limit - battery) * 6
        state["charge_state"].update(minutes_to_full_charge=minutes, time_to_full_charge=round(minutes / 60, 2))
    state["climate_state"].update(inside_temp=round(random.uniform(15, 25), 1), outside_temp=round(random.uniform(-4, 30), 1))
    for part in ("charge_state", "climate_state", "drive_state", "vehicle_state"):
        state[part]["timestamp"] = (now - 240) * 1000
    ended = now - random.randint(1, 20) * 3600
    drives["results"][0].update(started_at=ended - 2200, ended_at=ended, starting_battery=min(battery + 9, 100), ending_battery=min(battery + 4, 100))
    health["results"][0].update(vin=vin, odometer=state["vehicle_state"]["odometer"])
    return data, f"{car}/{paint}/{wheel}"


def polled(data: list, settings: dict) -> dict:
    """The answers a plugin with these settings polls, as LaraPaper holds them (polling_url in tessie/src/settings.yml)."""
    (state, drives, health, location), layout = data, settings.get("layout_style", "dashboard")
    asked = [state, drives] + [health] * (layout in ("dashboard", "list")) + [location] * bool(settings.get("show_location", True))
    return {f"IDX_{i}": answer for i, answer in enumerate(asked)}


if __name__ == "__main__":
    readings, chosen = answers(pathlib.Path(__file__).resolve().parents[1] / "tessie" / "tests" / "fixtures")
    print(chosen)
    print(json.dumps(readings[0], indent=1))
