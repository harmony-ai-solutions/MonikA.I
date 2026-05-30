# Phase 9: RenPy Submod Updates

## Objective

Make minimal additive changes to the RenPy MAS submod to support Harmony Link bridge features. The primary goal is **zero breaking changes** — the existing submod should work with the bridge without modifications for basic text chat. The changes documented here enable:
1. TTS audio playback through RenPy's `mvoice` channel
2. A visual connection status indicator in the overlay
3. Graceful reconnection when the bridge connection drops

## Investigation Findings

### 9.0.1 Existing Connection State Management

The submod handles connection state via a single boolean set at init time:

**In [`monikai_chat.rpy:391-396`](../../game/Submods/AI_submod/monikai_chat.rpy:391):**
```renpy
try:
    clientSocket = socket(AF_INET, SOCK_STREAM)
    clientSocket.connect(ADDR)
    monikai_no_server = False
except:
    monikai_no_server = True
```

- Connection is attempted **once** at `init 5 python` time (during game startup)
- If the bridge is not running when DDLC starts, `monikai_no_server = True` permanently
- **No reconnection logic exists** — the variable is never updated after init

### 9.0.2 Existing Crash/Error Flow

Every chat entry point checks `monikai_no_server` and jumps to `monika_server_crashed`:

| Location | Trigger |
|----------|---------|
| [`monikai_chat.rpy:418`](../../game/Submods/AI_submod/monikai_chat.rpy:418) | Voice chat entry — server not running at start |
| [`monikai_chat.rpy:463`](../../game/Submods/AI_submod/monikai_chat.rpy:463) | Text chat entry — server not running at start |
| [`monikai_chat.rpy:498`](../../game/Submods/AI_submod/monikai_chat.rpy:498) | Event chat entry — server not running at start |
| [`monikai_chat.rpy:566`](../../game/Submods/AI_submod/monikai_chat.rpy:566) | During chat — received `"server_error"` from server |

**The `monika_server_crashed` label** in [`monikai_topics.rpy:18-23`](../../game/Submods/AI_submod/monikai_topics.rpy:18):
```renpy
label monika_server_crashed:
    m 2dkp "Oh sorry [player], it seems that there is a bug somewhere."
    m 4eka "I will try to fix it as soon as possible."
    m 1ekb "Let's talk again later, I'm sorry sweetheart."
    jump close_AI
    return
```

This label shows an apology and immediately closes the chat via [`close_AI`](../../game/Submods/AI_submod/monikai_buttons.rpy:71). **No recovery is possible** — the user must restart the bridge and re-enter the chat.

### 9.0.3 Existing Overlay Screens

The submod uses `config.overlay_screens` for persistent UI elements:

| Screen | File | Position | Purpose |
|--------|------|----------|---------|
| `monika_chatbot_button` | [`monikai_buttons.rpy:37`](../../game/Submods/AI_submod/monikai_buttons.rpy:37) | `xpos 0.05, ypos 230` | Text chat button |
| `monika_voicechat_button` | [`monikai_buttons.rpy:54`](../../game/Submods/AI_submod/monikai_buttons.rpy:54) | `xpos 0.05, ypos 280` | Voice chat button |

Both use `zorder 15`, `style_prefix "hkb"`, and are conditionally visible when `hkb_overlay` screen is active. They are registered via `AIButton()` / `AIVoiceButton()` which call `config.overlay_screens.append(...)`.

**No existing connection status indicator exists.**

### 9.0.4 Existing TCP Protocol

The submod communicates with the server using raw TCP on port 12346:

- **Send pattern**: `clientSocket.send(bytes(payload).encode("utf8"))`
- **Receive pattern**: `clientSocket.recv(BUFSIZ).decode("utf8")`
- **Protocol format**: `message|||emotion/gaction` (with `&&&` chunk separator)
- **Special messages**: `"server_error"` triggers crash label
- **Prefix**: `"chatbot/m"` sent before each user message

---

## Changes Required

### 9.1 No Changes Required for Basic Operation

The bridge is designed as a **drop-in TCP replacement**. The RenPy submod's TCP client code in [`monikai_chat.rpy:386-396`](../../game/Submods/AI_submod/monikai_chat.rpy:386) connects to port 12346 and speaks the same protocol. **No changes needed** for:

- Text chat flow
- Emotion display (24-emotion system + sprite codes)
- Action handling (9 action categories)
- Basic conversation loop
- Voice chat (STT) flow — `begin_record`/`yes`/`no` protocol unchanged

### 9.2 Required Change: Handle VOICE Command for TTS Audio Playback

The bridge sends TTS audio to RenPy via a new `VOICE:` TCP command. The submod needs to handle this command by playing the audio file on the `mvoice` channel.

**Why this change is needed:**
- The `mvoice` channel is already registered in [`monikai_voicing.rpy:6`](../../game/Submods/AI_submod/monikai_voicing.rpy:6) but never used — this fixes that dead code
- Playing through RenPy's audio system gives proper volume control via the SFX mixer
- No external `simpleaudio` dependency needed in the bridge

**Change in [`monikai_chat.rpy`](../../game/Submods/AI_submod/monikai_chat.rpy) — `monikai_get_actions` label:**

The existing code at line 563:
```renpy
    # 1. Receive the message from the server.
    $ message_received = receiveMessage()
```

Needs to become:
```renpy
    # 1. Receive the message from the server.
    $ message_received = receiveMessage()

    # 1a. Handle VOICE command (TTS audio playback on mvoice channel)
    if message_received.startswith("VOICE:"):
        $ voice_path = message_received[6:]
        $ renpy.music.play(voice_path, channel="mvoice", loop=False)
        # Receive the actual text response
        $ message_received = receiveMessage()
```

This is **additive** — it adds a new check before the existing message processing. If no `VOICE:` prefix is present, the existing code runs unchanged.

**Audio file location:** The bridge saves TTS audio files to `game/Submods/AI_submod/audio/`. The path sent in the VOICE command is relative to the game directory: `Submods/AI_submod/audio/harmony_tts_abc123.wav`.

### 9.3 Enhancement: Connection Status Indicator

Add a visual indicator in the RenPy overlay showing Harmony Link connection status.

#### Design: New Additive Screen

Create a **new file** `game/Submods/AI_submod/monikai_harmony_status.rpy` containing a new overlay screen. This file is purely additive — no existing files are modified.

**Architecture:**

```mermaid
flowchart LR
    subgraph RenPy
        HSI[harmony_link_status screen]
        OVR[config.overlay_screens]
        MNS[monikai_no_server variable]
    end
    subgraph Bridge
        TCP[TCP Server :12346]
    end

    TCP -- STATUS:connected via TCP --> HSI
    TCP -- STATUS:disconnected via TCP --> HSI
    MNS -- initial state --> HSI
    HSI -- registered in --> OVR
```

**Screen definition:**

```renpy
# game/Submods/AI_submod/monikai_harmony_status.rpy
# Harmony Link Connection Status Indicator
# This file is additive — it does not modify any existing submod code.

init python:
    # Harmony Link connection state (updated by bridge STATUS commands)
    harmony_link_connected = not monikai_no_server

    def harmony_status_button():
        if "harmony_link_status" not in config.overlay_screens:
            config.overlay_screens.append("harmony_link_status")

screen harmony_link_status():
    zorder 15
    style_prefix "hkb"

    vbox:
        xpos 0.05
        yanchor 1.0
        ypos 200

        if renpy.get_screen("hkb_overlay"):
            if harmony_link_connected:
                textbutton "● Connected" text_size 14 text_color "#88ff88"
            else:
                textbutton "○ Disconnected" text_size 14 text_color "#ff8888"
```

**How the bridge communicates connection state:**

The bridge sends `STATUS:connected` or `STATUS:disconnected` as TCP messages. These are intercepted in the modified `monikai_get_actions` label (see the VOICE command handler pattern above). The status check is added alongside the VOICE check:

```renpy
    # 1. Receive the message from the server.
    $ message_received = receiveMessage()

    # 1a. Handle VOICE command (TTS audio playback on mvoice channel)
    if message_received.startswith("VOICE:"):
        $ voice_path = message_received[6:]
        $ renpy.music.play(voice_path, channel="mvoice", loop=False)
        $ message_received = receiveMessage()

    # 1b. Handle STATUS command (connection state updates)
    if message_received.startswith("STATUS:"):
        $ harmony_link_connected = (message_received == "STATUS:connected")
        $ message_received = receiveMessage()
```

**Why TCP commands instead of file polling:**
- Consistent with existing protocol — the submod already receives TCP messages
- No filesystem overhead or polling interval needed
- Bridge has full control over when to send status updates
- The status can be sent as a prefix before the actual response

**Registration:** Add to the existing init block in [`monikai_chat.rpy:405-407`](../../game/Submods/AI_submod/monikai_chat.rpy:405):
```renpy
    if persistent._show_monikai_buttons:
        AIButton()
        AIVoiceButton()
        harmony_status_button()  # Add this line
```

This is a **one-line addition** to an existing block — no structural changes.

### 9.4 Enhancement: Graceful Reconnection

**This enhancement is particularly important** — the user confirmed it improves stability and modifying the submod is explicitly allowed for this.

#### Current Problem

When the TCP connection drops (bridge restart, network hiccup, etc.):
1. `receiveMessage()` throws an exception or returns `"server_error"`
2. The submod jumps to `monika_server_crashed` in [`monikai_topics.rpy:18`](../../game/Submods/AI_submod/monikai_topics.rpy:18)
3. Monika apologizes and the chat closes via `close_AI`
4. **No recovery is possible** — the user must restart the conversation

#### Design: Replace `monika_server_crashed` with Reconnection Logic

**Modify [`monikai_topics.rpy:18-23`](../../game/Submods/AI_submod/monikai_topics.rpy:18)** — replace the existing `monika_server_crashed` label:

```renpy
# If there is a bug in the submod / connection lost
label monika_server_crashed:
    # Graceful reconnection: attempt 3 reconnects with 2-second delays
    m 2rkc "Oh no, it seems I lost my connection..."
    m 4eka "Don't worry [player], let me try to reconnect."

    $ harmony_reconnect_attempts = 3
    $ harmony_reconnected = False

    while harmony_reconnect_attempts > 0 and not harmony_reconnected:
        $ harmony_reconnect_attempts -= 1

        m 1rsc "Attempting to reconnect... [harmony_reconnect_attempts+1] tries remaining.{nw}"

        # Non-blocking pause — allows screen to update
        $ renpy.pause(2.0, hard=True)

        # Attempt reconnection
        python:
            try:
                clientSocket.close()
            except:
                pass
            try:
                clientSocket = socket(AF_INET, SOCK_STREAM)
                clientSocket.connect(ADDR)
                monikai_no_server = False
                harmony_link_connected = True
                harmony_reconnected = True
            except:
                pass

    if harmony_reconnected:
        # Success — send a welcome-back ping to the bridge
        m 1hub "I'm back! The connection is restored, [player]!"
        $ send_simple("chatbot/m")
        jump monika_chatting_text
    else:
        # All attempts failed — fall back to the original behavior
        m 2dkp "I'm sorry [player], I couldn't reconnect."
        m 4eka "Please check if the Harmony Link bridge is running."
        m 1ekb "Let's try again later, okay?"
        $ harmony_link_connected = False
        jump close_AI
```

**Key design decisions:**

1. **`renpy.pause(2.0, hard=True)`** instead of `time.sleep(2)` — this is a RenPy-native pause that allows the screen to render and update, giving visual feedback during the wait. `time.sleep()` would freeze the entire game.

2. **`clientSocket.close()` before reconnect** — the old socket must be closed before creating a new one, otherwise the OS may refuse to bind.

3. **`socket(AF_INET, SOCK_STREAM)` in python block** — the `socket` and `AF_INET`, `SOCK_STREAM` names are already imported at init time in [`monikai_chat.rpy:71-72`](../../game/Submods/AI_submod/monikai_chat.rpy:71).

4. **Jump to `monika_chatting_text`** on success — this restarts the text chat flow. The user can continue chatting immediately.

5. **Fallback to original behavior** — if all reconnection attempts fail, the original apology + close_AI flow is preserved.

6. **Updates `harmony_link_connected`** — keeps the status indicator (Section 9.3) in sync.

#### Bridge-Side Handling

The bridge's TCP server (Phase 3) should handle reconnections gracefully:

- **Accept new connections at any time** — the `SERVER.accept()` loop already does this
- **No special "welcome back" protocol needed** — the bridge treats a reconnected client the same as a new client
- **The submod sends `"chatbot/m"` after reconnecting** — this is the standard prefix, so the bridge's existing message handler will process it normally
- **Optional enhancement**: The bridge could detect a reconnection (same IP, rapid reconnect) and send a `"Welcome back!"` message as the first response

#### Reconnection Flow Diagram

```mermaid
flowchart TD
    A[Connection Lost] --> B[monika_server_crashed label]
    B --> C[Monika: Connection lost dialogue]
    C --> D{Attempt reconnect}
    D -->|Try 1| E[renpy.pause 2s]
    E --> F{socket.connect success?}
    F -->|Yes| G[Update state variables]
    G --> H[Monika: Im back!]
    H --> I[Jump to monika_chatting_text]
    F -->|No| D
    D -->|Try 2| E2[renpy.pause 2s]
    E2 --> F2{socket.connect success?}
    F2 -->|Yes| G
    F2 -->|No| D
    D -->|Try 3| E3[renpy.pause 2s]
    E3 --> F3{socket.connect success?}
    F3 -->|Yes| G
    F3 -->|No| J[Monika: Couldnt reconnect]
    J --> K[jump close_AI]
```

### 9.5 Optional Enhancement: VAD Status Display

When VAD is enabled, show visual feedback during voice recording:

```renpy
# Could be triggered by a TCP command from the bridge
# BRIDGE sends: VAD_LISTENING / VAD_PROCESSING
screen vad_status():
    zorder 100
    text "🎤 Listening..." size 14 color "#0f0" xalign 0.5 yalign 0.95
```

---

## Detailed Implementation Steps

### 9.1 Verify Zero-Change Compatibility

Before making any submod changes, verify that the bridge works with the **existing unmodified** submod:

1. Start Harmony Link
2. Start the bridge: `python -m harmony_bridge`
3. Start DDLC with the existing MAS + MonikA.I submod
4. Click "Let's chat together" in the MAS menu
5. Verify text chat works end-to-end
6. Verify emotions display correctly
7. Verify actions trigger correctly

**Test checklist:**
- [ ] RenPy connects to bridge on port 12346
- [ ] `chatbot/m` prefix is handled correctly
- [ ] User text is forwarded to Harmony Link
- [ ] AI response arrives with `|||` emotion and `/g` action
- [ ] 24 emotions display correct sprite codes
- [ ] All 9 action categories trigger correct labels
- [ ] `QUIT` command exits gracefully

### 9.2 Add VOICE Command Handler

Add the VOICE command handler to [`monikai_chat.rpy`](../../game/Submods/AI_submod/monikai_chat.rpy) in the `monikai_get_actions` label:

```renpy
label monikai_get_actions:
    m 1rsc "[monikaNickname] is thinking...{nw}"

    # 1. Receive the message from the server.
    $ message_received = receiveMessage()

    # 1a. Handle VOICE command (TTS audio playback)
    if message_received.startswith("VOICE:"):
        $ voice_path = message_received[6:]
        $ renpy.music.play(voice_path, channel="mvoice", loop=False)
        $ message_received = receiveMessage()

    # 1b. Handle STATUS command (connection state updates)
    if message_received.startswith("STATUS:"):
        $ harmony_link_connected = (message_received == "STATUS:connected")
        $ message_received = receiveMessage()

    # 2. Check for a server error message first.
    if message_received == "server_error":
        jump monika_server_crashed

    # 3. Split the message into the main payload and the action.
    # ... rest of existing code unchanged ...
```

### 9.3 Create Connection Status Indicator

Create new file `game/Submods/AI_submod/monikai_harmony_status.rpy` with the status screen (see Section 9.3 above).

Add `harmony_status_button()` call to the init block in [`monikai_chat.rpy:405-407`](../../game/Submods/AI_submod/monikai_chat.rpy:405).

### 9.4 Replace `monika_server_crashed` with Reconnection Logic

Modify [`monikai_topics.rpy:18-23`](../../game/Submods/AI_submod/monikai_topics.rpy:18) — replace the existing label with the reconnection version (see Section 9.4 above).

### 9.5 Test TTS Audio Playback

- [ ] Bridge sends VOICE command before text response
- [ ] RenPy receives VOICE command and plays on mvoice channel
- [ ] Audio plays through RenPy SFX mixer (volume controllable)
- [ ] Text response displays normally after VOICE command
- [ ] If no VOICE command sent, existing flow works unchanged

### 9.6 Test Connection Status Indicator

- [ ] Status shows "Disconnected" when bridge is not running at game start
- [ ] Status shows "Connected" when bridge is running
- [ ] Status updates when bridge sends STATUS commands
- [ ] Indicator does not interfere with existing overlay buttons

### 9.7 Test Graceful Reconnection

- [ ] Start chat with bridge running
- [ ] Kill bridge process mid-conversation
- [ ] Monika shows "connection lost" dialogue
- [ ] Monika attempts reconnection with visible pauses
- [ ] Restart bridge during reconnection attempts
- [ ] Monika reconnects and chat resumes
- [ ] If bridge stays down, Monika apologizes and exits gracefully
- [ ] Status indicator updates correctly through the reconnection flow

## Files to Modify

| File | Change Type | Description |
|------|-------------|-------------|
| `game/Submods/AI_submod/monikai_chat.rpy` | Required | Add VOICE + STATUS command handler in monikai_get_actions; add harmony_status_button call |
| `game/Submods/AI_submod/monikai_topics.rpy` | Required | Replace monika_server_crashed with reconnection logic |
| `game/Submods/AI_submod/monikai_harmony_status.rpy` | Create | New file: connection status indicator screen |

**Note**: The required changes are small and additive. The VOICE/STATUS handler adds 8 lines before existing code. The reconnection replaces 6 lines with ~30 lines. The status indicator is a new file. No existing code flow is broken.

## Codebase Mapping Documents Consulted

- [`monikai_chat.rpy:70-74`](../../game/Submods/AI_submod/monikai_chat.rpy:70) — socket/threading imports
- [`monikai_chat.rpy:386-396`](../../game/Submods/AI_submod/monikai_chat.rpy:386) — TCP client connection
- [`monikai_chat.rpy:391-396`](../../game/Submods/AI_submod/monikai_chat.rpy:391) — monikai_no_server initialization
- [`monikai_chat.rpy:405-407`](../../game/Submods/AI_submod/monikai_chat.rpy:405) — overlay screen registration
- [`monikai_chat.rpy:428-455`](../../game/Submods/AI_submod/monikai_chat.rpy:428) — Voice chat flow
- [`monikai_chat.rpy:554-602`](../../game/Submods/AI_submod/monikai_chat.rpy:554) — Response parsing and action dispatch
- [`monikai_chat.rpy:605-638`](../../game/Submods/AI_submod/monikai_chat.rpy:605) — Dialogue display with emotions
- [`monikai_buttons.rpy:37-68`](../../game/Submods/AI_submod/monikai_buttons.rpy:37) — Button overlay screens
- [`monikai_buttons.rpy:71-74`](../../game/Submods/AI_submod/monikai_buttons.rpy:71) — close_AI label
- [`monikai_topics.rpy:18-23`](../../game/Submods/AI_submod/monikai_topics.rpy:18) — monika_server_crashed label
- [`monikai_voicing.rpy:6`](../../game/Submods/AI_submod/monikai_voicing.rpy:6) — mvoice channel registration

## Progress Checklist

- [ ] Verify: Existing submod works with bridge without any changes
- [ ] Test: Text chat end-to-end
- [ ] Test: Emotion display
- [ ] Test: Action dispatch
- [ ] Test: Voice chat (if STT enabled)
- [ ] Add: VOICE command handler in monikai_get_actions
- [ ] Add: STATUS command handler in monikai_get_actions
- [ ] Create: monikai_harmony_status.rpy with connection status screen
- [ ] Add: harmony_status_button() call in init block
- [ ] Replace: monika_server_crashed label with reconnection logic
- [ ] Test: TTS audio plays on mvoice channel
- [ ] Test: Volume controllable through RenPy SFX mixer
- [ ] Test: Connection status indicator shows correct state
- [ ] Test: Graceful reconnection works (kill bridge mid-chat, restart)
- [ ] Test: Reconnection failure falls back gracefully
- [ ] Optional: Add VAD status display
