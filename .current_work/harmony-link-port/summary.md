# MonikA.I → Harmony Link Port — Implementation Plan

## Overview

This plan covers porting MonikA.I from its current Playwright-based browser automation backend to the Harmony Link ecosystem. The approach uses a **Python Bridge Process** (Hypothesis B from research) that:

- Maintains **zero breaking changes** to the existing RenPy MAS submod
- Acts as a **drop-in TCP replacement** on port 12346
- Translates between the existing MonikA.I TCP protocol and Harmony Link WebSocket events
- Preserves the full 24-emotion system and MAS sprite code generation in RenPy
- Enables Harmony Link's AI backend, TTS, STT, and emotion engine capabilities

### Architecture

```mermaid
graph LR
    subgraph RenPy Process
        MAS[MAS Submod<br/>monikai_chat.rpy]
    end

    subgraph Bridge Process - Python 3.9+
        TCPSrv[TCP Server<br/>:12346]
        Translator[Protocol<br/>Translator]
        WSCli[WebSocket Client<br/>ws://127.0.0.1:28080]
        EMap[Emotion Mapper<br/>Ekman8 to 24-emotion]
        AMap[Action Classifier<br/>RAG + Regex Dual-Mode]
        TTS[TTS Handler]
        STT[STT Handler]
    end

    subgraph Harmony Link
        HLES[Event Server<br/>:28080]
        AI[AI Backend<br/>Cognition + LLM]
        HLTTTS[TTS Module]
        HLSTT[STT Module]
    end

    MAS -- TCP raw text --> TCPSrv
    TCPSrv --> Translator
    Translator --> EMap
    Translator --> AMap
    Translator --> TTS
    Translator --> STT
    Translator -- WebSocket JSON events --> WSCli
    WSCli <--> HLES
    HLES <--> AI
    HLES <--> HLTTTS
    HLES <--> HLSTT
    TCPSrv -- TCP raw text --> MAS
```

### Validated Technical Details

| Component | Detail | Source |
|-----------|--------|--------|
| TCP Protocol | Port 12346, raw text, `/g` action separator, `&&&` chunk separator, `\|\|\|` emotion separator | [`main.py`](../../main.py:309) |
| RenPy Client | Port 12346, BUFSIZ 8096, `chatbot/m` prefix | [`monikai_chat.rpy`](../../game/Submods/AI_submod/monikai_chat.rpy:386) |
| Voice Server | Port 12344, separate process, Coqui YourTTS | [`voicing.py`](../../voicing.py:35) |
| 24 Emotions | triumphant through neutral, with polarity/tags/sprite forms | [`monikai_chat.rpy`](../../game/Submods/AI_submod/monikai_chat.rpy:263) |
| 9 Action Types | play_game, goodbye, greetings, go_somewhere, change_clothes, be_right_back, ask_kiss, normal_chat, compliment | [`actions.yml`](../../actions.yml) |
| HL WebSocket | `ws://127.0.0.1:28080` | VNGE `harmony.ini` |
| HL Event Format | `{event_id, event_type, status, payload}` | HL `events/events.go:128` |
| HL Key Events | INIT_ENTITY, ENTITY_UTTERANCE, AI_SPEECH, AI_EXPRESSION_UPDATE, STT_INPUT_AUDIO, TTS_GENERATE_SPEECH | HL `events/events.go:15` |
| HL Utterance | `{message_id, entity_id, type, content, audio, audio_file, audio_type, audio_duration}` | HL `events/events.go:136` |

### Key Design Decisions

1. **Bridge is a separate Python process** — not embedded in RenPy. This avoids Python 2.7/3.x compatibility issues.
2. **TCP protocol preserved exactly** — RenPy submod requires zero changes for basic operation.
3. **Emotion mapping: Ekman8 → 24-emotion** — Harmony Link sends Ekman8 emotions; bridge maps to closest MonikA.I emotion before sending to RenPy.
4. **Action classification: RAG + regex dual-mode** — Uses Harmony Link RAG for semantic matching when available, falls back to regex. Configurable mode: auto/rag/regex.
5. **TTS via Harmony Link** — Bridge requests TTS from Harmony Link, receives audio file path, signals RenPy to play it.
6. **STT via Harmony Link** — Bridge captures microphone audio, sends to Harmony Link STT, receives transcription.
7. **HTTP fallback available** — If WebSocket fails, bridge can use HTTP POST to `http://127.0.0.1:28080`.

### Dependencies

| Package | Purpose | Required |
|---------|---------|----------|
| `websockets` | Harmony Link WebSocket client | Yes |
| `pyaudio` | Microphone capture for STT | Optional - STT only |
| `soundfile` | Audio file handling for TTS playback | Optional - TTS only |
| `pyyaml` | Config file parsing | Yes |

## Phase List

| Phase | Name | Description |
|-------|------|-------------|
| 1 | Project Setup & Bridge Skeleton | Directory structure, config, main entry point, logging |
| 2 | Harmony Link WebSocket Client | Connect, authenticate, send/receive events, reconnection |
| 3 | TCP Server - RenPy-facing | Backward-compatible TCP server on port 12346 |
| 4 | Protocol Translation | Bidirectional TCP ↔ Harmony Link event mapping |
| 5 | Emotion Mapping | Ekman8 → 24-emotion → MAS sprite code mapping with Plutchik dyads & intensity |
| 6 | Action Classification | Dual-mode RAG + regex action detection with configurable fallback |
| 7 | TTS Integration | Harmony Link TTS → audio file → RenPy mvoice channel playback |
| 7.2 | Voice Server Replacement | Optional: Replace voicing.py with bridge on port 12344 for always-on TTS |
| 8 | STT Integration | Microphone → Harmony Link STT → text, with optional VAD support |
| 9 | RenPy Submod Updates | TTS VOICE command, connection status indicator, graceful reconnection with 3 retries |
| 10 | Configuration & Startup | DDLC-themed tkinter config GUI, Harmony Link settings, launch scripts |
| 11 | Testing & Documentation | Integration tests, user guide, changelog |

## Implementation Status

Track the completion of each phase as implementation progresses:

- [ ] **Phase 1: Project Setup & Bridge Skeleton** ([1-1-BridgeSkeleton.md](1-1-BridgeSkeleton.md))
- [ ] **Phase 2: Harmony Link WebSocket Client**
  - [ ] WebSocket Client Core ([2-1-WebSocketClient.md](2-1-WebSocketClient.md))
  - [ ] Event Handler Registry ([2-2-EventHandlerRegistry.md](2-2-EventHandlerRegistry.md))
- [ ] **Phase 3: TCP Server - RenPy-facing** ([3-1-TCPServer.md](3-1-TCPServer.md))
- [ ] **Phase 4: Protocol Translation** ([4-1-ProtocolTranslation.md](4-1-ProtocolTranslation.md))
- [ ] **Phase 5: Emotion Mapping**
  - [ ] Emotion Mapping with Plutchik Dyads & Intensity ([5-1-EmotionMapping.md](5-1-EmotionMapping.md))
  - [ ] Enhanced AI_EXPRESSION_UPDATE Protocol ([5-2-PlutchikProtocol.md](5-2-PlutchikProtocol.md))
- [ ] **Phase 6: Action Classification** ([6-1-ActionClassification.md](6-1-ActionClassification.md))
- [ ] **Phase 7: TTS Integration**
  - [ ] TTS via RenPy mvoice Channel ([7-1-TTSIntegration.md](7-1-TTSIntegration.md))
  - [ ] Optional: Voice Server Replacement ([7-2-TTSAudioProtocol.md](7-2-TTSAudioProtocol.md))
- [ ] **Phase 8: STT Integration with VAD** ([8-1-STTIntegration.md](8-1-STTIntegration.md))
- [ ] **Phase 9: RenPy Submod Updates** ([9-1-RenPySubmodUpdates.md](9-1-RenPySubmodUpdates.md))
- [ ] **Phase 10: Configuration & Startup** ([10-1-ConfigurationStartup.md](10-1-ConfigurationStartup.md))
- [ ] **Phase 11: Testing & Documentation** ([11-1-TestingDocumentation.md](11-1-TestingDocumentation.md))
