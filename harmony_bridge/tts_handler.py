"""
TTS Handler - Integrates with Harmony Link's TTS module.
Saves audio files for RenPy playback on the mvoice channel.
Replaces local Coqui/Tortoise TTS and voicing.py.
"""
import asyncio
import base64
import logging
import os
import re
import shutil
import uuid

from harmony_bridge.hl_events import (
    HarmonyLinkEvent,
    EVENT_STATE_NEW,
    EVENT_STATE_SUCCESS,
    EVENT_TYPE_TTS_GENERATE_SPEECH,
    EVENT_TYPE_TTS_PLAYBACK_DONE,
    EVENT_TYPE_AI_SPEECH,
    UTTERANCE_VERBAL,
)

logger = logging.getLogger(__name__)

# Path where RenPy can access TTS audio files
# Relative to the MonikA.I game directory
RENPY_AUDIO_DIR = os.path.join(
    "game", "Submods", "AI_submod", "audio"
)


class TTSHandler:
    """Handles TTS generation requests and delivers audio to RenPy."""

    def __init__(self, config, hl_client, event_registry, tcp_server):
        self.config = config
        self.hl_client = hl_client
        self.tcp_server = tcp_server

        self.enabled = config.tts.get("enabled", True)
        self.output_type = config.tts.get("output_type", "file")

        # Ensure RenPy audio output directory exists
        os.makedirs(RENPY_AUDIO_DIR, exist_ok=True)

        # Track pending TTS requests: request_id -> client_id
        self._pending_tts = {}

        # Pending voice commands for coordinated delivery: client_id -> voice_path
        # Set by _on_ai_speech, consumed by the bridge orchestrator before text response
        self._pending_voice_commands: dict[int, str] = {}

        # Register for AI_SPEECH events (contains TTS audio)
        if self.enabled:
            event_registry.register(EVENT_TYPE_AI_SPEECH, self._on_ai_speech)

    async def request_tts(self, text: str, client_id):
        """
        Request TTS generation from Harmony Link.

        Args:
            text: Text to generate speech for
            client_id: RenPy client to deliver audio to
        """
        if not self.enabled:
            return

        # Strip RenPy markup (matching play_tts.py behavior)
        clean_text = text.replace("\n", " ")
        clean_text = clean_text.replace("{i}", "")
        clean_text = clean_text.replace("{/i}", ".")
        clean_text = clean_text.replace("~", "!")
        clean_text = re.sub(r'\{.*?\}', '', clean_text)
        clean_text = re.sub(r'\\u[0-9a-fA-F]{4}', '', clean_text)

        if not clean_text.strip():
            return

        request_id = str(uuid.uuid4())
        self._pending_tts[request_id] = client_id

        tts_event = HarmonyLinkEvent(
            event_id=request_id,
            event_type=EVENT_TYPE_TTS_GENERATE_SPEECH,
            status=EVENT_STATE_NEW,
            payload={
                "utterance": {
                    "message_id": request_id,
                    "entity_id": "monika",
                    "type": UTTERANCE_VERBAL,
                    "content": clean_text,
                    "audio": "",
                    "audio_file": "",
                    "audio_type": "wav",
                },
                "tts_output_type": self.output_type,
            }
        )

        await self.hl_client.send_event(tts_event)
        logger.info("TTS requested for: %s (id: %s)", clean_text[:50], request_id)

    def _on_ai_speech(self, event: HarmonyLinkEvent):
        """
        Handle AI_SPEECH event with TTS audio.
        Saves audio file and queues VOICE command for coordinated delivery
        by the bridge orchestrator (to avoid race with text response).
        """
        if event.status != EVENT_STATE_SUCCESS:
            return

        payload = event.payload
        if not isinstance(payload, dict):
            return

        # AI_SPEECH payload wraps the utterance: {"utterance": {...}, "tts_output_type": "..."}
        utterance = payload.get("utterance", payload)

        audio_file = utterance.get("audio_file", "")
        audio_data = utterance.get("audio", "")

        if not audio_file and not audio_data:
            return

        request_id = event.event_id
        client_id = self._pending_tts.pop(request_id, None)

        if audio_file:
            self._handle_audio_file(audio_file, client_id)
        elif audio_data:
            self._handle_audio_binary(audio_data, request_id, client_id)

    def _handle_audio_file(self, audio_file: str, client_id):
        """Copy audio to RenPy-accessible directory and queue VOICE command."""
        try:
            filename = os.path.basename(audio_file)
            local_path = os.path.join(RENPY_AUDIO_DIR, filename)

            if os.path.exists(audio_file):
                shutil.copy2(audio_file, local_path)
                logger.info("TTS audio saved for RenPy: %s", local_path)
            else:
                logger.warning("TTS audio file not found: %s", audio_file)
                return

            # Queue VOICE command (bridge will send before text response)
            self._queue_voice_command(filename, client_id)

            # Cleanup: tell Harmony Link to delete the source file
            asyncio.create_task(self._send_playback_done(audio_file))

            # Rotate old audio files
            self.cleanup_old_audio()

        except Exception as e:
            logger.error("Error handling TTS audio file: %s", e)

    def _handle_audio_binary(self, audio_data: str, request_id: str, client_id):
        """Save base64 audio data and queue VOICE command for coordinated delivery."""
        try:
            audio_bytes = base64.b64decode(audio_data)
            filename = f"harmony_tts_{request_id[:8]}.wav"
            local_path = os.path.join(RENPY_AUDIO_DIR, filename)

            with open(local_path, "wb") as f:
                f.write(audio_bytes)

            logger.info("TTS audio saved for RenPy: %s", local_path)

            # Queue VOICE command (bridge will send before text response)
            self._queue_voice_command(filename, client_id)

            asyncio.create_task(self._send_playback_done(local_path))

            # Rotate old audio files
            self.cleanup_old_audio()

        except Exception as e:
            logger.error("Error saving TTS audio: %s", e)

    def _queue_voice_command(self, filename: str, client_id):
        """
        Queue a VOICE command to be sent by the bridge orchestrator
        before the text response, ensuring correct ordering on RenPy's side.
        """
        voice_path = f"Submods/AI_submod/audio/{filename}"
        command = f"VOICE:{voice_path}"

        if client_id:
            self._pending_voice_commands[client_id] = command
            logger.info("Queued VOICE command for client %s: %s", client_id, command)

    def pop_voice_command(self, client_id) -> str | None:
        """
        Pop and return the pending VOICE command for a client.
        Called by the bridge orchestrator before the text response is sent.
        Returns the command string or None if no voice is pending.
        """
        return self._pending_voice_commands.pop(client_id, None)

    async def _send_playback_done(self, audio_file: str):
        """Send TTS_PLAYBACK_DONE to Harmony Link to clean up cached audio."""
        done_event = HarmonyLinkEvent(
            event_id="playback_done",
            event_type=EVENT_TYPE_TTS_PLAYBACK_DONE,
            status=EVENT_STATE_NEW,
            payload=audio_file,
        )
        await self.hl_client.send_event(done_event)
        logger.debug("Sent TTS_PLAYBACK_DONE for: %s", audio_file)

    def cleanup_old_audio(self, max_files=20):
        """Remove old TTS audio files to prevent disk buildup."""
        try:
            files = [
                os.path.join(RENPY_AUDIO_DIR, f)
                for f in os.listdir(RENPY_AUDIO_DIR)
                if f.startswith("harmony_tts_")
            ]
            files.sort(key=os.path.getmtime)
            for old_file in files[:-max_files]:
                os.remove(old_file)
                logger.debug("Cleaned up old TTS audio: %s", old_file)
        except Exception as e:
            logger.error("Error cleaning up TTS audio: %s", e)
