"""
Logging configuration for Harmony Link Bridge.
"""
import logging
import sys

def setup_logging(config):
    """Configure logging based on bridge config."""
    log_config = config.logging_config
    level = getattr(logging, log_config.get("level", "INFO").upper(), logging.INFO)
    
    handlers = []
    
    # Console handler
    if log_config.get("console", True):
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(level)
        console_handler.setFormatter(
            logging.Formatter("[%(asctime)s] %(name)s %(levelname)s: %(message)s")
        )
        handlers.append(console_handler)
    
    # File handler
    log_file = log_config.get("file")
    if log_file:
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setLevel(level)
        file_handler.setFormatter(
            logging.Formatter(
                "%(asctime)s | %(name)-20s | %(levelname)-8s | %(message)s"
            )
        )
        handlers.append(file_handler)
    
    # Configure root logger
    root_logger = logging.getLogger("harmony_bridge")
    root_logger.setLevel(level)
    # Remove existing handlers to avoid duplicates on reload
    root_logger.handlers.clear()
    for handler in handlers:
        root_logger.addHandler(handler)
    
    return root_logger
