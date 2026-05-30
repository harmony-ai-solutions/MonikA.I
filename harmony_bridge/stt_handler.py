"""
STT Handler - Integrates with Harmony Link's STT module.
Supports two modes:
  - Simple: Record fixed duration, send audio, get transcription
  - VAD: Stream audio to HL, let HL detect speech start/stop, get transcription
"""
import asyncio
import base64
import logging
import os
import threading
import uuid

from harmony_bridge.hl_events import (
    HarmonyLinkEvent,
    EVENT_STATE_NEW,
    EVENT_STATE_SUCCESS,
    EVENT_TYPE_STT_INPUT_AUDIO,
    EVENT_TYPE_STT_OUTPUT_TEXT,
    EVENT_TYPE_STT_START_LISTEN,
    EVENT_TYPE_STT_STOP_LISTEN,
    EVENT_TYPE_STT_FETCH_MICROPHONE,
    EVENT_TYPE_STT_FETCH_MICROPHONE_RESULT,
)

logger = logging.getLogger(__name__)

RESULT_MODE_RETURN = "return"


class STTHandler:
    """Handles microphone recording and STT via Harmony Link."""

    def __init__(self, config, hl_client, event_registry, tcp_server):
        self.config = config
        self.hl_client = hl_client
        self.tcp_server = tcp_server

        self.enabled = config.stt.get("enabled", True)
        self.sample_rate = config.stt.get("sample_rate", 16000)
        self.channels = config.stt.get("channels", 1)
        self.bit_depth = config.stt.get("bit_depth", 16)

        # VAD configuration
        self.vad_enabled = config.stt.get("vad_enabled", False)
        self.vad_auto_detect = config.stt.get("vad_auto_detect", True)

        # Recording state
        self._is_recording = False
        self._recording_buffer = bytearray()
        self._recording_thread = None
        self._audio_interface = None
        self._buffer_lock = threading.Lock()
        self._buffer_condition = threading.Condition(self._buffer_lock)
        self._total_bytes_recorded = 0

        # STT result state
        self._stt_result = None
        self._stt_event = asyncio.Event()

        # VAD state
        self._is_user_speaking = False

        # Register for all STT events from Harmony Link
        if self.enabled:
            event_registry.register(EVENT_TYPE_STT_OUTPUT_TEXT, self._on_stt_output)
            event_registry.register(EVENT_TYPE_STT_FETCH_MICROPHONE, self._on_fetch_microphone)

    @property
    def is_available(self):
        """Check if microphone is available."""
        if not self.enabled:
            return False
        try:
            import pyaudio
            return True
        except ImportError:
            return False

    # === Simple Mode: Fixed-duration recording ===

    async def handle_begin_record(self, client_id) -> str:
        """
        Handle 'begin_record' command from RenPy.

        Returns:
            "yes" if microphone is ready, "no" if STT unavailable
        """
        if not self.is_available:
            logger.warning("STT requested but microphone not available")
            return "no"

        self._stt_result = None
        self._stt_event.clear()
        self._is_user_speaking = False

        if self.vad_enabled:
            return await self._start_vad_recording(client_id)
        else:
            return await self._start_simple_recording(client_id)

    async def _start_simple_recording(self, client_id):
        """Simple mode: record for fixed duration, send all at once."""
        self._start_recording()

        record_timeout = self.config.stt.get("record_timeout", 10)
        await asyncio.sleep(record_timeout)
        self._stop_recording()

        if len(self._recording_buffer) > 0:
            await self._send_audio_direct(client_id)

            try:
                await asyncio.wait_for(self._stt_event.wait(), timeout=30)
            except asyncio.TimeoutError:
                logger.error("Timeout waiting for STT transcription")
                return "no"

        return "yes"

    async def _start_vad_recording(self, client_id):
        """VAD mode: start continuous recording and streaming to HL."""
        listen_event = HarmonyLinkEvent(
            event_id="start_listen",
            event_type=EVENT_TYPE_STT_START_LISTEN,
            status=EVENT_STATE_NEW,
            payload={
                "auto_vad": True,
                "result_mode": RESULT_MODE_RETURN,
                "channels": self.channels,
                "bit_depth": self.bit_depth,
                "sample_rate": self.sample_rate,
            }
        )
        await self.hl_client.send_event(listen_event)

        self._start_recording()

        try:
            await asyncio.wait_for(self._stt_event.wait(), timeout=60)
        except asyncio.TimeoutError:
            logger.error("Timeout waiting for VAD STT transcription")
            await self._send_stop_listen()
            self._stop_recording()
            return "no"

        self._stop_recording()
        await self._send_stop_listen()

        return "yes"

    # === VAD Event Handlers ===

    def _on_fetch_microphone(self, event: HarmonyLinkEvent):
        """Handle STT_FETCH_MICROPHONE from HL."""
        payload = event.payload
        if isinstance(payload, dict):
            start_byte = payload.get("start_byte", 0)
            bytes_count = payload.get("bytes_count", self.sample_rate * self.channels * 2 * 5)
        else:
            return

        event_id = event.event_id
        threading.Thread(
            target=self._process_fetch_request,
            args=(event_id, start_byte, bytes_count),
            daemon=True
        ).start()

    def _process_fetch_request(self, event_id, start_byte, bytes_count):
        """Process a fetch microphone request in a thread."""
        end_byte = start_byte + bytes_count

        # Wait for buffer to fill (using Condition for efficient wakeup)
        with self._buffer_condition:
            while self._is_recording and len(self._recording_buffer) < end_byte:
                self._buffer_condition.wait(timeout=0.5)

        # Slice the requested audio
        with self._buffer_lock:
            actual_start = max(0, start_byte)
            actual_end = min(len(self._recording_buffer), end_byte)
            audio_bytes = bytes(self._recording_buffer[actual_start:actual_end])

        if not audio_bytes:
            logger.warning("No audio data available for fetch request")
            return

        encoded = base64.b64encode(audio_bytes).decode("utf-8")

        result_event = HarmonyLinkEvent(
            event_id=event_id,
            event_type=EVENT_TYPE_STT_FETCH_MICROPHONE_RESULT,
            status=EVENT_STATE_NEW,
            payload={
                "audio_bytes": encoded,
                "channels": self.channels,
                "bit_depth": self.bit_depth,
                "sample_rate": self.sample_rate,
            }
        )

        # Schedule the send in the event loop (thread-safe)
        loop = asyncio.get_event_loop()
        asyncio.run_coroutine_threadsafe(
            self.hl_client.send_event(result_event), loop
        )

        logger.debug("Sent STT_FETCH_MICROPHONE_RESULT: %d bytes from %d",
                     len(audio_bytes), start_byte)

    def _on_stt_output(self, event: HarmonyLinkEvent):
        """Handle STT_OUTPUT_TEXT from Harmony Link."""
        payload = event.payload
        if isinstance(payload, dict):
            text = payload.get("text", payload.get("content", ""))
        elif isinstance(payload, str):
            text = payload
        else:
            text = ""

        logger.info("STT transcription: %s", text)
        self._stt_result = text
        self._stt_event.set()

    # === Audio Recording ===

    def _start_recording(self):
        """Start recording from microphone."""
        try:
            import pyaudio

            self._recording_buffer = bytearray()
            self._total_bytes_recorded = 0
            self._is_recording = True

            self._audio_interface = pyaudio.PyAudio()

            self._recording_thread = threading.Thread(
                target=self._record_loop,
                daemon=True
            )
            self._recording_thread.start()

            logger.info("Microphone recording started")

        except Exception as e:
            logger.error("Failed to start recording: %s", e)
            self._is_recording = False

    def _record_loop(self):
        """Recording loop that runs in a separate thread."""
        import pyaudio

        audio_interface = self._audio_interface
        if audio_interface is None:
            logger.error("Cannot start recording: audio interface not initialized")
            return

        try:
            stream = audio_interface.open(
                format=pyaudio.paInt16,
                channels=self.channels,
                rate=self.sample_rate,
                input=True,
                frames_per_buffer=1024,
            )

            while self._is_recording:
                data = stream.read(1024, exception_on_overflow=False)
                with self._buffer_condition:
                    self._recording_buffer.extend(data)
                    self._total_bytes_recorded += len(data)
                    self._buffer_condition.notify_all()

            stream.stop_stream()
            stream.close()

        except Exception as e:
            logger.error("Recording error: %s", e)

    def _stop_recording(self):
        """Stop recording."""
        self._is_recording = False
        if self._recording_thread:
            self._recording_thread.join(timeout=2)

        if self._audio_interface:
            try:
                self._audio_interface.terminate()
            except Exception:
                pass
            self._audio_interface = None

        logger.info("Recording stopped. Buffer: %d bytes", len(self._recording_buffer))

    # === Direct Audio Send (Simple Mode) ===

    async def _send_audio_direct(self, client_id):
        """Send recorded audio directly for transcription (simple mode)."""
        request_id = str(uuid.uuid4())

        audio_base64 = base64.b64encode(
            bytes(self._recording_buffer)
        ).decode("utf-8")

        stt_event = HarmonyLinkEvent(
            event_id=request_id,
            event_type=EVENT_TYPE_STT_INPUT_AUDIO,
            status=EVENT_STATE_NEW,
            payload={
                "audio": audio_base64,
                "audio_type": "wav",
                "sample_rate": self.sample_rate,
                "channels": self.channels,
                "language": "en",
            }
        )

        await self.hl_client.send_event(stt_event)
        logger.info("Sent STT_INPUT_AUDIO (%d bytes)", len(self._recording_buffer))

    async def _send_stop_listen(self):
        """Send STT_STOP_LISTEN to Harmony Link."""
        stop_event = HarmonyLinkEvent(
            event_id="stop_listen",
            event_type=EVENT_TYPE_STT_STOP_LISTEN,
            status=EVENT_STATE_NEW,
            payload={}
        )
        await self.hl_client.send_event(stop_event)

    # === Public API ===

    def get_transcription(self) -> str:
        """Get the last STT transcription result."""
        return self._stt_result or ""

    def detect_vad_capability(self, entity_capabilities: dict):
        """Auto-detect VAD capability from entity capabilities."""
        if not self.vad_auto_detect:
            return

        stt_caps = entity_capabilities.get("stt", {})
        vad_available = stt_caps.get("vad", False)

        if vad_available and not self.vad_enabled:
            logger.info("VAD capability detected from entity config, enabling VAD mode")
            self.vad_enabled = True
        elif not vad_available and self.vad_enabled:
            logger.info("VAD not available in entity config, disabling VAD mode")
            self.vad_enabled = False
