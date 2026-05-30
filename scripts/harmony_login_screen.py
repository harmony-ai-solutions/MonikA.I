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
try:
    bg_image = tk.PhotoImage(file=r"images\login\login_background.png")
    background_label = tk.Label(root, image=bg_image)
    background_label.place(x=0, y=0, relwidth=1, relheight=1)
except Exception:
    # If background image not found, use solid color
    root.configure(bg=menu_background_pink)

# --- UI Frames ---
hl_frame = tk.LabelFrame(
    root,
    bg=menu_background_pink,
    text="Harmony Link Connection",
    fg='white',
    font=("Helvetica", 16, "bold"),
    bd=5
)
hl_frame.place(anchor="center", relx=.5, rely=0.12)

feat_frame = tk.LabelFrame(
    root,
    bg=menu_background_pink,
    text="Bridge Features",
    fg='white',
    font=("Helvetica", 16, "bold"),
    bd=5
)
feat_frame.place(anchor="center", relx=.5, rely=0.45)

game_frame = tk.LabelFrame(
    root,
    bg=menu_background_pink,
    text="Game Settings",
    fg='white',
    font=("Helvetica", 16, "bold"),
    bd=5
)
game_frame.place(anchor="center", relx=.5, rely=0.75)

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
    use_tts.set("True")
    use_stt.set("True")
    use_emotions.set("True")
    use_actions.set("True")
    action_mode.set("auto")
    launch_game.set("False")
else:
    with open("config.json", "r") as f:
        config = json.load(f)
    harmony_ws_url.set(config.get("HARMONY_WS_URL", "ws://127.0.0.1:28080"))
    harmony_entity_id.set(config.get("HARMONY_ENTITY_ID", "monika"))
    use_tts.set(str(config.get("HARMONY_USE_TTS", True)))
    use_stt.set(str(config.get("HARMONY_USE_STT", True)))
    use_emotions.set(str(config.get("HARMONY_USE_EMOTIONS", True)))
    use_actions.set(str(config.get("HARMONY_USE_ACTIONS", True)))
    action_mode.set(config.get("HARMONY_ACTION_MODE", "auto"))
    launch_game.set(str(config.get("HARMONY_LAUNCH_GAME", False)))
    if "GAME_PATH" in config:
        game_path.set(config["GAME_PATH"])

# --- Module-level globals (initialized by get_input, consumed after mainloop) ---
HARMONY_WS_URL = ""
HARMONY_ENTITY_ID = ""
GAME_PATH = ""
HARMONY_USE_TTS = ""
HARMONY_USE_STT = ""
HARMONY_USE_EMOTIONS = ""
HARMONY_USE_ACTIONS = ""
HARMONY_ACTION_MODE = ""
HARMONY_LAUNCH_GAME = ""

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

try:
    button_background = tk.PhotoImage(file=r"images\login\button_background.png")
    button = tk.Button(root, image=button_background, height=40, width=214, command=get_input, bd=0)
    button.place(relx=0.5, rely=0.92, anchor=tk.CENTER)
except Exception:
    # Fallback button if image not found
    button = tk.Button(root, text="Start Bridge", command=get_input, bg=doki_dark_pink, fg='white', font=("Helvetica", 14, "bold"))
    button.place(relx=0.5, rely=0.92, anchor=tk.CENTER)

def on_closing():
    root.destroy()
    raise SystemExit

root.protocol("WM_DELETE_WINDOW", on_closing)
root.mainloop()

# Convert string values to boolean-like integers (preserving login_screen.py convention)
def _str_to_bool_int(value) -> int:
    """Convert a string representation of a boolean to 0 or 1."""
    return 1 if str(value).lower() in ("true", "1", "yes") else 0

HARMONY_USE_TTS = _str_to_bool_int(HARMONY_USE_TTS)
HARMONY_USE_STT = _str_to_bool_int(HARMONY_USE_STT)
HARMONY_USE_EMOTIONS = _str_to_bool_int(HARMONY_USE_EMOTIONS)
HARMONY_USE_ACTIONS = _str_to_bool_int(HARMONY_USE_ACTIONS)
HARMONY_LAUNCH_GAME = _str_to_bool_int(HARMONY_LAUNCH_GAME)

# Build CONFIG dict -- merge with existing config.json to preserve non-Harmony settings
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
