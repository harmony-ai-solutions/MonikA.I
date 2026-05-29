# MonikA.I - System Patterns

## Architecture Overview

MonikA.I uses a **two-process architecture** with a Python backend communicating with the Ren'Py-based MAS game over local TCP sockets.

```mermaid
flowchart TB
    subgraph Python_Backend
        main_py[main.py]
        login[login_screen.py]
        tts_engine[play_tts.py]
        stt_engine[Whisper]
        classifier[NLI Classifier]
        browser[Playwright Browser]
        voice_server[voicing.py :12344]
    end

    subgraph RenPy_Frontend
        chat_rpy[monikai_chat.rpy]
        emotion_engine[monikai_emotions]
        actions_rpy[monikai_actions.rpy]
        buttons_rpy[monikai_buttons.rpy]
        voicing_rpy[monikai_voicing.rpy]
        topics_rpy[monikai_topics.rpy]
    end

    subgraph AI_Backend
        tgw[text-generation-webui]
        st[SillyTavern]
    end

    Player -- type/speak --> RenPy_Frontend
    RenPy_Frontend -- TCP :12346 --> main_py
    main_py -- browser automation --> AI_Backend
    AI_Backend -- AI response --> main_py
    main_py -- emotion+action classified payload --> RenPy_Frontend
    main_py -- TTS audio --> speakers
    RenPy_Frontend -- renpy.say hook --> voice_server
    voice_server -- TTS audio --> speakers
```

## Communication Protocol

### Chat Port (12346)
Messages between Ren'Py and Python backend use a simple delimiter-based protocol:

Player → Backend: `{message}/g{step}`  
Backend → Game: `{payload}/g{action_key}`

Where payload format for emotions mode is:  
`sentence|||emotion&&&sentence|||emotion&&&...`

### Voice Port (12344)
Standalone TTS server (`voicing.py`) receives plain text via TCP and plays it using YourTTS with voice samples.

## Emotion Engine Design

The custom sprite emotion system in `monikai_chat.rpy` is a **probabilistic state machine** with:

| Component | State Space | Mechanism |
|-----------|------------|-----------|
| **Pose** | 1-7 (integer) | Transition matrix filtered by polarity; random choice among valid transitions |
| **Blush** | (bool, bool) — light/full | Probability-driven toggle per emotion tag |
| **Crying** | Integer -3 to +3 | Chaotic drift with anticry buffer; secondary tags control drift limits |
| **Sweating** | -1 (left), 0 (none), +1 (right) | Probability-driven onset/offset |

Each emotion instance defines:
- **Form string**: A compact DSL encoding pose, eyes, eyebrows, lips, and special markers
- **Tags**: Blush/cry/sweat modifiers with probabilities (strong/weak variants)
- **Polarity**: Positive/neutral/negative — gates valid pose transitions

## Backend Integration Patterns

### text-generation-webui
- Playwright launches Firefox browser pointing to `http://127.0.0.1:7860`
- Page selectors use text-gen-webui's specific CSS classes
- Character persona loaded from `monika.yaml`

### SillyTavern
- Playwright launches browser pointing to `http://127.0.0.1:8000`
- Different selectors (`#send_textarea`, `#send_but`, `.mes_stop`, `.mes`)
- Works with any backend SillyTavern supports (OpenAI, Kobold, etc.)

## Action System

Messages are classified via zero-shot NLI against candidate labels from `actions.yml`. Detected actions trigger corresponding MAS labels:

| Action | Game Effect |
|--------|------------|
| `compliment` | `mas_gainAffection()` |
| `change_clothes` | Opens MAS clothing selector |
| `change_weather` | Opens MAS weather changer |
| `go_somewhere` | Opens MAS background changer |
| `goodbye` | Exits chat, schedules idle callback |
| `ask_kiss` | Triggers kiss animation if allowed |
| `be_right_back` | Sets MAS idle mode |
| `normal_chat` | No action, continues conversation |
| `play_game` | Opens MAS game picker (disabled — triggers too often) |

## Submod Registration

MonikA.I registers as a MAS submod via the standard MAS submod API:
- `init -990` in `monikai_header.rpy` registers `Submod(author="Rubiksman1006", name="AI_submod", version="2.0")`
- Settings pane: `monikai_chat_settings` screen
- Auto-updater via Submod Updater Plugin pointing to `Rubiksman78/MonikA.I`
