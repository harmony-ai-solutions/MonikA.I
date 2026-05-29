# MonikA.I - Progress

## What Works

### Fully Functional
- **AI Chatbot Integration**: Both text-generation-webui and SillyTavern backends work via Playwright browser automation
- **Text-to-Speech**: Three TTS engines supported (YourTTS, XTTS, Tortoise-TTS) with real-time audio playback via simpleaudio
- **Speech-to-Text**: OpenAI Whisper integration for microphone-based voice input
- **Emotion Classification**: NLI-based emotion detection driving probabilistic sprite transitions
- **Action Classification**: Zero-shot NLI for detecting player intent from chat context
- **Sprite Expression Engine**: 24 emotions with probabilistic pose, blush, crying, sweating transitions
- **Settings UI**: Tkinter login screen for configuration, in-game settings pane for toggles
- **Chat UI**: Text and voice chat buttons on MAS main screen with overlay integration
- **Voice Server**: Standalone TTS server on port 12344 for always-on voicing

### Stable
- Submod registration and auto-updater integration
- Two-process architecture (Python 3.9 backend ↔ Ren'Py Python 2.7 frontend)
- Per-sentence emotion payload format with Ren'Py rendering loop

## What Needs Building

### Reliability
- **Test Framework**: No tests exist for either backend or submod code
- **TCP Protocol**: Raw delimiter-based protocol needs structured serialization (JSON) and message framing
- **Error Handling**: No graceful degradation when AI backend is unreachable; browser automation failures are fatal
- **Retry Logic**: No retry mechanism if the AI backend hasn't finished starting

### Tech Debt
- **TTS Migration**: Coqui-AI upstream is deprecating models; a migration path to alternative TTS is needed
- **Browser Independence**: Explore non-browser methods for AI backend communication (direct API calls)
- **Code Duplication**: `voicing.py` largely duplicates TTS logic from `main.py`/`play_tts.py`
- **Dead Code**: `text_emotion.py` is legacy and unused in the main flow
- **Config Path Sensitivity**: `config.json` and YAML paths assume CWD is repo root

### Documentation
- **Installation Documentation**: README covers basics but setup is complex
- **Developer Documentation**: No contribution guide for AI backend or TTS model integration

## Current Status

| Aspect | Status |
|--------|--------|
| **Version** | 2.0 |
| **Backend Stability** | Moderate — Playwright automation is fragile |
| **Frontend Stability** | Good — Ren'Py submod code is mature |
| **Feature Completeness** | High — all core features implemented |
| **Test Coverage** | None |
| **Documentation** | Minimal |

## Known Issues

1. **Playwright Fragility**: Browser selector changes in upstream projects (text-generation-webui, SillyTavern) can break the automation without warning
2. **No Message Framing**: TCP protocol can fail on delimiter collisions if message content contains `/g`, `/m`, `|||`, or `&&&` sequences
3. **Visible Browser Required**: Cannot use headless mode; a visible Firefox window is a distraction during gameplay
4. **Slow TTS Startup**: TTS model loading happens at import time, delaying the overall process launch
5. **play_game Action Disabled**: Commented out because NLI classification triggered it too frequently on non-game content
6. **No Retry on Backend Unavailable**: If the AI backend isn't ready when Playwright navigates, the connection fails permanently
7. **Path Sensitivity**: The Python scripts assume the working directory is the repo root; launching from elsewhere breaks config loading
8. **Python 2.7 Debugging**: The Ren'Py submod runs in Python 2.7 with no type hints, making debugging difficult

## Evolution of Project Decisions

- **Phase 1 (Pre-1.0)**: Used character.ai website directly via browser automation
- **Phase 2 (~1.x)**: Migrated to local text-generation-webui for offline AI capabilities
- **Phase 3 (~2.0)**: Added SillyTavern support, rewrote emotion system with probabilistic engine, introduced NLI-based classifiers
- **Current**: Stable release with dual-backend support and comprehensive AI features
- **Future**: Uncertain — upstream Coqui-AI model deprecation may force TTS architecture changes
