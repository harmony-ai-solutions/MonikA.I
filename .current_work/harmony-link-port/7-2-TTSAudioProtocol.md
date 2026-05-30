# Phase 7.2: Voice Server Replacement Protocol (Optional Enhancement)

## Objective

Replace the standalone [`voicing.py`](../../voicing.py) voice server entirely by having the bridge listen on port 12344 and provide always-on TTS for all dialogue lines through RenPy's `mvoice` channel. This is an **optional enhancement** that builds on the TTS integration from [Phase 7.1](7-1-TTSIntegration.md).

## Background

### Current voicing.py Flow

```mermaid
sequenceDiagram
    participant R as RenPy
    participant V as voicing.py
    participant TTS as Coqui YourTTS

    Note over R: renpy.say called
    R->>V: TCP text to :12344
    V->>V: Strip RenPy markup
    V->>TTS: Generate speech
    TTS->>V: Audio data
    V->>V: Play via simpleaudio
    Note over R: Text displayed simultaneously
```

### Proposed Bridge Replacement Flow

```mermaid
sequenceDiagram
    participant R as RenPy
    participant B as Bridge
    participant HL as Harmony Link
    participant TTS as HL TTS Provider

    Note over R: renpy.say called
    R->>B: TCP text to :12344
    B->>HL: TTS_GENERATE_SPEECH
    HL->>TTS: Generate speech
    TTS->>HL: Audio file
    HL->>B: AI_SPEECH with audio_file
    B->>B: Save audio to RenPy dir
    B->>R: TCP filename.ogg
    R->>R: renpy.music.play on mvoice
    Note over R: Text displayed simultaneously
```

## Why This Is Optional

- Phase 7.1 already provides TTS for AI responses (the primary use case)
- Always-on voicing for ALL dialogue requires the bridge to listen on an additional port
- The original `voicing.py` can coexist with the bridge if this enhancement is not implemented
- This adds complexity: async TTS generation while RenPy's `renpy.say` is synchronous

## Design

### Bridge: Voice Server TCP Handler

Add a secondary TCP server in the bridge listening on port 12344:

```python
# In harmony_bridge/voice_server.py

class VoiceServer:
    """
    TCP server on port 12344 that replaces voicing.py.
    Receives dialogue text from RenPy's wrapped renpy.say,
    requests TTS from Harmony Link, and returns audio filename.
    """

    def __init__(self, config, tts_handler):
        self.host = '127.0.0.1'
        self.port = 12344
        self.tts_handler = tts_handler
        self._server_socket = None
        self._running = False

    async def start(self):
        """Start the voice server."""
        # ... TCP server setup on port 12344 ...

    async def _handle_client(self, client_socket):
        """Handle incoming text from RenPy, generate TTS, return filename."""
        while self._running:
            text = client_socket.recv(1024).decode("utf-8")
            if not text:
                break

            # Request TTS from Harmony Link
            # This is async - we need to wait for the AI_SPEECH response
            audio_filename = await self.tts_handler.request_tts_and_wait(text)

            if audio_filename:
                # Send filename back to RenPy
                client_socket.send(audio_filename.encode("utf-8"))
```

### RenPy Submod Change: Modified get_wrapped_say

Update [`monikai_voicing.rpy`](../../game/Submods/AI_submod/monikai_voicing.rpy) to receive and play audio:

```renpy
# Modified get_wrapped_say to play audio on mvoice channel
init 5 python in mas_voice:
    import os
    import socket
    from socket import AF_INET, SOCK_STREAM

    renpy.music.register_channel("mvoice", mixer="sfx", loop=False)

    def receiveMessage():
        msg = client_socket.recv(BUFSIZ).decode("utf8")
        return msg

    def send_simple(prefix):
        client_socket.send(bytes(prefix).encode("utf8"))

    def audio_file_exists(filename):
        return os.path.isfile(filename)

    HOST = '127.0.0.1'
    PORT = 12344
    BUFSIZ = 1024
    ADDR = (HOST, PORT)
    client_socket = socket.socket(AF_INET, SOCK_STREAM)

    try:
        client_socket.connect(ADDR)
        connected = True
    except:
        connected = False

    def get_wrapped_say(func):
        def new_say(who, what, interact=True, *args, **kwargs):
            speaktext = renpy.substitute(what)
            send_simple(speaktext)
            # NEW: Receive audio filename and play on mvoice channel
            try:
                audio_filename = receiveMessage()
                if audio_filename and audio_file_exists(audio_filename):
                    renpy.music.play(audio_filename, channel="mvoice", loop=False)
            except:
                pass  # Gracefully skip if audio not available
            func(who, what, interact=interact, *args, **kwargs)
        return new_say

    if connected:
        renpy.say = get_wrapped_say(renpy.say)
```

### Key Challenge: Async TTS in Synchronous Flow

The main challenge is that `renpy.say` is synchronous, but TTS generation via Harmony Link is asynchronous. Options:

1. **Block until audio ready**: `get_wrapped_say` waits for the audio filename response. This adds latency to every dialogue line but ensures sync.

2. **Fire-and-forget**: Send text, don't wait for audio. Play audio when it arrives on a separate listener thread. This is faster but audio may arrive after the text is displayed.

3. **Pre-generate**: Cache common phrases. Not practical for dynamic dialogue.

**Recommendation**: Option 1 (block until ready) for simplicity. The latency should be acceptable since TTS providers typically generate audio in 1-3 seconds.

## Configuration

```yaml
# config.yaml
tts:
  enabled: true
  voice_server:
    enabled: false  # Enable voice server replacement (port 12344)
    port: 12344
    host: "127.0.0.1"
```

## Files to Create/Modify

| File | Action | Purpose |
|------|--------|---------|
| `harmony_bridge/voice_server.py` | Create | TCP server on port 12344 replacing voicing.py |
| `harmony_bridge/tts_handler.py` | Modify | Add `request_tts_and_wait()` method |
| `game/Submods/AI_submod/monikai_voicing.rpy` | Modify | Receive audio filename and play on mvoice |

## Codebase Mapping Documents Consulted

- [`voicing.py`](../../voicing.py) — Original voice server on port 12344
- [`monikai_voicing.rpy`](../../game/Submods/AI_submod/monikai_voicing.rpy) — RenPy voice wrapper with mvoice channel
- VNGE [`text_to_speech.py`](vnge-harmony-link-plugin/src/harmony_modules/text_to_speech.py) — TTS event handling pattern

## Progress Checklist

- [ ] Implement `VoiceServer` class with TCP listener on port 12344
- [ ] Add `request_tts_and_wait()` to TTSHandler
- [ ] Update `monikai_voicing.rpy` to receive and play audio on mvoice
- [ ] Test: Dialogue lines trigger TTS generation
- [ ] Test: Audio plays on mvoice channel for each line
- [ ] Test: Graceful fallback when TTS fails
- [ ] Test: Original voicing.py can still run if bridge voice server is disabled
