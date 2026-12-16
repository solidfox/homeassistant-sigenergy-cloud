"""Tests for Sigenergy AI forecast curve sensors."""

from __future__ import annotations

import json
import sys
import types
import unittest
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

from test_number import _load

MAX_HA_RECORDER_ATTR_BYTES = 16384


def _install_sensor_stubs() -> None:
    """Add the Home Assistant pieces sensor.py imports."""
    sensor_mod = types.ModuleType("homeassistant.components.sensor")

    class SensorDeviceClass(StrEnum):
        BATTERY = "battery"
        CURRENT = "current"
        ENERGY = "energy"
        ENUM = "enum"
        MONETARY = "monetary"
        POWER = "power"
        TEMPERATURE = "temperature"
        TIMESTAMP = "timestamp"
        VOLTAGE = "voltage"

    class SensorStateClass(StrEnum):
        MEASUREMENT = "measurement"
        TOTAL_INCREASING = "total_increasing"

    @dataclass(frozen=True, kw_only=True)
    class SensorEntityDescription:
        key: str
        translation_key: str | None = None
        device_class: Any = None
        state_class: Any = None
        native_unit_of_measurement: str | None = None
        suggested_display_precision: int | None = None
        entity_category: Any = None
        entity_registry_enabled_default: bool = True
        icon: str | None = None

    class SensorEntity:
        pass

    sensor_mod.SensorDeviceClass = SensorDeviceClass
    sensor_mod.SensorEntity = SensorEntity
    sensor_mod.SensorEntityDescription = SensorEntityDescription
    sensor_mod.SensorStateClass = SensorStateClass

    ha_const = sys.modules["homeassistant.const"]
    ha_const.EntityCategory = types.SimpleNamespace(
        CONFIG="config",
        DIAGNOSTIC="diagnostic",
    )
    ha_const.UnitOfEnergy = types.SimpleNamespace(KILO_WATT_HOUR="kWh")
    ha_const.UnitOfTemperature = types.SimpleNamespace(CELSIUS="°C")
    ha_const.UnitOfElectricPotential = types.SimpleNamespace(VOLT="V")

    ha_util = types.ModuleType("homeassistant.util")
    dt_util = types.ModuleType("homeassistant.util.dt")
    dt_util.DEFAULT_TIME_ZONE = UTC
    dt_util.now = lambda: datetime(2026, 12, 16, 0, 0, tzinfo=UTC)
    dt_util.as_local = lambda value: value
    dt_util.parse_datetime = datetime.fromisoformat
    ha_util.dt = dt_util

    sys.modules.setdefault("homeassistant.components.sensor", sensor_mod)
    sys.modules.setdefault("homeassistant.util", ha_util)
    sys.modules.setdefault("homeassistant.util.dt", dt_util)


_install_sensor_stubs()
sensor = _load("sensor")


class ForecastCurveSensorAttributesTest(unittest.TestCase):
    def _coordinator_with_72h_curves(self) -> Any:
        start = datetime(2026, 12, 16, 0, 0, tzinfo=UTC)
        points = [
            {
                "time": (start + timedelta(minutes=15 * idx)).strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
                "value": round(1.2345 + (idx % 17) * 0.1111, 4),
            }
            for idx in range(289)
        ]
        payload = {
            "nowTime": "2026-12-16 00:00:00",
            "pvList": points,
            "loadList": points,
            "socList": points,
            "buyPrice": points,
            "sellPrice": points,
        }
        return types.SimpleNamespace(
            data={
                "prediction_data": payload,
                "prediction_data_fetched_at": "2026-12-16T00:00:05+00:00",
                "prediction_data_refresh_interval_minutes": 30,
            }
        )

    def test_72h_forecast_attributes_stay_under_recorder_limit(self) -> None:
        coordinator = self._coordinator_with_72h_curves()

        for description in sensor.FORECAST_CURVE_SENSORS:
            with self.subTest(key=description.key):
                entity = sensor.SigenForecastCurveSensor(
                    coordinator, "station-1", description
                )
                attrs = entity.extra_state_attributes

                self.assertEqual(attrs["points"], 289)
                self.assertEqual(len(attrs["timestamps"]), 289)
                self.assertEqual(len(attrs[description.values_key]), 289)
                self.assertNotIn("timestamps_json", attrs)
                self.assertNotIn(f"{description.values_key}_json", attrs)

                encoded_bytes = len(
                    json.dumps(attrs, separators=(",", ":")).encode("utf-8")
                )
                self.assertLess(
                    encoded_bytes,
                    MAX_HA_RECORDER_ATTR_BYTES,
                    f"{description.key} serialized attributes ({encoded_bytes} B) "
                    f"exceed HA recorder limit ({MAX_HA_RECORDER_ATTR_BYTES} B)",
                )


if __name__ == "__main__":
    unittest.main()
