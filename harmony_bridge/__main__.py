"""
Harmony Link Bridge - Main Entry Point
Run with: python -m harmony_bridge
"""
import asyncio
import logging
import signal
import sys

from harmony_bridge.config import BridgeConfig
from harmony_bridge.logging import setup_logging

logger = logging.getLogger(__name__)


async def main():
    """Main entry point for the Harmony Link bridge."""
    # Load configuration
    config = BridgeConfig()
    
    # Setup logging
    setup_logging(config)
    logger.info("=" * 60)
    logger.info("MonikA.I Harmony Link Bridge v0.1.0")
    logger.info("=" * 60)
    
    # Import and create bridge (deferred import to allow logging setup first)
    from harmony_bridge.bridge import HarmonyBridge
    
    bridge = HarmonyBridge(config)
    
    try:
        await bridge.start()
        # Keep running until interrupted
        await asyncio.Event().wait()
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    except asyncio.CancelledError:
        logger.info("Bridge shutting down...")
    except Exception as e:
        logger.error("Bridge failed: %s", e)
        import traceback
        traceback.print_exc()
    finally:
        await bridge.stop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nBridge stopped by user.")
        sys.exit(0)
