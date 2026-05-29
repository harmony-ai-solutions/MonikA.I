# MonikA.I - Technical Context

## Technology Stack

### Core Runtime
| Technology | Version | Purpose |
|-----------|---------|---------|
| Python | 3.9 | Main backend language |
| Ren'Py | 6.99.12.4 | Game engine (via MAS/DDLC) |
| PyTorch | Compatible | ML model runtime (TTS, classifiers, Whisper) |

### AI/ML Components
- **Transformers (HuggingFace)**: Zero-shot NLI classification for emotions and actions (`tasksource/deberta-small-long-nli`)
- **OpenAI Whisper**: Speech-to-text model for microphone input
- **Coqui-AI TTS**: YourTTS and XTTS models for voice synthesis
- **Tortoise-TTS**: Alternative high-quality TTS engine
- **Legacy Emotion Classifier**: `michellejieli/emotion_text_classifier` via transformers pipeline (in `text_emotion.py`)

### Automation & UI
- **Playwright**: Browser automation for AI backend interaction (Firefox)
- **Tkinter**: Login/configuration screen
- **simpleaudio**: WAV audio playback
- **SpeechRecognition + PyAudio**: Microphone capture

### File Formats
- **YAML**: Configuration (`actions.yml`, `monika.yaml`)
- **JSON**: Coqui TTS model registry (`scripts/.models.json`), runtime config (`config.json`)
- **WAV**: Voice samples and TTS output

## Development Setup

**Primary Platform**: Windows 10/11  
**IDE**: VS Code  
**Shell**: Git Bash  
**Python**: Virtual environment with Python 3.9

### Installation Notes
- GPU (CUDA) strongly recommended for TTS and classifier performance
- Playwright requires browser installation: `playwright install firefox`
- Coqui TTS requires setting `COQUI_TOS_AGREED=1` environment variable
- Tortoise-TTS requires `voicefixer` for audio enhancement on CUDA

## Key Dependencies

### Python Backend
- `torch`, `torchvision`, `torchaudio` — deep learning runtime
- `transformers` — HuggingFace pipeline API
- `playwright` — browser automation (requires `playwright install`)
- `TTS` — Coqui-AI TTS library
- `tortoise-tts-fast` — optimized Tortoise inference
- `openai-whisper` — speech recognition
- `simpleaudio` — direct WAV playback
- `PyYAML` — configuration parsing
- `SpeechRecognition` + `PyAudio` — microphone capture
- `voicefixer` — Tortoise audio post-processing
- `numpy` — array operations

### Ren'Py Submod (bundled in MAS)
All six `.rpy` files in `game/Submods/AI_submod/`

## Technical Constraints

1. **Ren'Py Python 2.7 Limitation**: The MAS game runs on Ren'Py 6.99.12.4 with Python 2.7. All computationally intensive work (ML, TTS, browser automation) must run in the Python 3.9 backend process, communicating via TCP.

2. **Two-Process Architecture**: The Python backend must launch first and keep running while MAS starts. If the backend crashes, the submod detects it via `monikai_no_server` flag and shows an error.

3. **No Headless Browser**: Playwright launches Firefox in visible mode because text-generation-webui and SillyTavern require UI interaction.

4. **Port Conflicts**: The main chat server uses port 12346 and the voice-only server uses port 12344. They must not conflict with each other or other services.

5. **TCP Protocol Fragility**: The communication protocol uses raw string delimiters (`/m`, `/g`, `|||`, `&&&`) with no error correction. Network issues or message ordering problems can cause parsing failures.

6. **Coqui License Agreement**: Must set `COQUI_TOS_AGREED=1` before importing TTS.

7. **Performance on CPU**: TTS and classifiers are noticeably slow without GPU acceleration. Tortoise-TTS is particularly resource-intensive.

## Batch Scripts

| Script | Purpose |
|--------|---------|
| `run.bat` | Main launcher |
| `startup.bat` | Alternative startup sequence |
| `update.bat` | Update helper |
| `voice.bat` | Launch voice-only TTS server |
| `debug scripts/*` | Testing and debugging utilities |

## Integration Points with MAS

| MAS Integration | File | Mechanism |
|----------------|------|-----------|
| Submod registration | `monikai_header.rpy` | `mas_submod_utils.Submod()` |
| Settings pane | `monikai_buttons.rpy` | Screen `monikai_chat_settings` |
| Overlay buttons | `monikai_buttons.rpy` | `config.overlay_screens.append()` |
| Action labels | `monikai_actions.rpy` | Calls to `mas_gainAffection()`, `mas_pick_a_game()`, etc. |
| Idle mode | `monikai_actions.rpy` | `mas_setupIdleMode()` |
| Sprite rendering | `monikai_chat.rpy` | `renpy.show("monika " + sprite_code)` |
| Voice hook | `monikai_voicing.rpy` | Monkey-patches `renpy.say` |
| Event registration | `monikai_topics.rpy` | `addEvent(Event(...))` |
