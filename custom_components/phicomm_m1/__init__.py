"""Phicomm M1 air detector integration."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers.typing import ConfigType

DOMAIN = "phicomm_m1"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the Phicomm M1 integration.

    The integration is configured through the sensor platform in YAML.
    """
    return True
