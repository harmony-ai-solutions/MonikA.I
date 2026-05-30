# Phase 5: Emotion Mapping (Harmony Link Emotional State → 24-Emotion → MAS Sprite Codes)

## Objective

Implement the emotion mapping layer that translates Harmony Link's emotional state output into MonikA.I's 24-emotion system. This preserves the full fidelity of the existing RenPy emotion engine while accepting Harmony Link's emotion vocabulary. The design is intensity-aware from the start, leveraging the enhanced `AI_EXPRESSION_UPDATE` protocol that exposes the full Ekman8 emotion state, intensity values, and Plutchik dyads.

## Plutchik Dyads & Intensity Integration

### Investigation Findings

#### Harmony Link Internal Emotion System

Harmony Link uses a **Plutchik-based Ekman8 emotion model** internally, managed by the `EmotionEngine` struct (`harmony-link-private/emotion/emotion_engine.go:21`):

**8 Ekman Emotions** (defined in `harmony-link-private/emotion/ekman8.go:13`):
- `Joy`, `Sadness`, `Trust`, `Disgust`, `Fear`, `Anger`, `Surprise`, `Anticipation`
- Plus `Neutral` (when no emotion exceeds mild threshold)

**Intensity Scale**: 0.0–10.0 per emotion
- Baseline: 0.1 (all emotions start here)
- Labels: neutral (<1.0), mild (1.0–3.0), moderate (3.1–6.0), intense (6.1–10.0)
- See `IntensityLabel()` at `harmony-link-private/emotion/ekman8.go:128`

**Plutchik Oppositions** (defined in `harmony-link-private/emotion/ekman8.go:52`):
- Joy ↔ Sadness, Trust ↔ Disgust, Fear ↔ Anger, Surprise ↔ Anticipation
- When one emotion increases, its opposite is dampened (50% of delta by default)

**Decay**: Exponential decay toward baseline (τ = 3600s = 1 hour default)

**Crystallization**: Sustained high emotions (≥7.0 for 2+ hours) permanently elevate baselines by 0.5 (capped at 5.0)

**Bitfield Encoding**: All 8 intensities packed into a single `int64` (7 bits each, 0.1 precision) — see `harmony-link-private/emotion/bitfield.go`

#### AI_EXPRESSION_UPDATE Event — Enhanced Protocol

The current event payload is a `CharacterExpression` struct (`harmony-link-private/modules/cognition/base.go:260`):

```json
{
  "emotional_state": "happy",
  "facial_expression": "normal_smile"
}
```

**We have clearance to extend this protocol** to include all available emotion data from Harmony Link's EmotionEngine. The enhanced payload is defined in [5-2-PlutchikProtocol.md](5-2-PlutchikProtocol.md) and includes:

- Full Ekman8 intensity map (all 8 emotions with 0.0–10.0 values)
- Dominant emotion name + intensity
- Active Plutchik dyads (primary and secondary, with combined intensity)
- Intensity label (neutral/mild/moderate/intense)
- Baselines (for long-term emotional state reference)

The dominant emotion is determined by `GetCurrentDominantEmotion()` (`harmony-link-private/emotion/emotion_engine.go:252`) and mapped to a string via `mapEkmanEmotionToEmotionalState()` (`harmony-link-private/modules/cognition/processor.go:336`):

| Internal EkmanEmotion | Event `emotional_state` string |
|-----------------------|-------------------------------|
| Joy                   | `"happy"`                     |
| Sadness               | `"sad"`                       |
| Anger                 | `"angry"`                     |
| Fear                  | `"afraid"`                    |
| Disgust               | `"disgusted"`                 |
| Surprise              | `"surprised"`                 |
| Trust                 | `"nervous"`                   |
| Anticipation          | `"nervous"`                   |
| Neutral               | `"neutral"`                   |

Additional states in the valid list (may come from LLM when EmotionEngine is unavailable): `"annoyed"`, `"confused"`

#### Plutchik Dyads (Internal to Harmony Link, Exposed via Enhanced Protocol)

Dyads are computed in `emotionActiveDyads()` (`harmony-link-private/modules/cognition/prompt_builder.go:405`).

**Primary Dyads** (both source emotions > 3.0):
| Emotion Pair | Dyad Keyword | Prose Description |
|-------------|-------------|-------------------|
| Joy + Trust | Affection | "a warm sense of affection blooms in your heart" |
| Joy + Anticipation | Excitement | "excitement bubbles up within you" |
| Fear + Surprise | Apprehension | "apprehension grips you as uncertainty looms" |
| Sadness + Disgust | Remorse | "remorse weighs heavily on your conscience" |
| Disgust + Anger | Contempt | "contempt rises in you like a bitter wave" |
| Anger + Anticipation | Aggression | "aggressive energy surges through you" |
| Trust + Fear | Submission | "a quiet submission takes hold of you" |

**Secondary Dyads** (both source emotions ≥ 7.0):
| Emotion Pair | Dyad Keyword |
|-------------|-------------|
| Joy + Surprise | Delight |
| Trust + Anticipation | Loyalty |
| Fear + Sadness | Deep Concern |
| Anger + Joy | Pride |
| Trust + Surprise | Curiosity |
| Sadness + Anger | Envy |
| Disgust + Anticipation | Cynicism |
| Surprise + Sadness | Disappointment |

Dyads are sorted by combined intensity, limited to top 3. With the enhanced protocol, active dyads will be included in the `AI_EXPRESSION_UPDATE` payload so the bridge can use them for more nuanced emotion mapping.

#### VNGE Plugin Pattern (Historical Reference Only)

The VNGE plugin's `countenance.py` (`vnge-harmony-link-plugin/src/harmony_modules/countenance.py`) was implemented **before** Harmony Link had an emotion system. It handles emotions as simple categorical strings mapped to face parameters. This is **not** a reference pattern for the enhanced protocol — the MonikA.I bridge should use the full emotion data available.

## Background: The Two Emotion Systems

### Harmony Link: Enhanced Emotional State
With the enhanced protocol (see [5-2-PlutchikProtocol.md](5-2-PlutchikProtocol.md)), Harmony Link provides:
- **Dominant emotion**: string label (`happy`, `sad`, `angry`, etc.)
- **Full intensity map**: all 8 Ekman emotions with 0.0–10.0 values
- **Active dyads**: up to 3 Plutchik dyads with combined intensity
- **Intensity label**: neutral/mild/moderate/intense

### MonikA.I: 24 Emotions
The RenPy submod defines 24 emotions in [`monikai_chat.rpy:263-287`](../../game/Submods/AI_submod/monikai_chat.rpy:263), each with:
- **Name**: e.g., `triumphant`, `smug`, `ecstatic`
- **Polarity**: positive (+1), neutral (0), negative (-1)
- **Sprite form**: e.g., `"##3##4##7;s;f;*;abu"` — generates MAS sprite codes
- **Tags**: blush/cry/sweat modifiers

### Mapping Strategy

The bridge uses all available emotion data from Harmony Link for the most accurate mapping:

```mermaid
graph TD
    HL[Harmony Link AI_EXPRESSION_UPDATE - Enhanced] --> Parse[Parse dominant + intensity_map + dyads]
    Parse --> DyadCheck{Active Dyads?}
    DyadCheck -->|Yes| DyadMap[Dyad-Informed Mapping]
    DyadCheck -->|No| IntMap[Intensity-Aware Mapping]
    IntMap --> M24[MonikA.I 24-Emotion]
    DyadMap --> M24
    M24 --> RenPy[RenPy Emotion Engine]
    RenPy --> Sprite[MAS Sprite Code]
    
    NLI[Per-chunk NLI - supporting only] -->|fallback/enhancement| M24

    style HL fill:#e1f5fe
    style M24 fill:#fff3e0
    style Sprite fill:#e8f5e9
    style NLI fill:#fff9c4,stroke-dasharray: 5 5
```

## Detailed Implementation Steps

### 5.1 Emotion Mapper

Create `harmony_bridge/emotion_mapper.py`:

```python
"""
Emotion Mapper - Translates Harmony Link emotional state data
to MonikA.I's 24-emotion system.

Design Principles:
  - Harmony Link emotion is PRIMARY (from AI_EXPRESSION_UPDATE events)
  - Per-chunk NLI is SUPPORTING only (fallback/enhancement)
  - Intensity-aware: uses full Ekman8 intensity map when available
  - Dyad-aware: uses active Plutchik dyads for nuanced mapping
  - Graceful degradation: works with limited data (dominant emotion only)

Harmony Link Emotional State → MonikA.I Mapping:
  neutral    → neutral
  happy      → happy / ecstatic / flirtatious (intensity-dependent)
  sad        → saddened / devastated (intensity-dependent)
  angry      → outraged / annoyed (intensity-dependent)
  afraid     → afraid / terrified / anxious (intensity-dependent)
  surprised  → surprised / shocked / startled (intensity-dependent)
  disgusted  → disgusted / revolted (intensity-dependent)
  nervous    → anxious / afraid (Trust/Anticipation from HL)
  annoyed    → annoyed / pouty (extended state)
  confused   → pouty (extended state)
"""
import logging
import random
from typing import Optional, Dict, List, Tuple

logger = logging.getLogger(__name__)

# Intensity level constants (matching Harmony Link's ekman8.go thresholds)
INTENSITY_NEUTRAL = 1.0   # Below this = neutral/sub-threshold
INTENSITY_MILD = 3.0      # Below this = mild
INTENSITY_MODERATE = 6.0  # Below this = moderate
INTENSITY_INTENSE = 10.0  # Up to this = intense

# Harmony Link emotional_state string → MonikA.I 24-emotion mapping
# Organized by intensity level:
#   "low" = mild (1.0-3.0), "mid" = moderate (3.1-6.0), "high" = intense (6.1-10.0)
# Each level contains (emotion_name, weight) tuples for weighted selection.
# When intensity is not available, "mid" weights are used as default.
HL_TO_MONIKA = {
    "neutral": {
        "low": [("neutral", 0.9), ("pouty", 0.05), ("disappointed", 0.05)],
        "mid": [("neutral", 0.8), ("pouty", 0.1), ("disappointed", 0.1)],
        "high": [("neutral", 0.7), ("pouty", 0.15), ("disappointed", 0.15)],
    },
    "happy": {
        "low": [("happy", 0.6), ("affectionate", 0.2), ("teasing", 0.1), ("smug", 0.1)],
        "mid": [("happy", 0.35), ("ecstatic", 0.2), ("affectionate", 0.15),
                ("flirtatious", 0.1), ("passionate", 0.05), ("teasing", 0.05),
                ("smug", 0.05), ("triumphant", 0.05)],
        "high": [("ecstatic", 0.3), ("passionate", 0.2), ("flirtatious", 0.15),
                ("triumphant", 0.1), ("happy", 0.1), ("affectionate", 0.1),
                ("teasing", 0.05)],
    },
    "sad": {
        "low": [("saddened", 0.5), ("disappointed", 0.3), ("displeased", 0.1), ("pouty", 0.1)],
        "mid": [("saddened", 0.4), ("disappointed", 0.25), ("devastated", 0.15),
                ("displeased", 0.1), ("pouty", 0.1)],
        "high": [("devastated", 0.4), ("saddened", 0.25), ("disappointed", 0.2),
                ("displeased", 0.1), ("pouty", 0.05)],
    },
    "angry": {
        "low": [("annoyed", 0.5), ("displeased", 0.25), ("pouty", 0.25)],
        "mid": [("outraged", 0.35), ("annoyed", 0.3), ("displeased", 0.15),
                ("revolted", 0.1), ("disgusted", 0.1)],
        "high": [("outraged", 0.45), ("revolted", 0.2), ("disgusted", 0.15),
                ("annoyed", 0.1), ("displeased", 0.1)],
    },
    "afraid": {
        "low": [("anxious", 0.5), ("afraid", 0.3), ("startled", 0.2)],
        "mid": [("afraid", 0.35), ("anxious", 0.3), ("terrified", 0.2), ("startled", 0.15)],
        "high": [("terrified", 0.4), ("afraid", 0.3), ("anxious", 0.15), ("startled", 0.15)],
    },
    "surprised": {
        "low": [("surprised", 0.5), ("startled", 0.3), ("shocked", 0.2)],
        "mid": [("surprised", 0.35), ("shocked", 0.3), ("startled", 0.2), ("ecstatic", 0.15)],
        "high": [("shocked", 0.4), ("surprised", 0.25), ("ecstatic", 0.2), ("startled", 0.15)],
    },
    "disgusted": {
        "low": [("displeased", 0.4), ("disgusted", 0.3), ("annoyed", 0.3)],
        "mid": [("disgusted", 0.35), ("revolted", 0.3), ("displeased", 0.2), ("annoyed", 0.15)],
        "high": [("revolted", 0.45), ("disgusted", 0.3), ("displeased", 0.15), ("annoyed", 0.1)],
    },
    "nervous": {
        # Trust and Anticipation both map to "nervous" in HL
        "low": [("anxious", 0.5), ("afraid", 0.2), ("pouty", 0.2), ("startled", 0.1)],
        "mid": [("anxious", 0.4), ("afraid", 0.25), ("startled", 0.2), ("pouty", 0.15)],
        "high": [("terrified", 0.3), ("anxious", 0.3), ("afraid", 0.25), ("startled", 0.15)],
    },
    "annoyed": {
        # Extended state (may appear when EmotionEngine is unavailable)
        "low": [("annoyed", 0.5), ("pouty", 0.3), ("displeased", 0.2)],
        "mid": [("annoyed", 0.4), ("pouty", 0.25), ("displeased", 0.2), ("outraged", 0.15)],
        "high": [("outraged", 0.35), ("annoyed", 0.3), ("displeased", 0.2), ("pouty", 0.15)],
    },
    "confused": {
        # Extended state (may appear when EmotionEngine is unavailable)
        "low": [("pouty", 0.5), ("displeased", 0.3), ("neutral", 0.2)],
        "mid": [("pouty", 0.4), ("displeased", 0.3), ("anxious", 0.2), ("neutral", 0.1)],
        "high": [("anxious", 0.35), ("pouty", 0.3), ("displeased", 0.2), ("afraid", 0.15)],
    },
}

# Plutchik Dyad → MonikA.I emotion mapping
# When a dyad is active, it can override or influence the emotion selection
# to produce a more nuanced result than the basic emotional_state mapping.
DYAD_TO_MONIKA = {
    # Primary dyads (both sources > 3.0)
    "affection": [("affectionate", 0.4), ("flirtatious", 0.3), ("passionate", 0.2), ("happy", 0.1)],
    "excitement": [("ecstatic", 0.4), ("happy", 0.3), ("triumphant", 0.2), ("teasing", 0.1)],
    "apprehension": [("anxious", 0.4), ("afraid", 0.3), ("startled", 0.2), ("terrified", 0.1)],
    "remorse": [("devastated", 0.3), ("saddened", 0.3), ("disappointed", 0.2), ("disgusted", 0.1), ("pouty", 0.1)],
    "contempt": [("revolted", 0.35), ("disgusted", 0.3), ("outraged", 0.2), ("smug", 0.15)],
    "aggression": [("outraged", 0.4), ("revolted", 0.25), ("annoyed", 0.2), ("displeased", 0.15)],
    "submission": [("anxious", 0.35), ("afraid", 0.3), ("pouty", 0.2), ("saddened", 0.15)],
    # Secondary dyads (both sources >= 7.0)
    "delight": [("ecstatic", 0.5), ("triumphant", 0.25), ("happy", 0.15), ("passionate", 0.1)],
    "loyalty": [("affectionate", 0.4), ("passionate", 0.3), ("happy", 0.2), ("flirtatious", 0.1)],
    "concern": [("terrified", 0.3), ("devastated", 0.3), ("anxious", 0.25), ("afraid", 0.15)],
    "pride": [("triumphant", 0.4), ("smug", 0.3), ("ecstatic", 0.2), ("happy", 0.1)],
    "curiosity": [("surprised", 0.3), ("teasing", 0.25), ("happy", 0.25), ("affectionate", 0.2)],
    "envy": [("displeased", 0.3), ("outraged", 0.25), ("pouty", 0.25), ("annoyed", 0.2)],
    "cynicism": [("disgusted", 0.3), ("smug", 0.25), ("revolted", 0.25), ("displeased", 0.2)],
    "disappointment": [("disappointed", 0.4), ("devastated", 0.25), ("saddened", 0.2), ("pouty", 0.15)],
}

# Additional emotions from Harmony Link that may appear
# (some providers use extended sets)
EXTENDED_EMOTION_MAP = {
    "nervous": "nervous",
    "confused": "confused",
    "excited": "happy",
    "content": "happy",
    "love": "happy",
    "jealous": "annoyed",
    "embarrassed": "nervous",
    "proud": "happy",
    "relieved": "happy",
    "frustrated": "annoyed",
    "bored": "neutral",
    "hopeful": "happy",
    "lonely": "sad",
    "nostalgic": "sad",
    "playful": "happy",
    "worried": "nervous",
}


class EmotionMapper:
    """Maps Harmony Link emotional state data to MonikA.I 24-emotion system.
    
    Design:
    - Harmony Link emotion is the PRIMARY source (from AI_EXPRESSION_UPDATE events)
    - Per-chunk NLI classification is SUPPORTING only (fallback/enhancement)
    - Intensity-aware: uses full Ekman8 intensity map when available
    - Dyad-aware: uses active Plutchik dyads for nuanced mapping
    - Graceful degradation: works with limited data (dominant emotion only)
    
    Data flow priority:
    1. Enhanced payload with dyads → dyad-informed mapping
    2. Enhanced payload with intensity map → intensity-aware mapping
    3. Basic payload (dominant emotion only) → tiered weighted random
    """
    
    def __init__(self, config):
        self.enabled = config.emotion.get("enabled", True)
        self._current_emotion = "neutral"
        self._current_intensity = 0.0  # 0.0 = not available
        self._emotion_history = []
    
    def update_from_harmony_link(
        self,
        emotional_state: str,
        intensity: Optional[float] = None,
        intensity_map: Optional[Dict[str, float]] = None,
        active_dyads: Optional[List[Dict]] = None,
    ):
        """
        Update the current emotion from a Harmony Link emotional state.
        
        This is the PRIMARY emotion source. Data comes from the enhanced
        AI_EXPRESSION_UPDATE event payload.
        
        Args:
            emotional_state: Emotional state string from Harmony Link
                (e.g., 'happy', 'sad', 'angry', 'afraid', 'surprised',
                'disgusted', 'nervous', 'annoyed', 'confused', 'neutral')
            intensity: Dominant emotion intensity (0.0-10.0).
                From enhanced protocol's dominant_intensity field.
            intensity_map: Full Ekman8 intensity map, e.g.:
                {"joy": 5.2, "sadness": 0.1, "trust": 3.8, ...}
                From enhanced protocol's emotion_intensities field.
            active_dyads: Active Plutchik dyads, e.g.:
                [{"keyword": "affection", "combined_intensity": 9.0, "type": "primary"}, ...]
                From enhanced protocol's active_dyads field.
        """
        if not self.enabled:
            return
        
        emotional_state = emotional_state.lower().strip()
        
        # Store intensity
        self._current_intensity = intensity if intensity is not None else 0.0
        
        # Map to MonikA.I emotion — try dyad-informed first, then intensity-aware
        monika_emotion = self._map_emotion(
            emotional_state, intensity, intensity_map, active_dyads
        )
        self._current_emotion = monika_emotion
        self._emotion_history.append({
            "emotion": monika_emotion,
            "source": "harmony_link",
            "hl_state": emotional_state,
            "intensity": intensity,
            "dyads": [d.get("keyword") for d in (active_dyads or [])],
        })
        
        # Keep history manageable
        if len(self._emotion_history) > 50:
            self._emotion_history = self._emotion_history[-50:]
        
        logger.info(
            "Emotion update: HL=%s intensity=%s dyads=%s → MonikA.I=%s",
            emotional_state,
            f"{intensity:.1f}" if intensity else "N/A",
            [d.get("keyword") for d in (active_dyads or [])],
            monika_emotion
        )
    
    def get_current_emotion(self) -> str:
        """Get the current mapped MonikA.I emotion name."""
        return self._current_emotion
    
    def get_emotion_for_text(self, text: str, nli_classifier=None) -> str:
        """
        Get emotion for a specific text chunk.
        
        PRIORITY:
        1. Harmony Link emotion (PRIMARY) — set via update_from_harmony_link()
        2. Per-chunk NLI classification (SUPPORTING) — only if provided and
           the HL emotion is neutral or the text chunk has strong emotional
           signals that differ from the HL state
           
        The NLI classifier is a SUPPORTING feature only. It should never
        override a non-neutral Harmony Link emotion.
        
        Args:
            text: The text chunk to classify
            nli_classifier: Optional NLI classifier instance for per-chunk
                emotion classification (supporting feature)
        
        Returns:
            MonikA.I 24-emotion name
        """
        # Primary: use Harmony Link emotion
        if self._current_emotion != "neutral":
            return self._current_emotion
        
        # Supporting: try NLI classification for neutral HL state
        if nli_classifier is not None:
            try:
                nli_emotion = nli_classifier.classify(text)
                if nli_emotion and nli_emotion != "neutral":
                    logger.debug(
                        "NLI override for neutral HL state: text→%s",
                        nli_emotion
                    )
                    return nli_emotion
            except Exception as e:
                logger.warning("NLI classification failed: %s", e)
        
        return self._current_emotion
    
    def _map_emotion(
        self,
        emotional_state: str,
        intensity: Optional[float] = None,
        intensity_map: Optional[Dict[str, float]] = None,
        active_dyads: Optional[List[Dict]] = None,
    ) -> str:
        """
        Map a Harmony Link emotional state to a MonikA.I 24-emotion.
        
        Strategy (in priority order):
        1. If active dyads are provided, use dyad-informed mapping
        2. If intensity is provided, use intensity-tiered mapping
        3. Fall back to "mid" tier weighted random
        """
        # Strategy 1: Dyad-informed mapping (highest fidelity)
        if active_dyads and len(active_dyads) > 0:
            dyad_emotion = self._map_with_dyads(active_dyads, intensity)
            if dyad_emotion:
                return dyad_emotion
        
        # Strategy 2: Intensity-tiered mapping
        tier = self._get_intensity_tier(intensity)
        
        # Check direct HL mapping
        if emotional_state in HL_TO_MONIKA:
            candidates = HL_TO_MONIKA[emotional_state].get(tier)
            if candidates:
                return self._weighted_choice(candidates)
        
        # Check extended mapping
        if emotional_state in EXTENDED_EMOTION_MAP:
            mapped = EXTENDED_EMOTION_MAP[emotional_state]
            if mapped in HL_TO_MONIKA:
                candidates = HL_TO_MONIKA[mapped].get(tier)
                if candidates:
                    return self._weighted_choice(candidates)
            return mapped
        
        # Check if it's already a valid MonikA.I emotion
        valid_emotions = [
            "triumphant", "smug", "teasing", "outraged", "annoyed", "pouty",
            "ecstatic", "happy", "passionate", "flirtatious", "affectionate",
            "revolted", "disgusted", "displeased", "terrified", "afraid",
            "anxious", "devastated", "saddened", "disappointed", "shocked",
            "surprised", "startled", "neutral"
        ]
        if emotional_state in valid_emotions:
            return emotional_state
        
        # Fallback to neutral
        logger.warning(
            "Unknown emotion '%s', falling back to neutral",
            emotional_state
        )
        return "neutral"
    
    def _map_with_dyads(
        self,
        active_dyads: List[Dict],
        intensity: Optional[float] = None,
    ) -> Optional[str]:
        """
        Use active Plutchik dyads for more nuanced emotion mapping.
        
        Takes the strongest dyad (highest combined_intensity) and maps it
        through the DYAD_TO_MONIKA table. Falls back to None if no mapping
        exists (caller should fall back to intensity-tiered mapping).
        """
        # Sort by combined_intensity descending
        sorted_dyads = sorted(
            active_dyads,
            key=lambda d: d.get("combined_intensity", 0),
            reverse=True
        )
        
        for dyad in sorted_dyads:
            keyword = dyad.get("keyword", "").lower()
            if keyword in DYAD_TO_MONIKA:
                candidates = DYAD_TO_MONIKA[keyword]
                logger.debug("Using dyad-informed mapping: %s", keyword)
                return self._weighted_choice(candidates)
        
        return None
    
    @staticmethod
    def _get_intensity_tier(intensity: Optional[float]) -> str:
        """
        Determine the intensity tier for candidate selection.
        
        Matches Harmony Link's IntensityLabel thresholds:
          None or 0.0 → "mid" (default, no intensity data)
          < 3.0       → "low" (mild)
          3.0-6.0     → "mid" (moderate)
          > 6.0       → "high" (intense)
        """
        if intensity is None or intensity <= 0.0:
            return "mid"  # Default when no intensity data available
        if intensity < INTENSITY_MILD:
            return "low"
        if intensity <= INTENSITY_MODERATE:
            return "mid"
        return "high"
    
    @staticmethod
    def _weighted_choice(candidates):
        """Select from weighted candidates using weighted random."""
        emotions = [c[0] for c in candidates]
        weights = [c[1] for c in candidates]
        return random.choices(emotions, weights=weights, k=1)[0]
```

### 5.2 Intensity-Aware Mapping Design

The mapping table `HL_TO_MONIKA` is organized by intensity tier:

```mermaid
graph LR
    subgraph Harmony Link Intensity
        I0[None / 0.0] --> T0[mid tier - default]
        I1[1.0 - 3.0] --> T1[low tier - mild]
        I2[3.1 - 6.0] --> T2[mid tier - moderate]
        I3[6.1 - 10.0] --> T3[high tier - intense]
    end
    
    subgraph Example: happy
        T1 --> H1[happy 60% + affectionate 20%]
        T0 --> H2[happy 35% + ecstatic 20% + affectionate 15%]
        T2 --> H2
        T3 --> H3[ecstatic 30% + passionate 20% + flirtatious 15%]
    end
```

**Without intensity data** (legacy protocol fallback): The "mid" tier is used as default, providing a balanced distribution of emotion variants.

**With intensity data** (enhanced protocol):
- Low intensity → milder emotions (e.g., `happy` → `happy`, `angry` → `annoyed`)
- High intensity → stronger emotions (e.g., `happy` → `ecstatic`, `angry` → `outraged`)

### 5.3 Dyad-Informed Mapping Design

When active Plutchik dyads are available, they provide more nuanced emotion selection:

```mermaid
graph TD
    Dyads[Active Dyads from HL] --> Sort[Sort by combined_intensity desc]
    Sort --> Top[Take strongest dyad]
    Top --> Map{Dyad in DYAD_TO_MONIKA?}
    Map -->|Yes| Select[Weighted selection from dyad candidates]
    Map -->|No| Next[Try next dyad]
    Next --> Map
    Map -->|All exhausted| Fallback[Fallback to intensity-tiered mapping]
    
    Select --> Result[MonikA.I Emotion]
    Fallback --> Result
```

**Example**: If Joy=5.0 and Trust=4.0, the "affection" dyad triggers (both > 3.0). Instead of mapping "happy" → random happy-variant, the dyad maps directly to `affectionate` (40%), `flirtatious` (30%), `passionate` (20%), `happy` (10%).

### 5.4 Event Handler Integration

The emotion mapper is updated from the event handler registry when an `AI_EXPRESSION_UPDATE` event arrives:

```python
# In the event handler (Phase 4: Protocol Translation):
def handle_ai_expression_update(self, event):
    payload = event.get("payload", {})
    
    # Basic fields (current protocol)
    emotional_state = payload.get("emotional_state", "neutral")
    
    # Enhanced fields (from 5-2-PlutchikProtocol.md)
    intensity = payload.get("dominant_intensity", None)
    intensity_map = payload.get("emotion_intensities", None)
    active_dyads = payload.get("active_dyads", None)
    
    self.emotion_mapper.update_from_harmony_link(
        emotional_state=emotional_state,
        intensity=intensity,
        intensity_map=intensity_map,
        active_dyads=active_dyads,
    )
```

### 5.5 Per-Chunk NLI as Supporting Feature

Per-chunk NLI emotion classification is a **supporting feature only**. The main emotion MUST come from Harmony Link:

1. **Primary source**: `AI_EXPRESSION_UPDATE` event → `update_from_harmony_link()`
2. **Supporting source**: Per-chunk NLI → `get_emotion_for_text(text, nli_classifier)`

The NLI classifier only activates when:
- The Harmony Link emotion is `neutral`
- OR as an enhancement to detect text-chunk-specific emotional nuances

This ensures the AI's emotional state (as computed by Harmony Link's EmotionEngine with full Plutchik modeling) takes precedence over text-only classification.

## Protocol Enhancement

See **[5-2-PlutchikProtocol.md](5-2-PlutchikProtocol.md)** for the enhanced `AI_EXPRESSION_UPDATE` payload specification. This enhancement exposes all available emotion data from Harmony Link's EmotionEngine to plugins, enabling:
- True intensity-aware emotion mapping (no more weighted random when data is available)
- Dyad-informed mapping (e.g., Joy+Trust → affectionate/flirtatious)
- Full Ekman8 intensity map for custom mapping logic
- More accurate emotion representation in MonikA.I

## Files to Create/Modify

| File | Action | Purpose |
|------|--------|---------|
| `harmony_bridge/emotion_mapper.py` | Create | HL emotional state → 24-emotion mapping with intensity + dyad support |

## Codebase Mapping Documents Consulted

- [`monikai_chat.rpy:263-287`](../../game/Submods/AI_submod/monikai_chat.rpy:263) — All 24 emotion definitions with polarities, sprite forms, and tags
- [`monikai_chat.rpy:77-87`](../../game/Submods/AI_submod/monikai_chat.rpy:77) — `monikai_emotion` class with polarity and tags
- [`monikai_chat.rpy:88-241`](../../game/Submods/AI_submod/monikai_chat.rpy:88) — `monikai_emotions` class with pose/blush/cry/sweat state machine
- [`main.py:89-114`](../../main.py:89) — Original 24 EMOTION_LABELS list
- HL `emotion/emotion_engine.go` — EmotionEngine with Ekman8 intensities, decay, crystallization, opposition dampening
- HL `emotion/ekman8.go` — Ekman8 constants, opposites, intensity labels, state struct
- HL `emotion/bitfield.go` — Compact int64 encoding of 8 emotion intensities
- HL `modules/cognition/processor.go` — `mapEkmanEmotionToEmotionalState()` mapping, `UpdateCharacterExpression()`
- HL `modules/cognition/base.go` — `CharacterExpression` struct, emotional state constants
- HL `modules/cognition/prompt_builder.go` — `emotionActiveDyads()` Plutchik dyad computation, `buildSystemPromptExpressionSection()`
- HL `modules/cognition/state.go` — `SharedCognitionState` with expression sharing
- HL `events/events.go` — Event types and payload structures
- VNGE `countenance.py` — Historical VNGE emotion handling (pre-EmotionEngine, outdated)

## Progress Checklist

- [ ] Implement `EmotionMapper` class with intensity-aware + dyad-aware design
- [ ] Define `HL_TO_MONIKA` intensity-tiered mapping table
- [ ] Define `DYAD_TO_MONIKA` dyad-informed mapping table
- [ ] Define `EXTENDED_EMOTION_MAP` for non-standard emotions
- [ ] Implement `update_from_harmony_link()` with full enhanced payload support
- [ ] Implement `get_current_emotion()` for translator to use
- [ ] Implement `get_emotion_for_text()` with NLI-as-supporting pattern
- [ ] Implement `_map_with_dyads()` for dyad-informed mapping
- [ ] Implement `_get_intensity_tier()` for intensity level classification
- [ ] Implement weighted random selection for variety
- [ ] Handle unknown emotions gracefully with neutral fallback
- [ ] Implement graceful degradation (enhanced → basic → legacy)
- [ ] Test: Each HL emotional state maps to valid MonikA.I emotions at all intensity tiers
- [ ] Test: Unknown emotions fall back to neutral
- [ ] Test: Intensity=None defaults to "mid" tier
- [ ] Test: Dyad-informed mapping takes priority over basic mapping
- [ ] Test: NLI only overrides when HL emotion is neutral
- [ ] Test: Graceful degradation when enhanced fields are missing
- [ ] Protocol enhancement: Implement [5-2-PlutchikProtocol.md](5-2-PlutchikProtocol.md) on Harmony Link side
