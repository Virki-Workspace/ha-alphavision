#
# Copyright 2024 unii-security (Original)
# Copyright 2026 andy911850 (Modifications)
# Copyright 2026 Virki (Modifications: masked secrets, code and bypass options)
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
"""Config and options flow."""
from __future__ import annotations

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .client import AlphaVisionClient
from .discovery import async_discover
from .const import (
    CONF_ENABLE_BYPASS,
    CONF_FIRE_ZONE_TYPES,
    DEFAULT_FIRE_ZONE_TYPES,
    CONF_HOME_SECTIONS,
    CONF_OUTPUTS,
    CONF_REQUIRE_CODE_ARM,
    CONF_REQUIRE_CODE_DISARM,
    CONF_SECTION_NAMES,
    CONF_SHARED_KEY,
    CONF_USER_CODE,
    DEFAULT_HOME_SECTIONS,
    DEFAULT_NAME,
    DEFAULT_NAMES,
    DEFAULT_PORT,
    DOMAIN,
)

SECRET = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))

MANUAL = "manual"


def _user_schema(name: str, host: str | None = None, port: int = DEFAULT_PORT) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_NAME, default=name): str,
            vol.Required(CONF_HOST, **({"default": host} if host else {})): str,
            vol.Required(CONF_PORT, default=port): int,
            vol.Optional(CONF_SHARED_KEY): SECRET,
            vol.Optional(CONF_USER_CODE): SECRET,
        }
    )




class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._found: dict[str, dict] = {}
        self._chosen: dict | None = None

    def _configured(self, panel: dict) -> bool:
        """Whether a found panel is already set up (by MAC address or address)."""
        for entry in self._async_current_entries(include_ignore=False):
            if entry.unique_id in (panel["mac"], f"{panel['host']}:{panel['port']}"):
                return True
            if entry.data.get(CONF_HOST) == panel["host"]:
                return True
        return False

    async def async_step_user(self, user_input=None):
        """Look for panels on the network first; the address can always be typed."""
        found = [p for p in await async_discover() if p["port"] and not self._configured(p)]
        if not found:
            return await self.async_step_manual()
        self._found = {p["mac"]: p for p in found}
        return await self.async_step_pick()

    async def async_step_pick(self, user_input=None):
        if user_input is not None:
            self._chosen = self._found.get(user_input["panel"])
            return await self.async_step_manual()
        options = [
            SelectOptionDict(value=mac, label=f"{p['model']} {p.get('version') or ''} ({p['host']})".replace("  ", " "))
            for mac, p in self._found.items()
        ]
        options.append(SelectOptionDict(value=MANUAL, label=MANUAL))
        schema = vol.Schema(
            {
                vol.Required("panel", default=options[0]["value"]): SelectSelector(
                    SelectSelectorConfig(options=options, translation_key="panel")
                )
            }
        )
        return self.async_show_form(step_id="pick", data_schema=schema)

    async def async_step_manual(self, user_input=None):
        errors = {}
        chosen = self._chosen
        if user_input is not None:
            if chosen and chosen["host"] == user_input[CONF_HOST]:
                await self.async_set_unique_id(chosen["mac"])
                self._abort_if_unique_id_configured(
                    updates={CONF_HOST: user_input[CONF_HOST], CONF_PORT: user_input[CONF_PORT]}
                )
            else:
                await self.async_set_unique_id(f"{user_input[CONF_HOST]}:{user_input[CONF_PORT]}")
                self._abort_if_unique_id_configured()
            client = AlphaVisionClient(user_input[CONF_HOST], user_input[CONF_PORT], user_input.get(CONF_SHARED_KEY))
            try:
                if await client.connect():
                    await client.disconnect()
                    title = user_input.pop(CONF_NAME, "").strip() or self._default_name()
                    return self.async_create_entry(title=title, data=user_input)
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                errors["base"] = "cannot_connect"
        schema = (
            _user_schema(self._default_name(), chosen["host"], chosen["port"])
            if chosen
            else _user_schema(self._default_name())
        )
        return self.async_show_form(step_id="manual", data_schema=schema, errors=errors)

    def _default_name(self) -> str:
        """Name of the panel device, in the language of Home Assistant."""
        return DEFAULT_NAMES.get((self.hass.config.language or "").split("-")[0], DEFAULT_NAME)

    async def async_step_reauth(self, entry_data):
        """The panel no longer accepts the key: ask for it again."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        entry = self._get_reauth_entry()
        errors = {}
        if user_input is not None:
            client = AlphaVisionClient(entry.data[CONF_HOST], entry.data[CONF_PORT], user_input.get(CONF_SHARED_KEY))
            try:
                if await client.connect():
                    await client.disconnect()
                    options = {**entry.options, CONF_SHARED_KEY: user_input.get(CONF_SHARED_KEY)}
                    self.hass.config_entries.async_update_entry(entry, options=options)
                    return self.async_update_reload_and_abort(
                        entry, data_updates={CONF_SHARED_KEY: user_input.get(CONF_SHARED_KEY)}
                    )
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                errors["base"] = "cannot_connect"
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Optional(CONF_SHARED_KEY): SECRET}),
            errors=errors,
        )

    async def async_step_reconfigure(self, user_input=None):
        """Change address or port, for example after a new IP address."""
        entry = self._get_reconfigure_entry()
        errors = {}
        if user_input is not None:
            key = entry.options.get(CONF_SHARED_KEY, entry.data.get(CONF_SHARED_KEY))
            client = AlphaVisionClient(user_input[CONF_HOST], user_input[CONF_PORT], key)
            try:
                if await client.connect():
                    await client.disconnect()
                    return self.async_update_reload_and_abort(entry, data_updates=user_input)
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                errors["base"] = "cannot_connect"
        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=entry.data[CONF_HOST]): str,
                vol.Required(CONF_PORT, default=entry.data[CONF_PORT]): int,
            }
        )
        return self.async_show_form(step_id="reconfigure", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return OptionsFlowHandler()


class OptionsFlowHandler(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        entry = self.config_entry
        if user_input is not None:
            # Empty secret fields keep the stored value.
            for key in (CONF_USER_CODE, CONF_SHARED_KEY):
                if not user_input.get(key):
                    stored = entry.options.get(key, entry.data.get(key))
                    if stored:
                        user_input[key] = stored
                    else:
                        user_input.pop(key, None)
            return self.async_create_entry(title="", data=user_input)

        def opt(key, default):
            return entry.options.get(key, entry.data.get(key, default))

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_USER_CODE): SECRET,
                    vol.Optional(CONF_SHARED_KEY): SECRET,
                    vol.Required(CONF_REQUIRE_CODE_ARM, default=opt(CONF_REQUIRE_CODE_ARM, False)): bool,
                    vol.Required(CONF_REQUIRE_CODE_DISARM, default=opt(CONF_REQUIRE_CODE_DISARM, False)): bool,
                    vol.Required(CONF_HOME_SECTIONS, default=opt(CONF_HOME_SECTIONS, DEFAULT_HOME_SECTIONS)): str,
                    vol.Optional(CONF_SECTION_NAMES, default=opt(CONF_SECTION_NAMES, "")): str,
                    vol.Optional(
                        CONF_FIRE_ZONE_TYPES, default=opt(CONF_FIRE_ZONE_TYPES, DEFAULT_FIRE_ZONE_TYPES)
                    ): str,
                    vol.Required(CONF_ENABLE_BYPASS, default=opt(CONF_ENABLE_BYPASS, False)): bool,
                    vol.Optional(CONF_OUTPUTS, default=opt(CONF_OUTPUTS, "")): str,
                }
            ),
        )
