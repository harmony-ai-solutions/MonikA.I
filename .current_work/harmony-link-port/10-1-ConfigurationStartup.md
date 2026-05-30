# Phase 10: Configuration & Startup

## Objective

Create a Harmony Link bridge configuration GUI following the existing MonikA.I tkinter pattern, and integrate it into a streamlined startup process. The GUI replaces the original `login_screen.py` for Harmony Link mode while preserving the existing file for backward compatibility.

## Investigation Findings

### 10.0.1 Existing Login Screen Pattern

The existing [`scripts/login_screen.py`](../../scripts/login_screen.py) follows a specific pattern:

**Architecture:**
1. Opens a tkinter window with DDLC-themed pink aesthetic
2. Loads existing config from `config.json` (if present)
3. User configures settings via radio buttons, text entries, and dropdowns
4. User clicks the "Start" button (custom image: `images/login/button_background.png`)
5. `get_input()` reads all widget values into global variables
6. `root.destroy()` closes the window
7. After `root.mainloop()` returns, code converts values and builds `CONFIG` dict
8. Config is saved to `config.json`
9. `main.py` imports `CONFIG` at module level: `from scripts.login_screen import CONFIG`

**DDLC Color Palette (from [`login_screen.py:14-18`](../../scripts/login_screen.py:14)):**
```python
doki_white = "#F9F3F9"
doki_dark_pink = '#F9B7DB'
doki_light_pink = '#F4DCEA'
doki_purple = '#AB6999'
menu_background_pink = '#EC9DC8'
```

**Key implementation details:**
- Background image: `images/login/login_background.png` (placed via `tk.Label` + `tk.PhotoImage`)
- Button image: `images/login/button_background.png` (placed via `tk.Button` + `tk.PhotoImage`)
- Uses `tk.LabelFrame` for grouped settings with colored headers
- Uses `tk.Radiobutton` with custom `aspect_params` dict for consistent DDLC styling
- Window close handler raises `SystemExit` to prevent running without config
- Config values are converted from string to int via `int(eval(str(...)))` pattern

### 10.0.2 Existing Startup Flow

**[`run.bat`](../../run.bat):**
```bat
@echo off
"libs/python.exe" main.py
```

**[`main.py:15`](../../main.py:15):**
```python
from scripts.login_screen import CONFIG
```

This import triggers `login_screen.py` to execute (showing the GUI). After the GUI closes, `main.py` continues with the CONFIG dict.

**[`startup.bat`](../../startup.bat):** Only used for first-time setup (installing dependencies). Not relevant for the bridge.

### 10.0.3 Config File Format

The existing config is stored in `config.json` as a flat key-value dictionary:

```json
{
    "BACKEND_TYPE": "SillyTavern",
    "GAME_PATH": "C:/Games/DDLC",
    "WEBUI_PATH": "",
    "ST_PATH": "C:/SillyTavern",
    "USE_TTS": 1,
    "LAUNCH_YOURSELF": 0,
    "LAUNCH_YOURSELF_WEBUI": 0,
    "LAUNCH_YOURSELF_ST": 0,
    "USE_ACTIONS": 1,
    "USE_EMOTIONS": 1,
    "TTS_MODEL": "Your TTS",
    "USE_SPEECH_RECOGNITION": 0,
    "VOICE_SAMPLE_TORTOISE": "monika_voice",
    "VOICE_SAMPLE_COQUI": "Monika2.wav"
}
```

---

## Design Decisions

### Decision 1: Separate GUI File (Not Replacing `login_screen.py`)

**Rationale:** The existing `login_screen.py` is tightly coupled to `main.py` (the Playwright-based backend). The Harmony Link bridge has completely different settings. Creating a separate file avoids breaking the existing flow.

**Approach:** Create `scripts/harmony_login_screen.py` as a standalone file. The bridge's `__main__.py` imports from this file instead of `login_screen.py`.

### Decision 2: Save to `config.json` (Same File)

**Rationale:** Using the same `config.json` file allows:
- Sharing `GAME_PATH` between the original backend and the bridge
- Users switching between backends don't need separate configs
- The existing `load_from_json()` pattern is preserved

**Approach:** Add Harmony Link specific keys with a `HARMONY_` prefix to the existing `config.json`. The bridge reads these keys; the original backend ignores them.

### Decision 3: DDLC-Themed Aesthetic (Matching Existing Pattern)

**Rationale:** The user confirmed this is the correct approach. The existing mod uses a DDLC-themed tkinter GUI, and the bridge should follow the same pattern for consistency.

**Approach:** Reuse the exact same color palette, background image, and button style from `login_screen.py`.

---

## Detailed Implementation

### 10.1 Harmony Link Config GUI

Create `scripts/harmony_login_screen.py`:

```python
"""
Harmony Link Bridge Configuration GUI
DDLC-themed tkinter window matching the existing MonikA.I login screen pattern.
"""
import os
import sys
import tkinter as tk
import json

# DDLC Color Palette (same as login_screen.py)
doki_white = "#F9F3F9"
doki_dark_pink = '#F9B7DB'
doki_light_pink = '#F4DCEA'
doki_purple = '#AB6999'
menu_background_pink = '#EC9DC8'

root = tk.Tk()
root.title("MonikA.I - Harmony Link Bridge")
root.geometry("900x550")

# Background image (reuse existing)
bg_image = tk.PhotoImage(file=r"images\login\login_background.png")
background_label = tk.Label(root, image=bg_image)
background_label.place(x=0, y=0, relwidth=1, relheight=1)

# --- Shared helper ---
def load_from_json(variable, entry):
    try:
        with open("config.json", "r") as file:
            config = json.load(file)
        variable_to_insert = config[variable]
        entry.delete(0, tk.END)
        entry.insert(0, variable_to_insert)
    except (FileNotFoundError, KeyError):
        pass

# --- UI Frames ---
# Harmony Link Connection Settings
hl_frame = tk.LabelFrame(
    root,
    bg=menu_background_pink,
    text="Harmony Link Connection",
    fg='white',
    font=("Helvetica", 16, "bold"),
    bd=5
)
hl_frame.place(anchor="c", relx=.5, rely=0.12)

# Feature Toggles
feat_frame = tk.LabelFrame(
    root,
    bg=menu_background_pink,
    text="Bridge Features",
    fg='white',
    font=("Helvetica", 16, "bold"),
    bd=5
)
feat_frame.place(anchor="c", relx=.5, rely=0.45)

# Game Settings
game_frame = tk.LabelFrame(
    root,
    bg=menu_background_pink,
    text="Game Settings",
    fg='white',
    font=("Helvetica", 16, "bold"),
    bd=5
)
game_frame.place(anchor="c", relx=.5, rely=0.75)

# --- Variables ---
bold_font = ('helvetic', 10, 'bold')
aspect_params = {
    "bg": menu_background_pink,
    "activeforeground": 'white',
    "fg": 'white',
    "activebackground": doki_light_pink,
    "selectcolor": doki_purple,
    "font": bold_font
}

harmony_ws_url = tk.StringVar()
harmony_entity_id = tk.StringVar()
game_path = tk.StringVar()
use_tts = tk.StringVar()
use_stt = tk.StringVar()
use_emotions = tk.StringVar()
use_actions = tk.StringVar()
action_mode = tk.StringVar()
launch_game = tk.StringVar()

# --- Harmony Link Connection Frame ---
tk.Label(hl_frame, text="WebSocket URL", bg=menu_background_pink, fg='white', font=bold_font).grid(row=0, column=0, padx=5, pady=2)
ws_entry = tk.Entry(hl_frame, textvariable=harmony_ws_url, width=30, bg=doki_white, fg='black')
ws_entry.grid(row=0, column=1, padx=5, pady=2)

tk.Label(hl_frame, text="Entity ID", bg=menu_background_pink, fg='white', font=bold_font).grid(row=1, column=0, padx=5, pady=2)
entity_entry = tk.Entry(hl_frame, textvariable=harmony_entity_id, width=30, bg=doki_white, fg='black')
entity_entry.grid(row=1, column=1, padx=5, pady=2)

# --- Feature Toggles Frame ---
tk.Label(feat_frame, text="TTS", bg=menu_background_pink, fg='white', font=bold_font).grid(row=0, column=0, padx=5)
tk.Radiobutton(feat_frame, text="Yes", variable=use_tts, value=True, **aspect_params).grid(row=0, column=1)
tk.Radiobutton(feat_frame, text="No", variable=use_tts, value=False, **aspect_params).grid(row=0, column=2)

tk.Label(feat_frame, text="STT", bg=menu_background_pink, fg='white', font=bold_font).grid(row=1, column=0, padx=5)
tk.Radiobutton(feat_frame, text="Yes", variable=use_stt, value=True, **aspect_params).grid(row=1, column=1)
tk.Radiobutton(feat_frame, text="No", variable=use_stt, value=False, **aspect_params).grid(row=1, column=2)

tk.Label(feat_frame, text="Emotion Mapping", bg=menu_background_pink, fg='white', font=bold_font).grid(row=2, column=0, padx=5)
tk.Radiobutton(feat_frame, text="Yes", variable=use_emotions, value=True, **aspect_params).grid(row=2, column=1)
tk.Radiobutton(feat_frame, text="No", variable=use_emotions, value=False, **aspect_params).grid(row=2, column=2)

tk.Label(feat_frame, text="Action Classification", bg=menu_background_pink, fg='white', font=bold_font).grid(row=3, column=0, padx=5)
tk.Radiobutton(feat_frame, text="Yes", variable=use_actions, value=True, **aspect_params).grid(row=3, column=1)
tk.Radiobutton(feat_frame, text="No", variable=use_actions, value=False, **aspect_params).grid(row=3, column=2)

tk.Label(feat_frame, text="Action Mode", bg=menu_background_pink, fg='white', font=bold_font).grid(row=4, column=0, padx=5)
action_menu = tk.OptionMenu(feat_frame, action_mode, "auto", "rag", "regex")
action_menu.config(bg=doki_white, fg='black')
action_menu.grid(row=4, column=1, columnspan=2, sticky="w", padx=5)

# --- Game Settings Frame ---
tk.Label(game_frame, text="Game Path", bg=menu_background_pink, fg='white', font=bold_font).grid(row=0, column=0, padx=5)
game_path_entry = tk.Entry(game_frame, textvariable=game_path, width=40, bg=doki_white, fg='black')
game_path_entry.grid(row=0, column=1, padx=5)

tk.Label(game_frame, text="Launch Game", bg=menu_background_pink, fg='white', font=bold_font).grid(row=1, column=0, padx=5)
tk.Radiobutton(game_frame, text="Yes", variable=launch_game, value=True, **aspect_params).grid(row=1, column=1, sticky="w")
tk.Radiobutton(game_frame, text="No", variable=launch_game, value=False, **aspect_params).grid(row=1, column=2)

# --- Load existing config ---
if not os.path.exists("config.json"):
    harmony_ws_url.set("ws://127.0.0.1:28080")
    harmony_entity_id.set("monika")
    use_tts.set(True)
    use_stt.set(True)
    use_emotions.set(True)
    use_actions.set(True)
    action_mode.set("auto")
    launch_game.set(False)
else:
    with open("config.json", "r") as f:
        config = json.load(f)
    harmony_ws_url.set(config.get("HARMONY_WS_URL", "ws://127.0.0.1:28080"))
    harmony_entity_id.set(config.get("HARMONY_ENTITY_ID", "monika"))
    use_tts.set(config.get("HARMONY_USE_TTS", True))
    use_stt.set(config.get("HARMONY_USE_STT", True))
    use_emotions.set(config.get("HARMONY_USE_EMOTIONS", True))
    use_actions.set(config.get("HARMONY_USE_ACTIONS", True))
    action_mode.set(config.get("HARMONY_ACTION_MODE", "auto"))
    launch_game.set(config.get("HARMONY_LAUNCH_GAME", False))
    # Load shared GAME_PATH
    if "GAME_PATH" in config:
        game_path.set(config["GAME_PATH"])

# --- Start button ---
def get_input():
    global HARMONY_WS_URL, HARMONY_ENTITY_ID, GAME_PATH
    global HARMONY_USE_TTS, HARMONY_USE_STT, HARMONY_USE_EMOTIONS
    global HARMONY_USE_ACTIONS, HARMONY_ACTION_MODE, HARMONY_LAUNCH_GAME

    HARMONY_WS_URL = harmony_ws_url.get()
    HARMONY_ENTITY_ID = harmony_entity_id.get()
    GAME_PATH = game_path.get()
    HARMONY_USE_TTS = use_tts.get()
    HARMONY_USE_STT = use_stt.get()
    HARMONY_USE_EMOTIONS = use_emotions.get()
    HARMONY_USE_ACTIONS = use_actions.get()
    HARMONY_ACTION_MODE = action_mode.get()
    HARMONY_LAUNCH_GAME = launch_game.get()
    root.destroy()

button_background = tk.PhotoImage(file=r"images\login\button_background.png")
button = tk.Button(root, image=button_background, height=40, width=214, command=get_input, bd=0)
button.place(relx=0.5, rely=0.92, anchor=tk.CENTER)

def on_closing():
    root.destroy()
    raise SystemExit

root.protocol("WM_DELETE_WINDOW", on_closing)
root.mainloop()

# Convert string values to boolean-like integers (same pattern as login_screen.py)
HARMONY_USE_TTS = int(eval(str(HARMONY_USE_TTS)))
HARMONY_USE_STT = int(eval(str(HARMONY_USE_STT)))
HARMONY_USE_EMOTIONS = int(eval(str(HARMONY_USE_EMOTIONS)))
HARMONY_USE_ACTIONS = int(eval(str(HARMONY_USE_ACTIONS)))
HARMONY_LAUNCH_GAME = int(eval(str(HARMONY_LAUNCH_GAME)))

# Build CONFIG dict — merge with existing config.json to preserve non-Harmony settings
CONFIG = {}
if os.path.exists("config.json"):
    with open("config.json", "r") as f:
        CONFIG = json.load(f)

CONFIG.update({
    "HARMONY_WS_URL": HARMONY_WS_URL,
    "HARMONY_ENTITY_ID": HARMONY_ENTITY_ID,
    "GAME_PATH": GAME_PATH,
    "HARMONY_USE_TTS": HARMONY_USE_TTS,
    "HARMONY_USE_STT": HARMONY_USE_STT,
    "HARMONY_USE_EMOTIONS": HARMONY_USE_EMOTIONS,
    "HARMONY_USE_ACTIONS": HARMONY_USE_ACTIONS,
    "HARMONY_ACTION_MODE": HARMONY_ACTION_MODE,
    "HARMONY_LAUNCH_GAME": HARMONY_LAUNCH_GAME,
})

with open("config.json", "w") as f:
    json.dump(CONFIG, f, indent=2)
```

### 10.2 Bridge Entry Point Integration

Update `harmony_bridge/__main__.py` to import from the Harmony login screen:

```python
"""
Harmony Link Bridge - Main Entry Point
Run with: python -m harmony_bridge
"""
import asyncio
import logging
import os
import subprocess
import sys

# Import config from Harmony login screen (shows GUI on import)
from scripts.harmony_login_screen import CONFIG

from harmony_bridge.config import BridgeConfig
from harmony_bridge.logging import setup_logging
from harmony_bridge.bridge import HarmonyBridge

logger = logging.getLogger(__name__)


async def main():
    """Main entry point for the Harmony Link bridge."""
    # Build BridgeConfig from the GUI's CONFIG dict
    config = BridgeConfig.from_dict(CONFIG)

    # Setup logging
    setup_logging(config)
    logger.info("=" * 60)
    logger.info("MonikA.I Harmony Link Bridge v0.1.0")
    logger.info("=" * 60)

    # Launch game if configured
    launch_game_if_configured(config)

    # Create and start bridge
    bridge = HarmonyBridge(config)

    try:
        await bridge.start()
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    except Exception as e:
        logger.error("Bridge failed: %s", e)
        import traceback
        traceback.print_exc()
    finally:
        await bridge.stop()


def launch_game_if_configured(config):
    """Launch DDLC if configured to do so."""
    game_path = config.get("GAME_PATH", "")
    launch = config.get("HARMONY_LAUNCH_GAME", False)
    if launch and game_path and os.path.exists(game_path):
        logger.info("Launching game: %s", game_path)
        subprocess.Popen(game_path + '/DDLC.exe')
    else:
        logger.info("Game launch not configured. Launch DDLC manually.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nBridge stopped by user.")
        sys.exit(0)
```

### 10.3 Launch Scripts

**`run_harmony_bridge.bat`** (Windows — placed in project root):
```bat
@echo off
title MonikA.I - Harmony Link Bridge
echo ================================================
echo   MonikA.I - Harmony Link Bridge
echo ================================================
echo.
echo Make sure Harmony Link is running before starting!
echo.
"libs/python.exe" -m harmony_bridge %*
pause
```

**`run_harmony_bridge.sh`** (Linux/Mac — placed in project root):
```bash
#!/bin/bash
echo "================================================"
echo "  MonikA.I - Harmony Link Bridge"
echo "================================================"
echo ""
echo "Make sure Harmony Link is running before starting!"
echo ""
python3 -m harmony_bridge "$@"
```

### 10.4 Config Discovery Fallback

For users who want to run the bridge without the GUI (headless/server mode), support loading directly from `config.json`:

```python
# In harmony_bridge/config.py

import json
import os

class BridgeConfig:
    """Bridge configuration, loaded from CONFIG dict or config.json."""

    def __init__(self, config_dict=None):
        self._config = config_dict or self._load_from_file()

    def _load_from_file(self):
        """Load config from config.json (fallback when no GUI)."""
        config_paths = [
            "config.json",
            "harmony_bridge.yaml",
            os.path.expanduser("~/.harmony_bridge.yaml"),
        ]
        for path in config_paths:
            if os.path.exists(path):
                if path.endswith(".json"):
                    with open(path, "r") as f:
                        return json.load(f)
                elif path.endswith(".yaml"):
                    import yaml
                    with open(path, "r") as f:
                        return yaml.safe_load(f)
        return {}

    @classmethod
    def from_dict(cls, config_dict):
        """Create config from a dictionary (e.g., from harmony_login_screen)."""
        return cls(config_dict)

    def get(self, key, default=None):
        return self._config.get(key, default)

    @property
    def harmony_link(self):
        return {
            "ws_endpoint": self.get("HARMONY_WS_URL", "ws://127.0.0.1:28080"),
            "entity_id": self.get("HARMONY_ENTITY_ID", "monika"),
        }

    @property
    def tcp_server(self):
        return {
            "host": "127.0.0.1",
            "port": 12346,
        }

    @property
    def features(self):
        return {
            "tts": bool(self.get("HARMONY_USE_TTS", True)),
            "stt": bool(self.get("HARMONY_USE_STT", True)),
            "emotions": bool(self.get("HARMONY_USE_EMOTIONS", True)),
            "actions": bool(self.get("HARMONY_USE_ACTIONS", True)),
            "action_mode": self.get("HARMONY_ACTION_MODE", "auto"),
        }
```

### 10.5 Startup Flow Diagram

```mermaid
flowchart TD
    A[User runs run_harmony_bridge.bat] --> B[Python starts harmony_bridge module]
    B --> C[Import harmony_login_screen]
    C --> D{config.json exists?}
    D -->|Yes| E[Load existing settings into GUI]
    D -->|No| F[Set defaults in GUI]
    E --> G[Show DDLC-themed tkinter GUI]
    F --> G
    G --> H{User clicks Start?}
    H -->|Yes| I[Read GUI values]
    H -->|Closes window| J[SystemExit]
    I --> K[Merge with existing config.json]
    K --> L[Save config.json]
    L --> M[Close GUI window]
    M --> N[Continue __main__.py execution]
    N --> O[Create BridgeConfig from CONFIG dict]
    O --> P[Launch DDLC if configured]
    P --> Q[Start bridge: connect to Harmony Link + open TCP server]
    Q --> R[Bridge running]
```

---

## Files to Create/Modify

| File | Action | Purpose |
|------|--------|---------|
| `scripts/harmony_login_screen.py` | Create | DDLC-themed config GUI for Harmony Link bridge |
| `harmony_bridge/__main__.py` | Modify | Import from harmony_login_screen, full startup logic |
| `harmony_bridge/config.py` | Modify | BridgeConfig with from_dict and file fallback |
| `run_harmony_bridge.bat` | Create | Windows launch script |
| `run_harmony_bridge.sh` | Create | Linux/Mac launch script |

## Config Keys Added to `config.json`

| Key | Type | Default | Description |
|-----|------|---------|-------------|
| `HARMONY_WS_URL` | string | `ws://127.0.0.1:28080` | Harmony Link WebSocket endpoint |
| `HARMONY_ENTITY_ID` | string | `monika` | Entity ID for Harmony Link |
| `HARMONY_USE_TTS` | int | `1` | Enable TTS via Harmony Link |
| `HARMONY_USE_STT` | int | `1` | Enable STT via Harmony Link |
| `HARMONY_USE_EMOTIONS` | int | `1` | Enable emotion mapping |
| `HARMONY_USE_ACTIONS` | int | `1` | Enable action classification |
| `HARMONY_ACTION_MODE` | string | `auto` | Action mode: auto/rag/regex |
| `HARMONY_LAUNCH_GAME` | int | `0` | Auto-launch DDLC on bridge start |
| `GAME_PATH` | string | — | Shared: DDLC installation path |

**Note:** All Harmony Link keys use the `HARMONY_` prefix to avoid collisions with existing keys (`USE_TTS`, `USE_ACTIONS`, etc.). The existing `GAME_PATH` key is shared between both backends.

## Codebase Mapping Documents Consulted

- [`scripts/login_screen.py`](../../scripts/login_screen.py) — Original tkinter login screen (full file analyzed)
- [`main.py:15`](../../main.py:15) — CONFIG import pattern
- [`main.py:26-39`](../../main.py:26) — Config key usage
- [`run.bat`](../../run.bat) — Original launch script
- [`startup.bat`](../../startup.bat) — First-time setup script

## Progress Checklist

- [ ] Create `scripts/harmony_login_screen.py` with DDLC-themed GUI
- [ ] Update `harmony_bridge/__main__.py` with GUI integration
- [ ] Update `harmony_bridge/config.py` with BridgeConfig class
- [ ] Create `run_harmony_bridge.bat` launch script
- [ ] Create `run_harmony_bridge.sh` launch script
- [ ] Test: GUI opens with DDLC theme and background image
- [ ] Test: GUI loads existing config.json values
- [ ] Test: GUI saves Harmony Link keys to config.json
- [ ] Test: GUI preserves existing non-Harmony keys in config.json
- [ ] Test: Bridge starts after GUI closes
- [ ] Test: Bridge works without GUI (headless mode via config.json)
- [ ] Test: Game launches automatically if configured
- [ ] Test: Window close exits cleanly (SystemExit)
