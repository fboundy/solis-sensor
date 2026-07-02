import asyncio
import logging
from datetime import datetime

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN, LAST_UPDATED
from .control_const import (
    ALL_CONTROLS,
    RETRIES,
    RETRY_WAIT,
    SolisBaseControlEntity,
    SolisSwitchEntityDescription,
)
from .service import InverterService, ServiceSubscriber

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, config_entry: ConfigEntry, async_add_entities):
    """Setup sensors from a config entry created in the integrations UI."""
    # Prepare the sensor entities.
    plant_id = config_entry.data["portal_plant_id"]
    service = hass.data[DOMAIN][config_entry.entry_id]

    _LOGGER.info(f"Waiting for discovery of controls for plant {plant_id}")
    await asyncio.sleep(RETRY_WAIT)
    attempts = 0
    while (attempts < RETRIES) and (not service.has_controls):
        _LOGGER.debug(f"    Attempt {attempts} failed")
        await asyncio.sleep(RETRY_WAIT)
        attempts += 1

    _LOGGER.debug(f"    Attempt {attempts} succeeded")

    if service.has_controls:
        entities = []
        _LOGGER.debug(f"Plant ID {plant_id} has controls:")
        for inverter_sn in service.controls:
            for cid, index, entity, button, initial_value in service.controls[inverter_sn]["switch"]:
                entities.append(
                    SolisSwitchEntity(
                        service,
                        config_entry.data["name"],
                        inverter_sn,
                        cid,
                        entity,
                        index,
                        initial_value,
                    )
                )

        if len(entities) > 0:
            _LOGGER.debug(f"Creating {len(entities)} switch entities")
            async_add_entities(entities)
        else:
            _LOGGER.debug(f"No switch controls found for Plant ID {plant_id}")

    else:
        _LOGGER.debug(f"No controls found for Plant ID {plant_id}")

    return True


class SolisSwitchEntity(SolisBaseControlEntity, ServiceSubscriber, SwitchEntity):
    def __init__(
        self,
        service: InverterService,
        config_name,
        inverter_sn,
        cid,
        switch_info,
        index,
        initial_value,
    ):
        super().__init__(service, config_name, inverter_sn, cid, switch_info)
        self._on_value = switch_info.on_value
        self._off_value = switch_info.off_value
        self._icon = switch_info.icon
        self._attr_is_on = None
        self._index = index
        if initial_value is not None:
            self.do_update(initial_value, datetime.now())
        # Subscribe to the service with the cid as the index
        service.subscribe(self, inverter_sn, cid)

    def do_update(self, value, last_updated):
        # When the data from the API changes this method will be called with value as the new value
        is_on = str(value) == self._on_value

        if self.hass and self._attr_is_on != is_on:
            self._attr_is_on = is_on
            self._attributes[LAST_UPDATED] = last_updated
            self.async_write_ha_state()
            return True
        return False

    async def async_turn_on(self, **kwargs) -> None:
        _LOGGER.debug(f"async_turn_on for {self._name}")
        self._attr_is_on = True
        self._attributes[LAST_UPDATED] = datetime.now()
        self.async_write_ha_state()
        await self.write_control_data(str(self._on_value))

    async def async_turn_off(self, **kwargs) -> None:
        _LOGGER.debug(f"async_turn_off for {self._name}")
        self._attr_is_on = False
        self._attributes[LAST_UPDATED] = datetime.now()
        self.async_write_ha_state()
        await self.write_control_data(str(self._off_value))
