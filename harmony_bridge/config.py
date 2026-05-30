"""
Harmony Link Bridge Configuration Loader
Loads and validates configuration from YAML file.
"""
import os
import yaml
import logging

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "config",
    "harmony_bridge.yaml"
)

class BridgeConfig:
    """Configuration container for the Harmony Link bridge."""
    
    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._raw = {}
        self.load()
    
    def load(self):
        """Load configuration from YAML file."""
        if not os.path.exists(self.config_path):
            logger.warning(
                "Config file not found at %s. Using defaults.",
                self.config_path
            )
            self._set_defaults()
            return
        
        with open(self.config_path, "r") as f:
            self._raw = yaml.safe_load(f) or {}
        
        logger.info("Loaded configuration from %s", self.config_path)
    
    def _set_defaults(self):
        """Set default configuration values."""
        self._raw = {
            "harmony_link": {
                "ws_endpoint": "ws://127.0.0.1:28080",
                "http_endpoint": "http://127.0.0.1:28080",
                "connection_mode": "websocket",
                "entity_id": "monika",
                "user_entity_id": "user",
                "ws_buffer_size": 8192000,
                "reconnect_attempts": 5,
                "reconnect_delay_seconds": 2,
            },
            "tcp_server": {
                "host": "127.0.0.1",
                "port": 12346,
                "buffer_size": 8096,
                "max_clients": 1,
            },
            "tts": {"enabled": True, "audio_output_dir": "harmony_tts_cache", "output_type": "file"},
            "stt": {"enabled": True, "sample_rate": 16000, "channels": 1, "bit_depth": 16, "record_timeout": 10, "vad_enabled": False, "vad_auto_detect": True},
            "emotion": {"enabled": True},
            "action": {
                "enabled": True,
                "mode": "auto",
                "actions_file": "actions.yml",
                "rag": {
                    "timeout": 5.0,
                    "confidence_threshold": 0.5,
                    "resync_on_reconnect": True,
                },
            },
            "logging": {"level": "INFO", "console": True},
            "startup": {"launch_game": True, "show_config_gui": False},
        }
    
    @property
    def harmony_link(self):
        return self._raw.get("harmony_link", {})
    
    @property
    def tcp_server(self):
        return self._raw.get("tcp_server", {})
    
    @property
    def tts(self):
        return self._raw.get("tts", {})
    
    @property
    def stt(self):
        return self._raw.get("stt", {})
    
    @property
    def emotion(self):
        return self._raw.get("emotion", {})
    
    @property
    def action(self):
        return self._raw.get("action", {})
    
    @property
    def logging_config(self):
        return self._raw.get("logging", {})
    
    @property
    def startup(self):
        return self._raw.get("startup", {})
