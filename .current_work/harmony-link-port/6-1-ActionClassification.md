# Phase 6: Action Classification (Dual-Mode: RAG + Regex)

## Objective

Implement a dual-mode action classifier that detects user intents (greetings, goodbye, change clothes, etc.) using either Harmony Link's RAG module (primary) or local regex/keyword matching (fallback). The mode is user-configurable and the system gracefully degrades when RAG is unavailable.

## Background

### Original System
The original MonikA.I backend uses a zero-shot NLI classifier (`tasksource/deberta-small-long-nli`) to classify user messages into 9 action categories defined in [`actions.yml`](../../actions.yml). This requires:
- PyTorch + CUDA
- ~500MB model download
- GPU memory for inference

### Bridge Approach: Dual-Mode Classification
The bridge supports two classification strategies:

1. **RAG Mode (Primary)** — Delegates action classification to Harmony Link's RAG module via WebSocket events. The RAG module uses vector embeddings (chromem-go) to semantically match user text against registered action examples. This provides context-aware, fuzzy matching that handles paraphrases and natural language variations.

2. **Regex Mode (Fallback)** — Local regex/keyword matching for when RAG is unavailable, not configured, or when the user explicitly prefers it. Zero dependencies, instant classification, good enough for simple keyword-friendly categories.

3. **Auto Mode (Default)** — Attempts RAG first, transparently falls back to regex if RAG is unavailable or times out.

### Why RAG First?
- **Semantic understanding**: "I'd like to see you in something different" → `change_clothes` (regex would miss this)
- **Context-aware**: "Let's go somewhere nice" → `go_somewhere` (handles natural phrasing)
- **Extensible**: New actions can be added with examples, no regex patterns to maintain
- **Consistent with HL architecture**: Uses the same RAG infrastructure as the movement module

## Investigation Findings: Harmony Link RAG Module

### RAG Event Types (from `events/events.go`)
```go
EVENT_TYPE_RAG_SYNC_ACTIONS     = "RAG_SYNC_ACTIONS"
EVENT_TYPE_RAG_MATCH_ACTIONS    = "RAG_MATCH_ACTIONS"
EVENT_TYPE_RAG_SYNC_ANIMATIONS  = "RAG_SYNC_ANIMATIONS"
EVENT_TYPE_RAG_MATCH_ANIMATIONS = "RAG_MATCH_ANIMATIONS"
```

### RAG Data Structures (from `modules/rag/base.go`)

**ActionSyncEntry** — Sent by the bridge to register actions:
```go
type ActionSyncEntry struct {
    Name        string
    Description string
    Examples    []string
}
```

**QueryTextResultSet** — Returned by RAG matching:
```go
type QueryTextResultSet struct {
    Query   string
    Results []QueryTextResultElement
}

type QueryTextResultElement struct {
    EntryName  string    // Action name (e.g., "greetings")
    Content    string    // Matched example text
    Embedding  []float32 // Vector embedding
    Similarity float32   // Cosine similarity score (0.0-1.0)
}
```

### How RAG Action Sync Works (from `modules/rag.go:558-581`)
1. Bridge sends `RAG_SYNC_ACTIONS` event with `ActionSyncEntry` array payload
2. HL event processor routes to RAG module
3. `RAGModule.SyncActions()` embeds each action's examples into the "cached-actions" vector collection
4. Each example gets metadata: `archetype=movementAction`, `category=example`, `name=<action_name>`

### How RAG Action Matching Works (from `modules/rag.go:582-643`)
1. Bridge sends `RAG_MATCH_ACTIONS` event with user text
2. `RAGModule.FindSimilarMovementActionsInString()` queries the vector store
3. Results are grouped by action name, keeping the best similarity per action
4. Results are sorted by descending similarity
5. Movement module validates results against `ExecutionThreshold` (configurable)

### RAG Capability Detection (from `eventserver/eventprocessor.go:453-465`)
- `FETCH_CONFIGURED_ENTITIES` returns `EntityInfo` with `ConfiguredProviders`
- `ConfiguredProviders.RAG` is non-empty when RAG is configured for the entity
- `ModuleRegistry.RAG` is nil when RAG module is not initialized
- The bridge can detect RAG availability by checking the `rag` field in entity info

### Prerequisite: HL Event Handlers for RAG Events
> ⚠️ **Important**: The `RAG_SYNC_ACTIONS` and `RAG_MATCH_ACTIONS` event types are defined in HL's events module but **do not yet have event handlers** in the event processor. The RAG module has the functions (`SyncActions`, `FindSimilarMovementActionsInString`) but they are called directly by the movement module, not via events.
>
> **HL needs to add handlers** in the event processor that:
> 1. Accept `RAG_SYNC_ACTIONS` → call `RAGModule.SyncActions()`
> 2. Accept `RAG_MATCH_ACTIONS` → call `RAGModule.FindSimilarMovementActionsInString()` → return `QueryTextResultSet`
>
> This is a straightforward addition since the RAG module functions already exist. The `debugMode = true` flag on the RAG module indicates external event support is intended.
>
> Until HL adds these handlers, the bridge will fall back to regex mode automatically.

### Validated Action Categories

From [`actions.yml`](../../actions.yml) and [`monikai_actions.rpy`](../../game/Submods/AI_submod/monikai_actions.rpy):

| Action | Keywords | RenPy Label | RAG Examples |
|--------|----------|-------------|--------------|
| `greetings` | hello, hi, hey, good morning | `monikai_greetings` | "Hello!", "Hey there", "Good morning!", "Hi Monika" |
| `goodbye` | goodbye, bye, see you, leaving | `monikai_goodbye` | "Goodbye!", "See you later", "I have to go now" |
| `go_somewhere` | go somewhere, lets go, change location | `monikai_go_somewhere` | "Let's go somewhere", "Change the scenery", "Take me somewhere nice" |
| `change_clothes` | change clothes, wear something, outfit | `monikai_change_clothes` | "Change your outfit", "Wear something different", "Try on a new dress" |
| `change_weather` | change weather, make it rain, sunny | `monikai_change_weather` | "Make it rain", "Change the weather to sunny", "Let it snow" |
| `be_right_back` | brb, be right back, hold on | `monikai_brb` | "BRB", "Hold on a second", "I'll be right back" |
| `ask_kiss` | kiss, can I kiss, give me a kiss | `monikai_ask_kiss` | "Can I kiss you?", "Give me a kiss", "I want to kiss you" |
| `compliment` | you are beautiful, I love you | `monikai_compliment` | "You're beautiful", "I love you", "You're amazing" |
| `play_game` | play game, lets play, chess | `monikai_play_actions` | "Let's play a game", "Want to play chess?", "Let's play something" |
| `normal_chat` | (default fallback) | `monikai_normal_chat` | — |

## Detailed Implementation Steps

### 6.1 Action Classifier — Dual-Mode Architecture

Create `harmony_bridge/action_classifier.py`:

```python
"""
Action Classifier - Dual-mode intent detection.
Supports RAG-based classification via Harmony Link and regex fallback.
"""
import asyncio
import json
import logging
import re
import time
from enum import Enum
from typing import List, Optional, Tuple

import yaml
import os

logger = logging.getLogger(__name__)


class ActionClassificationMode(str, Enum):
    """Action classification mode."""
    RAG = "rag"          # Use RAG only, fail if unavailable
    REGEX = "regex"      # Use regex only, never contact RAG
    AUTO = "auto"        # Try RAG first, fall back to regex


class RAGActionSyncEntry:
    """Represents an action to register with HL RAG module.
    Matches HL's ActionSyncEntry structure.
    """
    def __init__(self, name: str, description: str, examples: List[str]):
        self.name = name
        self.description = description
        self.examples = examples

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "examples": self.examples,
        }


class RAGMatchResult:
    """Result from RAG action matching.
    Matches HL's QueryTextResultSet structure.
    """
    def __init__(self, action_name: str, similarity: float, content: str = ""):
        self.action_name = action_name
        self.similarity = similarity
        self.content = content

    @classmethod
    def from_dict(cls, data: dict) -> "RAGMatchResult":
        return cls(
            action_name=data.get("entry_name", ""),
            similarity=data.get("similarity", 0.0),
            content=data.get("content", ""),
        )


class ActionClassifier:
    """Classifies user messages into action categories.
    
    Supports dual-mode operation:
    - RAG: Semantic matching via Harmony Link's vector store
    - Regex: Local pattern matching
    - Auto: RAG with regex fallback
    """
    
    # Default regex patterns for each action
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

    # Action definitions with examples for RAG sync
    # These provide semantic examples that the RAG module embeds for matching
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
        """
        Initialize the action classifier.
        
        Args:
            config: BridgeConfig instance
            event_sender: Callable that sends events to HL and returns responses.
                         Signature: async sender(event_type, payload) -> response_dict
        """
        self.enabled = config.action.get("enabled", True)
        self._mode = ActionClassificationMode(
            config.action.get("mode", "auto")
        )
        self._rag_timeout = config.action.get("rag_timeout", 5.0)
        self._rag_confidence_threshold = config.action.get(
            "rag_confidence_threshold", 0.5
        )
        self._event_sender = event_sender
        
        # RAG state
        self._rag_available = False
        self._rag_synced = False
        
        # Regex patterns
        self._patterns = {}
        self._compile_patterns()
        
        # Try to load additional patterns from actions.yml
        actions_file = config.action.get("actions_file", "actions.yml")
        self._load_actions_file(actions_file)
        
        logger.info(
            "ActionClassifier initialized: mode=%s, rag_threshold=%.2f",
            self._mode.value, self._rag_confidence_threshold
        )
    
    @property
    def mode(self) -> ActionClassificationMode:
        """Current classification mode."""
        return self._mode
    
    @property
    def rag_available(self) -> bool:
        """Whether RAG is currently available."""
        return self._rag_available and self._rag_synced
    
    def set_rag_available(self, available: bool):
        """Update RAG availability status.
        Called after FETCH_CONFIGURED_ENTITIES response.
        """
        self._rag_available = available
        if not available:
            self._rag_synced = False
            logger.info("RAG marked as unavailable")
    
    def set_event_sender(self, sender):
        """Set or update the event sender callable."""
        self._event_sender = sender
    
    # ── RAG Operations ──────────────────────────────────────────────
    
    async def sync_actions_to_rag(self) -> bool:
        """
        Register all action definitions with HL's RAG module.
        Sends RAG_SYNC_ACTIONS event with action entries.
        
        Returns:
            True if sync succeeded, False otherwise
        """
        if not self._event_sender:
            logger.warning("Cannot sync actions: no event sender")
            return False
        
        # Build action entries from definitions
        entries = []
        for action_name, definition in self.DEFAULT_ACTION_DEFINITIONS.items():
            entries.append({
                "name": action_name,
                "description": definition["description"],
                "examples": definition["examples"],
            })
        
        # Also add any additional actions from actions.yml
        # (loaded into self._patterns but not in DEFAULT_ACTION_DEFINITIONS)
        
        payload = json.dumps({"actions": entries})
        
        try:
            response = await asyncio.wait_for(
                self._event_sender("RAG_SYNC_ACTIONS", payload),
                timeout=self._rag_timeout
            )
            
            if response and response.get("status") == "SUCCESS":
                self._rag_synced = True
                logger.info(
                    "Successfully synced %d actions to RAG module",
                    len(entries)
                )
                return True
            else:
                logger.warning(
                    "RAG sync returned non-success: %s",
                    response.get("status", "unknown")
                )
                return False
                
        except asyncio.TimeoutError:
            logger.warning("RAG_SYNC_ACTIONS timed out after %.1fs", self._rag_timeout)
            return False
        except Exception as e:
            logger.warning("RAG_SYNC_ACTIONS failed: %s", e)
            return False
    
    async def _classify_rag(self, text: str) -> Optional[str]:
        """
        Classify text using RAG via HL event.
        
        Returns:
            Action name string, or None if RAG classification failed
        """
        if not self._event_sender:
            return None
        
        if not self.rag_available:
            return None
        
        payload = json.dumps({"text": text})
        
        try:
            response = await asyncio.wait_for(
                self._event_sender("RAG_MATCH_ACTIONS", payload),
                timeout=self._rag_timeout
            )
            
            if not response or response.get("status") != "SUCCESS":
                return None
            
            # Parse QueryTextResultSet from response
            result_data = response.get("payload", {})
            results = result_data.get("results", [])
            
            if not results:
                return None
            
            # Use the best match (results are sorted by similarity desc)
            best = results[0]
            best_action = best.get("entry_name", "")
            best_similarity = best.get("similarity", 0.0)
            
            if best_similarity < self._rag_confidence_threshold:
                logger.debug(
                    "RAG best match below threshold: %s (%.3f < %.3f)",
                    best_action, best_similarity, self._rag_confidence_threshold
                )
                return None
            
            logger.info(
                "RAG classified: %s (confidence: %.3f) for: %s",
                best_action, best_similarity, text[:50]
            )
            return best_action
            
        except asyncio.TimeoutError:
            logger.warning(
                "RAG_MATCH_ACTIONS timed out after %.1fs",
                self._rag_timeout
            )
            return None
        except Exception as e:
            logger.warning("RAG_MATCH_ACTIONS failed: %s", e)
            return None
    
    # ── Regex Operations ────────────────────────────────────────────
    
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
                # Convert keywords to regex patterns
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
        """
        Classify text using regex patterns.
        
        Returns:
            Action name string (always returns a valid action, defaults to normal_chat)
        """
        if not text:
            return "normal_chat"
        
        text_lower = text.lower().strip()
        
        # Score each action by number of pattern matches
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
            logger.info(
                "Regex classified: %s (score: %d) for: %s",
                best_action, best_score, text[:50]
            )
        
        return best_action
    
    # ── Main Classification Entry Point ─────────────────────────────
    
    async def classify(self, text: str) -> str:
        """
        Classify user text into an action category.
        
        Uses the configured mode:
        - RAG: Only uses RAG, returns normal_chat if unavailable
        - REGEX: Only uses regex patterns
        - AUTO: Tries RAG first, falls back to regex
        
        Args:
            text: User message text
            
        Returns:
            Action name string (e.g., "normal_chat", "greetings", "goodbye")
        """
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
            # RAG failed or below threshold — fall through to regex
            logger.debug("RAG classification failed or below threshold, falling back to regex")
        
        return self._classify_regex(text)
    
    # ── Synchronous Wrapper for Non-Async Contexts ──────────────────
    
    def classify_sync(self, text: str) -> str:
        """
        Synchronous classification using regex only.
        Use this when async context is not available.
        For full dual-mode, use the async classify() method.
        """
        if not self.enabled or not text:
            return "normal_chat"
        return self._classify_regex(text)
```

### 6.2 RAG Event Integration

The action classifier integrates with the WebSocket client via the event sender pattern. The bridge orchestrator wires them together:

```python
# In harmony_bridge/bridge.py — bridge orchestrator

async def _setup_action_classifier(self):
    """Initialize action classification with RAG capability detection."""
    classifier = self.action_classifier
    
    # Step 1: Check if RAG is available for this entity
    try:
        entities = await self.hl_client.send_event(
            "FETCH_CONFIGURED_ENTITIES", "{}"
        )
        if entities:
            entity_list = json.loads(entities)
            for entity in entity_list:
                if entity.get("id") == self.config.harmony_link.get("entity_id"):
                    providers = entity.get("configured_providers", {})
                    rag_provider = providers.get("rag", "")
                    classifier.set_rag_available(bool(rag_provider))
                    logger.info(
                        "RAG provider for entity: %s",
                        rag_provider or "not configured"
                    )
                    break
    except Exception as e:
        logger.warning("Failed to check RAG availability: %s", e)
    
    # Step 2: If RAG is available and mode allows it, sync actions
    if classifier.rag_available and classifier.mode != ActionClassificationMode.REGEX:
        classifier.set_event_sender(self.hl_client.send_event)
        sync_ok = await classifier.sync_actions_to_rag()
        if not sync_ok:
            logger.warning(
                "RAG action sync failed — will use regex fallback"
            )
```

### 6.3 RAG Event Payload Formats

#### RAG_SYNC_ACTIONS (Bridge → HL)

```json
{
    "event_id": "uuid-string",
    "event_type": "RAG_SYNC_ACTIONS",
    "status": "NEW",
    "payload": {
        "actions": [
            {
                "name": "greetings",
                "description": "User greets Monika or starts a conversation",
                "examples": [
                    "Hello!",
                    "Hey there!",
                    "Hi Monika!",
                    "Good morning!"
                ]
            },
            {
                "name": "goodbye",
                "description": "User says goodbye or indicates they are leaving",
                "examples": [
                    "Goodbye!",
                    "See you later!",
                    "I have to go now"
                ]
            }
        ]
    }
}
```

#### RAG_MATCH_ACTIONS (Bridge → HL)

```json
{
    "event_id": "uuid-string",
    "event_type": "RAG_MATCH_ACTIONS",
    "status": "NEW",
    "payload": {
        "text": "Hey Monika, how's it going?"
    }
}
```

#### RAG_MATCH_ACTIONS Response (HL → Bridge)

```json
{
    "event_id": "uuid-string",
    "event_type": "RAG_MATCH_ACTIONS",
    "status": "SUCCESS",
    "payload": {
        "query": "Hey Monika, how's it going?",
        "results": [
            {
                "entry_name": "greetings",
                "content": "Hey Monika, how are you?",
                "similarity": 0.89
            },
            {
                "entry_name": "compliment",
                "content": "You're so cute",
                "similarity": 0.31
            }
        ]
    }
}
```

### 6.4 Classification Flow Diagram

```mermaid
flowchart TD
    A[User sends message] --> B{Action classification enabled?}
    B -->|No| C[Return normal_chat]
    B -->|Yes| D{Classification mode?}
    
    D -->|regex| E[Regex pattern matching]
    E --> F[Return matched action]
    
    D -->|rag| G{RAG available?}
    G -->|No| H[Return normal_chat]
    G -->|Yes| I[Send RAG_MATCH_ACTIONS]
    I --> J{Response received?}
    J -->|Timeout/Error| K[Return normal_chat]
    J -->|Success| L{Similarity >= threshold?}
    L -->|No| M[Return normal_chat]
    L -->|Yes| N[Return matched action]
    
    D -->|auto| O{RAG available + synced?}
    O -->|No| E
    O -->|Yes| P[Send RAG_MATCH_ACTIONS]
    P --> Q{RAG returned valid match?}
    Q -->|Yes| N
    Q -->|No| E
```

### 6.5 Startup Sequence with RAG

```mermaid
sequenceDiagram
    participant B as Bridge
    participant HL as Harmony Link
    participant RAG as RAG Module
    
    B->>HL: FETCH_CONFIGURED_ENTITIES
    HL-->>B: EntityInfo with configured_providers.rag
    
    alt RAG provider is configured
        B->>B: set_rag_available = true
        B->>HL: RAG_SYNC_ACTIONS with all action definitions
        HL->>RAG: SyncActions - embed examples into vector store
        RAG-->>HL: Success
        HL-->>B: RAG_SYNC_ACTIONS SUCCESS
        B->>B: _rag_synced = true
    else RAG not configured
        B->>B: set_rag_available = false
        Note over B: Will use regex classification
    end
    
    Note over B: Ready to classify messages
    
    loop For each user message
        B->>HL: RAG_MATCH_ACTIONS with user text
        HL->>RAG: FindSimilarMovementActionsInString
        RAG-->>HL: QueryTextResultSet sorted by similarity
        HL-->>B: Matched actions with confidence scores
        B->>B: Select best match above threshold
    end
```

## Configuration Options

### New Configuration Section for Action Classification

Add to `config/harmony_bridge.yaml`:

```yaml
action:
  # Enable action classification
  enabled: true
  
  # Classification mode:
  #   "auto"  - Try RAG first, fall back to regex (default)
  #   "rag"   - Use RAG only, return normal_chat if unavailable
  #   "regex" - Use regex patterns only, never contact RAG
  mode: "auto"
  
  # Path to actions config (reuse existing)
  actions_file: "actions.yml"
  
  # RAG-specific settings (only used when mode is "auto" or "rag")
  rag:
    # Timeout in seconds for RAG requests
    timeout: 5.0
    # Minimum similarity score (0.0-1.0) to accept a RAG match
    # Higher values = stricter matching, lower values = more permissive
    confidence_threshold: 0.5
    # Whether to re-sync actions on reconnection
    resync_on_reconnect: true
```

### Config Access Updates

In `harmony_bridge/config.py`, update the `action` property:

```python
@property
def action(self):
    return self._raw.get("action", {})

# Convenience accessors for nested RAG config
@property
def action_rag_timeout(self):
    action = self._raw.get("action", {})
    rag = action.get("rag", {})
    return rag.get("timeout", 5.0)

@property
def action_rag_confidence_threshold(self):
    action = self._raw.get("action", {})
    rag = action.get("rag", {})
    return rag.get("confidence_threshold", 0.5)
```

## Files to Create/Modify

| File | Action | Purpose |
|------|--------|---------|
| `harmony_bridge/action_classifier.py` | Create | Dual-mode action classifier with RAG + regex |
| `config/harmony_bridge.yaml` | Modify | Add `mode` and `rag` sub-config to action section |
| `harmony_bridge/config.py` | Modify | Add RAG config accessors |
| `harmony_bridge/bridge.py` | Modify | Wire up RAG capability detection and action sync |

## Codebase Mapping Documents Consulted

- [`actions.yml`](../../actions.yml) — Original action keyword definitions
- [`main.py:52-68`](../../main.py:52) — Original NLI classifier initialization
- [`main.py:345-353`](../../main.py:345) — Original `send_answer()` action classification
- [`monikai_actions.rpy`](../../game/Submods/AI_submod/monikai_actions.rpy) — RenPy action label handlers
- [`monikai_chat.rpy:579-601`](../../game/Submods/AI_submod/monikai_chat.rpy:579) — RenPy action dispatch logic
- HL `events/events.go` — RAG event type constants and payload structures
- HL `modules/rag/base.go` — `ActionSyncEntry`, `QueryTextResultSet`, `MovementService` interface
- HL `modules/rag.go:558-643` — `SyncActions()` and `FindSimilarMovementActionsInString()` implementations
- HL `modules/movement.go:340-420` — Movement module event handling for action registration
- HL `modules/movement.go:450-500` — Action validation with similarity threshold
- HL `modules/registry.go` — `ModuleRegistry` with RAG module reference
- HL `eventserver/eventprocessor.go:440-465` — `FETCH_CONFIGURED_ENTITIES` handler with RAG provider info

## Harmony Link Prerequisites

> The following changes are needed in Harmony Link to support RAG-based action classification from external plugins/bridges:

1. **Add RAG event handlers** in `eventserver/eventprocessor.go`:
   - `RAG_SYNC_ACTIONS` → call `RAGModule.SyncActions()`
   - `RAG_MATCH_ACTIONS` → call `RAGModule.FindSimilarMovementActionsInString()` → return `QueryTextResultSet`

2. **Payload format agreement**:
   - `RAG_SYNC_ACTIONS` payload: `{"actions": [{"name": "...", "description": "...", "examples": ["..."]}]}`
   - `RAG_MATCH_ACTIONS` payload: `{"text": "user message"}`
   - `RAG_MATCH_ACTIONS` response: `QueryTextResultSet` JSON

These are straightforward additions since the RAG module already has all the necessary functions. The bridge is designed to gracefully fall back to regex mode when these handlers are not available.

## Progress Checklist

- [ ] Implement `ActionClassifier` class with dual-mode support
- [ ] Define `ActionClassificationMode` enum (rag, regex, auto)
- [ ] Implement regex pattern matching (from original plan)
- [ ] Define RAG action definitions with rich examples
- [ ] Implement `sync_actions_to_rag()` for startup registration
- [ ] Implement `_classify_rag()` for RAG-based matching
- [ ] Implement `_classify_regex()` for fallback matching
- [ ] Implement `classify()` with mode-based dispatch
- [ ] Add RAG capability detection via `FETCH_CONFIGURED_ENTITIES`
- [ ] Add configuration options: mode, rag_timeout, confidence_threshold
- [ ] Load supplementary patterns from `actions.yml`
- [ ] Handle edge cases: empty text, unknown actions, RAG timeout
- [ ] Default to `normal_chat` when no pattern matches
- [ ] Test: Known keywords correctly classified via regex
- [ ] Test: Ambiguous text defaults to normal_chat
- [ ] Test: RAG classification with mock responses
- [ ] Test: Graceful fallback from RAG to regex
