"""Tests for configuration loading."""
import os
import pytest
from harmony_bridge.config import BridgeConfig

def test_default_config():
    """Config loads with sensible defaults."""
    config = BridgeConfig(config_path="/nonexistent")
    assert config.harmony_link.get("ws_endpoint") == "ws://127.0.0.1:28080"
    assert config.tcp_server.get("port") == 12346
    assert config.tcp_server.get("host") == "127.0.0.1"

def test_yaml_config(tmp_path):
    """Config loads from YAML file."""
    config_file = tmp_path / "test_config.yaml"
    config_file.write_text("""
harmony_link:
  ws_endpoint: "ws://localhost:9999"
  entity_id: "test_monika"
tcp_server:
  port: 12345
""")
    config = BridgeConfig(config_path=str(config_file))
    assert config.harmony_link.get("ws_endpoint") == "ws://localhost:9999"
    assert config.harmony_link.get("entity_id") == "test_monika"
    assert config.tcp_server.get("port") == 12345

def test_config_properties():
    """All config properties return dicts."""
    config = BridgeConfig(config_path="/nonexistent")
    assert isinstance(config.harmony_link, dict)
    assert isinstance(config.tcp_server, dict)
    assert isinstance(config.tts, dict)
    assert isinstance(config.stt, dict)
    assert isinstance(config.emotion, dict)
    assert isinstance(config.action, dict)
    assert isinstance(config.logging_config, dict)
    assert isinstance(config.startup, dict)
