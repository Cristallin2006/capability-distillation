"""Adapter registry."""

from .base import AdapterConfig, ConfigError, load_config
from .ctf_exp import CtfExpAdapter
from .plain_skill import PlainSkillAdapter


def load_adapter(config: AdapterConfig):
    if config.profile == "plain-skill":
        return PlainSkillAdapter(config)
    if config.profile == "ctf-exp":
        return CtfExpAdapter(config)
    raise ConfigError(f"unsupported adapter profile: {config.profile}")


__all__ = ["AdapterConfig", "ConfigError", "CtfExpAdapter", "PlainSkillAdapter", "load_adapter", "load_config"]
