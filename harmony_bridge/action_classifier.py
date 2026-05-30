"""
Action Classifier - Dual-mode intent detection.
Supports RAG-based classification via Harmony Link and regex fallback.
"""
import asyncio
import json
import logging
import os
import re
from enum import Enum
from typing import List, Optional

import yaml

logger = logging.getLogger(__name__)


class ActionClassificationMode(str, Enum):
    """Action classification mode."""
    RAG = "rag"
    REGEX = "regex"
    AUTO = "auto"


class ActionClassifier:
    """Classifies user messages into action categories.
    
    Supports dual-mode operation:
    - RAG: Semantic matching via Harmony Link's vector store
    - Regex: Local pattern matching
    - Auto: RAG with regex fallback
    """
    
    DEFAULT_PATTERNS = {
        "greetings": [
            r"\b(hello|hi|hey|howdy|greetings|good morning|good afternoon|good evening|yo|sup|whats up)\b",
        ],
        "goodbye": [
            r"\b(goodbye|bye|see you|farewell|take care|gotta go|i('m| am) leaving|good night|see ya)\b",
        ],
        "go_somewhere": [
            r"\b(go somewhere|let('s| us) go|take me|change (location|place|scenery)|let('s| us) (go|move|travel))\b",
        ],
        "change_clothes": [
            r"\b(change clothes|wear something|different outfit|change (your|ur) (dress|outfit|clothes)|put on)\b",
        ],
        "change_weather": [
            r"\b(change weather|make it (rain|sunny|snow|cloudy|storm)|weather|rain|snow)\b",
        ],
        "be_right_back": [
            r"\b(brb|be right back|hold on|wait here|i('ll| will) (be|brb) back|give me (a |one )?(sec|second|minute|moment))\b",
        ],
        "ask_kiss": [
            r"\b(kiss|can i kiss|give me a kiss|let('s| us) kiss|i want to kiss|smooch)\b",
        ],
        "compliment": [
            r"\b(you('re| are) (beautiful|amazing|wonderful|gorgeous|pretty|cute|lovely|perfect)|i love you|you('re| are) the best|my love)\b",
        ],
        "play_game": [
            r"\b(play (a |any )?game|let('s| us) play|chess|poker|cards|tic tac|rock paper|hangman)\b",
        ],
    }
    
    DEFAULT_ACTION_DEFINITIONS = {
        "greetings": {
            "description": "User greets Monika or starts a conversation",
            "examples": [
                "Hello!", "Hey there!", "Hi Monika!", "Good morning!",
                "Good afternoon!", "Good evening!", "Howdy!", "Yo!",
                "What's up?", "Greetings!", "Hey Monika, how are you?",
                "Hi there!", "Hello Monika!", "Hey, it's me again",
            ],
        },
        "goodbye": {
            "description": "User says goodbye or indicates they are leaving",
            "examples": [
                "Goodbye!", "See you later!", "I have to go now",
                "Bye Monika!", "Take care!", "Good night!",
                "I'm leaving now", "See ya!", "Farewell!",
                "Gotta go!", "Until next time", "I'll see you tomorrow",
            ],
        },
        "go_somewhere": {
            "description": "User wants to change location or go somewhere together",
            "examples": [
                "Let's go somewhere", "Change the scenery",
                "Take me somewhere nice", "Let's go to the park",
                "I want to go somewhere else", "Can we change locations?",
                "Let's move somewhere", "Let's travel somewhere",
                "I want to see a different place",
            ],
        },
        "change_clothes": {
            "description": "User wants Monika to change her outfit or clothes",
            "examples": [
                "Change your outfit", "Wear something different",
                "Try on a new dress", "Put on something else",
                "I want to see you in different clothes",
                "Change your clothes", "Wear something nice",
                "Can you change what you're wearing?",
            ],
        },
        "change_weather": {
            "description": "User wants to change the weather in the scene",
            "examples": [
                "Make it rain", "Change the weather to sunny",
                "Let it snow", "I want it to be cloudy",
                "Can you make it storm?", "Change to clear weather",
                "Make it a rainy day", "I'd prefer sunny weather",
            ],
        },
        "be_right_back": {
            "description": "User indicates they will be away briefly",
            "examples": [
                "BRB", "Hold on a second", "I'll be right back",
                "Give me a moment", "Wait here", "Be right back",
                "Give me a sec", "One moment please",
                "I need a minute", "Just a second",
            ],
        },
        "ask_kiss": {
            "description": "User wants to kiss Monika or asks for a kiss",
            "examples": [
                "Can I kiss you?", "Give me a kiss",
                "I want to kiss you", "Let's kiss",
                "Kiss me", "Can we kiss?",
                "I'd like a kiss", "Smooch!",
            ],
        },
        "compliment": {
            "description": "User compliments Monika or expresses affection",
            "examples": [
                "You're beautiful", "I love you", "You're amazing",
                "You're the best", "You're gorgeous", "You're so pretty",
                "You're wonderful", "You're perfect", "My love",
                "You're so cute", "I adore you", "You're lovely",
            ],
        },
        "play_game": {
            "description": "User wants to play a game with Monika",
            "examples": [
                "Let's play a game", "Want to play chess?",
                "Let's play something", "Do you want to play poker?",
                "How about a game of cards?", "Let's play tic tac toe",
                "Want to play hangman?", "Let's play rock paper scissors",
                "I want to play a game with you",
            ],
        },
    }
    
    def __init__(self, config, event_sender=None):
        self.enabled = config.action.get("enabled", True)
        self._mode = ActionClassificationMode(
            config.action.get("mode", "auto")
        )
        rag_config = config.action.get("rag", {})
        self._rag_timeout = rag_config.get("timeout", 5.0)
        self._rag_confidence_threshold = rag_config.get("confidence_threshold", 0.5)
        self._resync_on_reconnect = rag_config.get("resync_on_reconnect", True)
        self._event_sender = event_sender
        
        self._rag_available = False
        self._rag_synced = False
        
        self._patterns = {}
        self._compile_patterns()
        
        # Resolve actions_file path relative to project root
        actions_file = config.action.get("actions_file", "actions.yml")
        if not os.path.isabs(actions_file):
            project_root = os.path.dirname(
                os.path.dirname(os.path.abspath(__file__))
            )
            actions_file = os.path.join(project_root, actions_file)
        self._load_actions_file(actions_file)
        
        logger.info(
            "ActionClassifier initialized: mode=%s, rag_threshold=%.2f",
            self._mode.value, self._rag_confidence_threshold
        )
    
    @property
    def mode(self) -> ActionClassificationMode:
        return self._mode
    
    @property
    def rag_available(self) -> bool:
        return self._rag_available and self._rag_synced
    
    def set_rag_available(self, available: bool):
        self._rag_available = available
        if available:
            # RAG is back — auto-resync actions if configured
            if self._resync_on_reconnect and self._event_sender:
                logger.info("RAG re-available, will re-sync on reconnect")
                # The bridge's reconnect callback calls sync_actions_to_rag()
            self._rag_synced = False  # Force re-sync before use
        else:
            self._rag_synced = False
            logger.info("RAG marked as unavailable")
    
    def set_event_sender(self, sender):
        self._event_sender = sender
    
    async def sync_actions_to_rag(self) -> bool:
        """Register all action definitions with HL's RAG module."""
        if not self._event_sender:
            logger.warning("Cannot sync actions: no event sender")
            return False
        
        entries = []
        for action_name, definition in self.DEFAULT_ACTION_DEFINITIONS.items():
            entries.append({
                "name": action_name,
                "description": definition["description"],
                "examples": definition["examples"],
            })
        
        payload = json.dumps({"actions": entries})
        
        try:
            response = await asyncio.wait_for(
                self._event_sender("RAG_SYNC_ACTIONS", payload),
                timeout=self._rag_timeout
            )
            
            if response and response.get("status") == "SUCCESS":
                self._rag_synced = True
                logger.info("Successfully synced %d actions to RAG module", len(entries))
                return True
            else:
                logger.warning("RAG sync returned non-success: %s", response.get("status", "unknown") if response else "no response")
                return False
                
        except asyncio.TimeoutError:
            logger.warning("RAG_SYNC_ACTIONS timed out after %.1fs", self._rag_timeout)
            return False
        except Exception as e:
            logger.warning("RAG_SYNC_ACTIONS failed: %s", e)
            return False
    
    async def _classify_rag(self, text: str) -> Optional[str]:
        """Classify text using RAG via HL event."""
        if not self._event_sender or not self.rag_available:
            return None
        
        payload = json.dumps({"text": text})
        
        try:
            response = await asyncio.wait_for(
                self._event_sender("RAG_MATCH_ACTIONS", payload),
                timeout=self._rag_timeout
            )
            
            if not response or response.get("status") != "SUCCESS":
                return None
            
            result_data = response.get("payload", {})
            results = result_data.get("results", [])
            
            if not results:
                return None
            
            best = results[0]
            best_action = best.get("entry_name", "")
            best_similarity = best.get("similarity", 0.0)
            
            if best_similarity < self._rag_confidence_threshold:
                logger.debug("RAG best match below threshold: %s (%.3f < %.3f)", best_action, best_similarity, self._rag_confidence_threshold)
                return None
            
            logger.info("RAG classified: %s (confidence: %.3f) for: %s", best_action, best_similarity, text[:50])
            return best_action
            
        except asyncio.TimeoutError:
            logger.warning("RAG_MATCH_ACTIONS timed out after %.1fs", self._rag_timeout)
            return None
        except Exception as e:
            logger.warning("RAG_MATCH_ACTIONS failed: %s", e)
            return None
    
    def _compile_patterns(self):
        """Compile all regex patterns."""
        for action, patterns in self.DEFAULT_PATTERNS.items():
            self._patterns[action] = [
                re.compile(p, re.IGNORECASE) for p in patterns
            ]
    
    def _load_actions_file(self, filepath):
        """Load additional action keywords from the existing actions.yml."""
        if not os.path.exists(filepath):
            logger.info("No actions.yml found, using default patterns only")
            return
        
        try:
            with open(filepath, "r") as f:
                actions = yaml.safe_load(f)
            
            for action, keywords in actions.items():
                if not isinstance(keywords, list):
                    continue
                for keyword in keywords:
                    if keyword and isinstance(keyword, str):
                        pattern = re.compile(
                            r"\b" + re.escape(keyword.lower()) + r"\b",
                            re.IGNORECASE
                        )
                        if action not in self._patterns:
                            self._patterns[action] = []
                        self._patterns[action].append(pattern)
            
            logger.info("Loaded additional patterns from %s", filepath)
        except Exception as e:
            logger.warning("Failed to load actions.yml: %s", e)
    
    def _classify_regex(self, text: str) -> str:
        """Classify text using regex patterns. Always returns valid action."""
        if not text:
            return "normal_chat"
        
        text_lower = text.lower().strip()
        
        best_action = "normal_chat"
        best_score = 0
        
        for action, patterns in self._patterns.items():
            score = 0
            for pattern in patterns:
                matches = pattern.findall(text_lower)
                score += len(matches)
            
            if score > best_score:
                best_score = score
                best_action = action
        
        if best_action != "normal_chat":
            logger.info("Regex classified: %s (score: %d) for: %s", best_action, best_score, text[:50])
        
        return best_action
    
    async def classify(self, text: str) -> str:
        """Classify user text into an action category."""
        if not self.enabled or not text:
            return "normal_chat"
        
        if self._mode == ActionClassificationMode.REGEX:
            return self._classify_regex(text)
        
        if self._mode == ActionClassificationMode.RAG:
            result = await self._classify_rag(text)
            return result if result else "normal_chat"
        
        # AUTO mode: try RAG first, fall back to regex
        if self.rag_available:
            result = await self._classify_rag(text)
            if result:
                return result
            logger.debug("RAG classification failed or below threshold, falling back to regex")
        
        return self._classify_regex(text)
    
    def classify_sync(self, text: str) -> str:
        """Synchronous classification using regex only."""
        if not self.enabled or not text:
            return "normal_chat"
        return self._classify_regex(text)
