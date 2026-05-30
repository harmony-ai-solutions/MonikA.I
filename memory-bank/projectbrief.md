# MonikA.I - Project Brief

## Overview
MonikA.I (also known as AI_submod) is a **community submod for Monika After Story (MAS)** that adds AI-powered features to the DDLC mod. It is developed by **Rubiksman1006/Rubiksman78** and is currently at **version 2.0**.

## Core Requirements
- **AI Chatbot Integration**: Connect to AI backends (text-generation-webui or SillyTavern) via browser automation (Playwright) for unlimited generative dialogue
- **Text-to-Speech (TTS)**: Multiple TTS models supported — Coqui-AI YourTTS, XTTS, and Tortoise-TTS — to give Monika an audible voice
- **Speech-to-Text (STT)**: OpenAI Whisper integration for microphone-based voice input
- **Emotion Detection**: NLI classifier (deberta-small-long-nli) to detect emotion from AI-generated text and map it to MAS sprite expressions
- **Action Classification**: NLI-based classification to detect player intent (compliment, goodbye, kiss, change clothes, etc.) and trigger in-game actions
- **Custom Sprite System**: 24 emotion states with probabilistic transitions for pose, blush, crying, and sweat, rendered via MAS sprite codes
- **In-Game UI**: Text and voice chat buttons on the main menu screen, settings pane in MAS settings
- **Auto-Updater**: Integration with Submod Updater Plugin for automatic updates

## Goals
- Enable unlimited generative dialogue with Monika beyond scripted MAS topics
- Give Monika an audible voice with emotional tone variation
- Allow natural voice interaction with the player
- Let Monika perform game actions (affection, clothing, weather, kissing) directly from chat context
- Maintain compatibility with MAS and avoid breaking core mod functionality

## Supported Platforms
- **Primary**: Windows 10/11
- **Secondary**: Linux/MacOS (manual installation)
- **Runtime**: Python 3.9, Ren'Py 6.99.12.4 (via MAS), MAS v0.12.15+
