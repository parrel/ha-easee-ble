"""Actions: RFID keys, a per-phase circuit limit, and a raw command.

Keys are a list, not a state: there is no field that reports them, so they are
actions rather than entities. Note these are the charger's *local* keys, the
ones that work with no network. A tag paired through the Easee app belongs to
the account in the cloud and never appears here.

The per-phase circuit limit is an action because three values set at once do
not fit a single number entity.

The raw command sends any COMMAND-channel id with its arguments, for commands
the integration has no entity for.
"""

from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_DEVICE_ID
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN
from .coordinator import EaseeBleCoordinator

SERVICE_LIST_RFID_KEYS = "list_rfid_keys"
SERVICE_ADD_RFID_KEY = "add_rfid_key"
SERVICE_REMOVE_RFID_KEY = "remove_rfid_key"
SERVICE_SET_DYNAMIC_CIRCUIT_CURRENT = "set_dynamic_circuit_current"
SERVICE_SEND_COMMAND = "send_command"

ATTR_NAME = "name"
ATTR_TOKEN = "token"
ATTR_KEYS = "keys"
ATTR_CURRENT_P1 = "current_p1"
ATTR_CURRENT_P2 = "current_p2"
ATTR_CURRENT_P3 = "current_p3"
ATTR_COMMAND = "command"
ATTR_ARGUMENTS = "arguments"
ATTR_ID = "id"
ATTR_VALUE = "value"

_DEVICE_SCHEMA = vol.Schema({vol.Required(ATTR_DEVICE_ID): cv.string})

_ADD_SCHEMA = _DEVICE_SCHEMA.extend(
    {
        vol.Required(ATTR_NAME): cv.string,
        vol.Required(ATTR_TOKEN): cv.string,
    }
)

_REMOVE_SCHEMA = _DEVICE_SCHEMA.extend({vol.Required(ATTR_TOKEN): cv.string})

_AMPERES = vol.All(vol.Coerce(int), vol.Range(min=0, max=40))

_CIRCUIT_SCHEMA = _DEVICE_SCHEMA.extend(
    {
        vol.Required(ATTR_CURRENT_P1): _AMPERES,
        vol.Optional(ATTR_CURRENT_P2): _AMPERES,
        vol.Optional(ATTR_CURRENT_P3): _AMPERES,
    }
)

# bool before int: True is an int, and the charger wants it as "true".
_ARGUMENT_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_ID): vol.Coerce(int),
        vol.Required(ATTR_VALUE): vol.Any(bool, int, float, str),
    }
)

_COMMAND_SCHEMA = _DEVICE_SCHEMA.extend(
    {
        vol.Required(ATTR_COMMAND): vol.Coerce(int),
        vol.Optional(ATTR_ARGUMENTS, default=list): [_ARGUMENT_SCHEMA],
    }
)


def _coordinator(hass: HomeAssistant, call: ServiceCall) -> EaseeBleCoordinator:
    """The coordinator for the charger a call targets."""
    device_id: str = call.data[ATTR_DEVICE_ID]
    device = dr.async_get(hass).async_get(device_id)
    if device is not None:
        for entry_id in device.config_entries:
            entry = hass.config_entries.async_get_entry(entry_id)
            if entry is not None and entry.domain == DOMAIN:
                if entry.state is not ConfigEntryState.LOADED:
                    raise ServiceValidationError(
                        translation_domain=DOMAIN,
                        translation_key="charger_not_loaded",
                    )
                return entry.runtime_data
    raise ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="not_an_easee_charger",
        translation_placeholders={"device_id": device_id},
    )


async def _list_rfid_keys(call: ServiceCall) -> ServiceResponse:
    """List the keys enrolled on the charger."""
    keys = await _coordinator(call.hass, call).async_list_rfid_keys()
    return {ATTR_KEYS: keys}


async def _add_rfid_key(call: ServiceCall) -> None:
    """Enrol a key on the charger."""
    await _coordinator(call.hass, call).async_add_rfid_key(
        call.data[ATTR_NAME], call.data[ATTR_TOKEN]
    )


async def _remove_rfid_key(call: ServiceCall) -> None:
    """Remove an enrolled key from the charger."""
    await _coordinator(call.hass, call).async_remove_rfid_key(call.data[ATTR_TOKEN])


async def _set_dynamic_circuit_current(call: ServiceCall) -> None:
    """Set the circuit's dynamic limit, phase by phase."""
    await _coordinator(call.hass, call).async_set_dynamic_circuit_current(
        call.data[ATTR_CURRENT_P1],
        call.data.get(ATTR_CURRENT_P2),
        call.data.get(ATTR_CURRENT_P3),
    )


async def _send_command(call: ServiceCall) -> ServiceResponse:
    """Send a raw command and hand back the charger's reply."""
    arguments = [(arg[ATTR_ID], arg[ATTR_VALUE]) for arg in call.data[ATTR_ARGUMENTS]]
    reply = await _coordinator(call.hass, call).async_send_command(
        call.data[ATTR_COMMAND], arguments
    )
    return reply if isinstance(reply, dict) else {}


def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration's actions. Once, not once per charger."""
    hass.services.async_register(
        DOMAIN,
        SERVICE_LIST_RFID_KEYS,
        _list_rfid_keys,
        schema=_DEVICE_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_ADD_RFID_KEY, _add_rfid_key, schema=_ADD_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_REMOVE_RFID_KEY, _remove_rfid_key, schema=_REMOVE_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_DYNAMIC_CIRCUIT_CURRENT,
        _set_dynamic_circuit_current,
        schema=_CIRCUIT_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SEND_COMMAND,
        _send_command,
        schema=_COMMAND_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
