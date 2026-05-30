# MonikA.I - Active Context

## Current Focus
Initial Memory Bank creation for the MonikA.I repository. This repo has been added to the Harmony AI workspace alongside `MonikaModDev` to facilitate integrated development of the AI submod for Monika After Story.

## Recent Changes
This is the initial documentation pass — no recent code changes have occurred.

## Next Steps
1. **Code Review**: Identify areas for improvement — particularly around TCP protocol robustness and error handling
2. **TTS Evolution**: Coqui-AI models are being deprecated by the upstream project; migration path may be needed
3. **Protocol Stability**: The raw TCP delimiter protocol (`/m`, `/g`, `|||`, `&&&`) is fragile — consider structured serialization (JSON)
4. **Backend Independence**: Explore non-browser-based AI backend connections for better reliability
5. **Consolidation**: `voicing.py` duplicates some TTS logic from `main.py`/`play_tts.py` — consider merging
6. **Testing**: No test framework currently exists for either backend or submod code

## Active Decisions

| Decision | Rationale |
|----------|-----------|
| .toon files as primary | Token efficiency per workspace rules; mirrors MonikaModDev convention |
| Architect mode only | No code changes during initial memory bank creation |
| Separate voice server port | Avoids audio playback blocking the main chat protocol |
| Visible browser for Playwright | Both text-gen-webui and SillyTavern require UI interaction |
| Single NLI model for both tasks | `tasksource/deberta-small-long-nli` handles both actions and emotions |

## Important Patterns Discovered

### Probabilistic Emotion Engine
The `monikai_emotions` class is a notable piece of engineering — it's not a simple emotion-to-sprite mapping but a probabilistic state machine that:
- Maintains persistent state (blush, cry level, sweat, pose) across dialogue turns
- Uses probability thresholds for transitions (not deterministic)
- Implements "anticry" buffer to prevent rapid crying oscillation
- Supports emotion per sentence via `sentence|||emotion&&&` delimited payloads

### Dual Backend Support
The codebase supports both `text-generation-webui` and `SillyTavern` as AI backends, selected at launch. This provides flexibility but also doubles the maintenance surface for browser selectors.

### Actions Are Opt-In
Action classification is disabled by default (`persistent._use_monikai_actions = False`), likely because the NLI-based classification can be unpredictable. The `play_game` action is specifically commented out for over-triggering.

## Learnings
- The `step` counter in the chat protocol manages TTS audio overlap (stops previous playback)
- The socket goes non-blocking briefly after browser launch to absorb optional pings
- `main.py` initializes ALL classifiers, TTS, and STT models at import time — slow startup
- The legacy `text_emotion.py` uses a different model (`michellejieli/emotion_text_classifier`) but isn't actually called from `main.py` anymore
- The login screen creates `config.json` which stores all settings persistently
- TTS output uses `simpleaudio` for real-time playback, not file-based
- The `renpy.say` monkey-patch in `monikai_voicing.rpy` silently sends all dialogue text to the TTS port
