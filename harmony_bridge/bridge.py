"""
Bridge Orchestrator - Wires together all bridge components.
"""
import asyncio
import logging

from harmony_bridge.config import BridgeConfig
from harmony_bridge.event_registry import EventHandlerRegistry
from harmony_bridge.hl_client import HarmonyLinkClient
from harmony_bridge.tcp_server import TCPServer
from harmony_bridge.translator import ProtocolTranslator
from harmony_bridge.tts_handler import TTSHandler
from harmony_bridge.stt_handler import STTHandler

logger = logging.getLogger(__name__)


class HarmonyBridge:
    """Main orchestrator for the Harmony Link bridge."""

    def __init__(self, config: BridgeConfig):
        self.config = config

        # Create event registry
        self.registry = EventHandlerRegistry()

        # Create Harmony Link client
        self.hl_client = HarmonyLinkClient(config, event_registry=self.registry)

        # Create TCP server (callback set below after all components are wired)
        self.tcp_server = TCPServer(config, on_message_callback=None)

        # Create translator (wires HL client <-> TCP server)
        self.translator = ProtocolTranslator(
            config, self.hl_client, self.tcp_server, self.registry
        )

        # Create TTS handler (stores voice commands; bridge sends them in order)
        self.tts_handler = TTSHandler(
            config, self.hl_client, self.registry, self.tcp_server
        )

        # Create STT handler
        self.stt_handler = STTHandler(
            config, self.hl_client, self.registry, self.tcp_server
        )

        # Register reconnect callback for RAG re-sync
        self.hl_client.register_reconnect_callback(self._on_reconnect)

        # Wire TCP server callback through the bridge for coordinated delivery
        # This ensures VOICE commands are sent BEFORE text responses
        self.tcp_server._on_message = self._on_message

    async def _on_reconnect(self):
        """Called after successful WebSocket reconnection."""
        logger.info("Bridge reconnected. Restoring RAG state...")

        # Re-enable RAG (forces _rag_synced = False so sync is required)
        self.translator.action_classifier.set_rag_available(True)

        # Re-sync actions to RAG module
        await self.translator.action_classifier.sync_actions_to_rag()

    async def _on_message(self, message: dict):
        """
        Coordinated message callback.
        
        1. Pops any pending VOICE command for this client from TTSHandler
           and sends it first (so RenPy plays audio before receiving text).
        2. Gets the text response from the translator and returns it.
        """
        client_id = message.get("client")

        # Send any pending VOICE command BEFORE the text response
        if client_id is not None:
            voice_cmd = self.tts_handler.pop_voice_command(client_id)
            if voice_cmd:
                await self.tcp_server.send_to_client(client_id, voice_cmd)
                logger.debug("Bridge sent VOICE command before text response")

        # Now get and return the text response
        return await self.translator.handle_renpy_message(message)

    async def start(self):
        """Start all bridge components."""
        logger.info("Starting Harmony Link Bridge...")

        # Start Harmony Link client (connects to HL)
        await self.hl_client.start()

        # Start TCP server (accepts RenPy connections)
        asyncio.create_task(self.tcp_server.start())

        logger.info("Bridge is running. Waiting for RenPy connection...")

    async def stop(self):
        """Stop all bridge components."""
        logger.info("Stopping Harmony Link Bridge...")
        await self.tcp_server.stop()
        await self.hl_client.stop()
