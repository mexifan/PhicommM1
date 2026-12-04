"""Phicomm M1 air detector sensor platform."""

from __future__ import annotations

from datetime import timedelta
import json
import logging
import re
import select
import socket
from typing import Any

import probatio

from homeassistant.components.sensor import PLATFORM_SCHEMA, SensorEntity
from homeassistant.const import CONF_NAME, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType

_LOGGER = logging.getLogger(__name__)

DOMAIN = "phicomm_m1"
DEFAULT_NAME = "Phicomm M1"
SERVER_PORT = 9000
SCAN_INTERVAL = timedelta(seconds=5)

ATTR_TEMPERATURE = "temperature"
ATTR_HUMIDITY = "humidity"
ATTR_PM25 = "pm25"
ATTR_HCHO = "hcho"
ATTR_BRIGHTNESS = "brightness"

BRIGHTNESS_ENTITY_ID = "input_number.phicomm_m1_led"
DEFAULT_BRIGHTNESS = 50

# Message the device expects to keep the TCP connection alive.
HEARTBEAT_MESSAGE = (
    b"\xaaO\x01%F\x119\x8f\x0b\x00\x00\x00\x00\x00\x00\x00\x00"
    b"\xb0\xf8\x93\x11dR\x007\x00\x00\x02"
    b'{"type":5,"status":1}\xff#END#'
)

# Message used to set the display brightness.  The brightness value is
# inserted between the prefix and the suffix.
BRIGHTNESS_PREFIX = (
    b"\xaaO\x01\xf2E\x119\x8f\x0b\x00\x00\x00\x00\x00\x00\x00\x00"
    b'\xb0\xf8\x93\x11T/\x007\x00\x00\x02{"brightness":"'
)
BRIGHTNESS_SUFFIX = b'","type":2}\xff#END#'

PLATFORM_SCHEMA = PLATFORM_SCHEMA.extend(
    {probatio.Optional(CONF_NAME, default=DEFAULT_NAME): cv.string}
)


def _create_server_socket() -> socket.socket:
    """Create the TCP server socket used by the device."""
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.settimeout(1)
    try:
        server_socket.bind(("0.0.0.0", SERVER_PORT))
        server_socket.listen(5)
    except OSError:
        server_socket.close()
        raise
    return server_socket


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Set up the Phicomm M1 sensor from YAML."""
    if discovery_info is not None:
        return

    name = config[CONF_NAME]
    try:
        server_socket = await hass.async_add_executor_job(_create_server_socket)
    except OSError as err:
        _LOGGER.error(
            "Unable to listen on TCP port %s for the Phicomm M1: %s. "
            "Make sure no other program is using this port",
            SERVER_PORT,
            err,
        )
        return

    _LOGGER.info("Phicomm M1 server listening on port %s", SERVER_PORT)
    async_add_entities([PhicommM1Sensor(hass, server_socket, name)])


class PhicommM1Sensor(SensorEntity):
    """Representation of a Phicomm M1 air detector."""

    _attr_should_poll = True

    def __init__(
        self, hass: HomeAssistant, server_socket: socket.socket, name: str
    ) -> None:
        """Initialize the sensor."""
        self._hass = hass
        self._server_socket = server_socket
        self._attr_name = name
        self._clients: list[socket.socket] = []
        self._pm25: float | int | None = None
        self._temperature: str | None = None
        self._humidity: str | None = None
        self._hcho: str | None = None
        self._brightness = DEFAULT_BRIGHTNESS
        self._last_brightness_sent: int | None = None
        self._heartbeat_counter = 0
        self._empty_client_log_counter = 0
        self._shutdown = False

    @property
    def native_value(self) -> float | int | None:
        """Return the PM2.5 value."""
        return self._pm25

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the other values reported by the device."""
        return {
            ATTR_PM25: self._pm25,
            ATTR_TEMPERATURE: self._temperature,
            ATTR_HUMIDITY: self._humidity,
            ATTR_HCHO: self._hcho,
            ATTR_BRIGHTNESS: self._brightness,
        }

    @property
    def available(self) -> bool:
        """Return if the server is still running."""
        return not self._shutdown

    async def async_added_to_hass(self) -> None:
        """Register cleanup when Home Assistant stops."""
        self.async_on_remove(
            self._hass.bus.async_listen_once(
                EVENT_HOMEASSISTANT_STOP, self._handle_hass_stop
            )
        )

    async def async_will_remove_from_hass(self) -> None:
        """Close the server when the entity is removed."""
        self._close_sockets()

    @callback
    def _handle_hass_stop(self, event: Event) -> None:
        """Close the server when Home Assistant stops."""
        self._close_sockets()

    def update(self) -> None:
        """Receive data from the device."""
        if self._shutdown:
            return

        self._heartbeat_counter += 1
        if self._heartbeat_counter >= 8:
            self._send_heartbeat()
            self._heartbeat_counter = 0

        clients = list(self._clients)
        try:
            readable, _, _ = select.select(
                [self._server_socket, *clients], [], [], 0
            )
        except (OSError, ValueError) as err:
            _LOGGER.debug("Phicomm M1 select failed: %s", err)
            return

        if not clients:
            self._empty_client_log_counter += 1
            if self._empty_client_log_counter >= 13:
                _LOGGER.debug("Phicomm M1 has no connected clients")
                self._empty_client_log_counter = 0
        else:
            self._empty_client_log_counter = 0

        self._brightness = self._get_brightness()
        if clients and self._last_brightness_sent != self._brightness:
            message = self._brightness_message(self._brightness)
            sent = False
            for client in clients:
                if self._send_to_client(client, message):
                    sent = True
            if sent:
                self._last_brightness_sent = self._brightness

        for client in readable:
            if client is self._server_socket:
                self._accept_client()
            elif client in self._clients:
                self._read_client(client)

    def _get_brightness(self) -> int:
        """Return the configured display brightness."""
        state = self._hass.states.get(BRIGHTNESS_ENTITY_ID)
        if state is None:
            return DEFAULT_BRIGHTNESS
        try:
            return int(round(float(state.state)))
        except (TypeError, ValueError):
            return DEFAULT_BRIGHTNESS

    @staticmethod
    def _brightness_message(brightness: int) -> bytes:
        """Build the brightness command for the device."""
        return BRIGHTNESS_PREFIX + str(brightness).encode() + BRIGHTNESS_SUFFIX

    def _send_to_client(self, client: socket.socket, message: bytes) -> bool:
        """Send a message to a client and close broken connections."""
        try:
            client.sendall(message)
            return True
        except OSError as err:
            _LOGGER.warning("Phicomm M1 send failed: %s", err)
            self._close_client(client)
            return False

    def _send_heartbeat(self) -> None:
        """Send a heartbeat to every connected client."""
        for client in list(self._clients):
            self._send_to_client(client, HEARTBEAT_MESSAGE)

    def _accept_client(self) -> None:
        """Accept a new device connection."""
        try:
            client, addr = self._server_socket.accept()
        except OSError as err:
            _LOGGER.debug("Phicomm M1 accept failed: %s", err)
            return

        client.settimeout(1)
        self._clients.append(client)
        _LOGGER.info("Phicomm M1 client connected from %s", addr)
        self._send_to_client(client, HEARTBEAT_MESSAGE)
        self._send_to_client(client, self._brightness_message(self._brightness))
        self._last_brightness_sent = self._brightness

    def _read_client(self, client: socket.socket) -> None:
        """Read and process data from a client."""
        try:
            data = client.recv(1024)
        except OSError as err:
            _LOGGER.warning("Phicomm M1 receive failed: %s", err)
            self._close_client(client)
            return

        if not data:
            _LOGGER.info("Phicomm M1 client disconnected")
            self._close_client(client)
            return

        payload = self._parse_json_data(data)
        if payload is None:
            return

        try:
            self._pm25 = payload["value"]
            self._temperature = format(float(payload["temperature"]), ".1f")
            self._humidity = format(float(payload["humidity"]), ".1f")
            self._hcho = format(float(payload["hcho"]) / 1000, ".2f")
        except (KeyError, TypeError, ValueError) as err:
            _LOGGER.warning("Phicomm M1 sent invalid data %s: %s", payload, err)
            return

        self._empty_client_log_counter = 0

    @staticmethod
    def _parse_json_data(data: bytes) -> dict[str, Any] | None:
        """Extract the JSON object from a device packet."""
        text = data.decode("utf-8", errors="ignore")
        matches = re.findall(r"(\{.*?\})", text, re.MULTILINE)
        if not matches:
            return None

        try:
            payload = json.loads(matches[-1])
        except (TypeError, ValueError) as err:
            _LOGGER.debug("Phicomm M1 sent invalid JSON %s: %s", matches[-1], err)
            return None

        return payload if isinstance(payload, dict) else None

    def _close_client(self, client: socket.socket) -> None:
        """Close a client connection."""
        try:
            client.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            client.close()
        except OSError:
            pass
        try:
            self._clients.remove(client)
        except ValueError:
            pass

    def _close_sockets(self) -> None:
        """Close the server and all client connections."""
        if self._shutdown:
            return
        self._shutdown = True
        for client in list(self._clients):
            self._close_client(client)
        self._clients.clear()
        try:
            self._server_socket.close()
        except OSError:
            pass
