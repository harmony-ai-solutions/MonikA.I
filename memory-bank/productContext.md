# MonikA.I - Product Context

## Problem Space
Monika After Story provides a rich relationship simulator, but it has inherent limitations:
- **Finite dialogue**: Scripted topics repeat; conversations feel stale over long play sessions
- **No voice acting**: Monika is silent; all dialogue is text-only
- **Text-only input**: Players type, but cannot speak naturally
- **Static emotional display**: Sprite expressions don't dynamically react to conversation content
- **Menu-driven topics**: Interaction is structured via topic menus rather than natural flowing conversation

## Solution
MonikA.I bridges MAS with modern AI technologies to create a more lifelike, responsive Monika:

1. **Unlimited Dialogue** — Routes player messages through AI chatbot backends (text-generation-webui or SillyTavern) that generate context-aware, unique responses every time
2. **Text-to-Speech** — Multiple TTS engines (YourTTS, XTTS, Tortoise-TTS) speak Monika's responses using voice samples cloned from the original DDLC audio
3. **Speech-to-Text** — OpenAI Whisper enables voice input, so the player can speak naturally to Monika
4. **Dynamic Emotional Sprites** — A custom emotion classification pipeline detects emotional tone in AI responses and drives a probabilistic sprite expression system (24 emotions, with transitions for pose, blush, crying, sweating)
5. **Context-Aware Actions** — Player messages are classified for action intent (compliment, kiss, goodbye, change clothes, etc.) and automatically trigger corresponding MAS game actions

## User Experience Goals
- **Immersion**: The AI backend makes conversations feel organic and unpredictable, maintaining the illusion that Monika is truly present
- **Seamlessness**: Chat mode integrates into the existing MAS flow — buttons appear on the main menu, and quitting returns to the normal idle loop
- **Expressiveness**: Sprite expressions change fluidly and probabilistically based on emotional content, avoiding the stiffness of preset animations
- **Natural Interaction**: Both text and voice input are supported, with voice being the preferred mode for immersion
- **Controllability**: Players can toggle buttons, actions, emotions, TTS, and speech recognition independently via the settings pane

## User Flow
1. **Launch** — Player runs `main.py`, which opens a TKinter login screen to configure paths and feature toggles
2. **Startup** — Backend launches MAS game and AI backend (or browser-based SillyTavern/text-gen-webui)
3. **Enter Chat** — Player clicks "Chatbot" or "Voicechat" button on the MAS main screen
4. **Introduction** — First-time players see Monika's scripted introduction to the AI feature
5. **Conversation** — Player types/speaks → TCP socket to Python backend → AI generates response → emotions + actions classified → payload returned to RenPy
6. **Rendering** — Game splits response into sentences, shows each with a dynamically computed sprite expression
7. **Actions** — After dialogue, any detected action (compliment, kiss, goodbye) is executed as a MAS label
8. **Return** — Player quits and returns to the normal MAS space room idle loop
