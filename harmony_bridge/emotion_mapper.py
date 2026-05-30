"""
Emotion Mapper - Translates Harmony Link emotional state data
to MonikA.I's 24-emotion system.

Design Principles:
  - Harmony Link emotion is PRIMARY (from AI_EXPRESSION_UPDATE events)
  - Per-chunk NLI is SUPPORTING only (fallback/enhancement)
  - Intensity-aware: uses full Ekman8 intensity map when available
  - Dyad-aware: uses active Plutchik dyads for nuanced mapping
  - Graceful degradation: works with limited data (dominant emotion only)
"""
import logging
import random
from typing import Optional, Dict, List

logger = logging.getLogger(__name__)

# Intensity level constants (matching Harmony Link's ekman8.go thresholds)
INTENSITY_NEUTRAL = 1.0   # Below this = neutral/sub-threshold
INTENSITY_MILD = 3.0      # Below this = mild
INTENSITY_MODERATE = 6.0  # Below this = moderate
INTENSITY_INTENSE = 10.0  # Up to this = intense

# Harmony Link emotional_state string -> MonikA.I 24-emotion mapping
# Organized by intensity level:
#   "low" = mild (1.0-3.0), "mid" = moderate (3.1-6.0), "high" = intense (6.1-10.0)
# Each level contains (emotion_name, weight) tuples for weighted selection.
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
        "low": [("anxious", 0.5), ("afraid", 0.2), ("pouty", 0.2), ("startled", 0.1)],
        "mid": [("anxious", 0.4), ("afraid", 0.25), ("startled", 0.2), ("pouty", 0.15)],
        "high": [("terrified", 0.3), ("anxious", 0.3), ("afraid", 0.25), ("startled", 0.15)],
    },
    "annoyed": {
        "low": [("annoyed", 0.5), ("pouty", 0.3), ("displeased", 0.2)],
        "mid": [("annoyed", 0.4), ("pouty", 0.25), ("displeased", 0.2), ("outraged", 0.15)],
        "high": [("outraged", 0.35), ("annoyed", 0.3), ("displeased", 0.2), ("pouty", 0.15)],
    },
    "confused": {
        "low": [("pouty", 0.5), ("displeased", 0.3), ("neutral", 0.2)],
        "mid": [("pouty", 0.4), ("displeased", 0.3), ("anxious", 0.2), ("neutral", 0.1)],
        "high": [("anxious", 0.35), ("pouty", 0.3), ("displeased", 0.2), ("afraid", 0.15)],
    },
}

# Plutchik Dyad -> MonikA.I emotion mapping
DYAD_TO_MONIKA = {
    "affection": [("affectionate", 0.4), ("flirtatious", 0.3), ("passionate", 0.2), ("happy", 0.1)],
    "excitement": [("ecstatic", 0.4), ("happy", 0.3), ("triumphant", 0.2), ("teasing", 0.1)],
    "apprehension": [("anxious", 0.4), ("afraid", 0.3), ("startled", 0.2), ("terrified", 0.1)],
    "remorse": [("devastated", 0.3), ("saddened", 0.3), ("disappointed", 0.2), ("disgusted", 0.1), ("pouty", 0.1)],
    "contempt": [("revolted", 0.35), ("disgusted", 0.3), ("outraged", 0.2), ("smug", 0.15)],
    "aggression": [("outraged", 0.4), ("revolted", 0.25), ("annoyed", 0.2), ("displeased", 0.15)],
    "submission": [("anxious", 0.35), ("afraid", 0.3), ("pouty", 0.2), ("saddened", 0.15)],
    "delight": [("ecstatic", 0.5), ("triumphant", 0.25), ("happy", 0.15), ("passionate", 0.1)],
    "loyalty": [("affectionate", 0.4), ("passionate", 0.3), ("happy", 0.2), ("flirtatious", 0.1)],
    "concern": [("terrified", 0.3), ("devastated", 0.3), ("anxious", 0.25), ("afraid", 0.15)],
    "pride": [("triumphant", 0.4), ("smug", 0.3), ("ecstatic", 0.2), ("happy", 0.1)],
    "curiosity": [("surprised", 0.3), ("teasing", 0.25), ("happy", 0.25), ("affectionate", 0.2)],
    "envy": [("displeased", 0.3), ("outraged", 0.25), ("pouty", 0.25), ("annoyed", 0.2)],
    "cynicism": [("disgusted", 0.3), ("smug", 0.25), ("revolted", 0.25), ("displeased", 0.2)],
    "disappointment": [("disappointed", 0.4), ("devastated", 0.25), ("saddened", 0.2), ("pouty", 0.15)],
}

# Extended emotion map for non-standard emotions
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
    """Maps Harmony Link emotional state data to MonikA.I 24-emotion system."""

    VALID_EMOTIONS = [
        "triumphant", "smug", "teasing", "outraged", "annoyed", "pouty",
        "ecstatic", "happy", "passionate", "flirtatious", "affectionate",
        "revolted", "disgusted", "displeased", "terrified", "afraid",
        "anxious", "devastated", "saddened", "disappointed", "shocked",
        "surprised", "startled", "neutral"
    ]

    def __init__(self, config):
        self.enabled = config.emotion.get("enabled", True)
        self._current_emotion = "neutral"
        self._current_intensity = 0.0
        self._emotion_history = []

    def update_from_harmony_link(
        self,
        emotional_state: str,
        intensity: Optional[float] = None,
        intensity_map: Optional[Dict[str, float]] = None,
        active_dyads: Optional[List[Dict]] = None,
    ):
        """Update the current emotion from a Harmony Link emotional state."""
        if not self.enabled:
            return

        emotional_state = emotional_state.lower().strip()
        self._current_intensity = intensity if intensity is not None else 0.0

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

        if len(self._emotion_history) > 50:
            self._emotion_history = self._emotion_history[-50:]

        logger.info(
            "Emotion update: HL=%s intensity=%s dyads=%s -> MonikA.I=%s",
            emotional_state,
            f"{intensity:.1f}" if intensity else "N/A",
            [d.get("keyword") for d in (active_dyads or [])],
            monika_emotion
        )

    def get_current_emotion(self) -> str:
        """Get the current mapped MonikA.I emotion name."""
        return self._current_emotion

    def get_emotion_for_text(self, text: str, nli_classifier=None) -> str:
        """Get emotion for a specific text chunk. HL emotion is PRIMARY."""
        if self._current_emotion != "neutral":
            return self._current_emotion

        if nli_classifier is not None:
            try:
                nli_emotion = nli_classifier.classify(text)
                if nli_emotion and nli_emotion != "neutral":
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
        """Map a Harmony Link emotional state to a MonikA.I 24-emotion."""
        # Strategy 1: Dyad-informed mapping (highest fidelity)
        if active_dyads and len(active_dyads) > 0:
            dyad_emotion = self._map_with_dyads(active_dyads, intensity)
            if dyad_emotion:
                return dyad_emotion

        # Strategy 2: Intensity-tiered mapping
        tier = self._get_intensity_tier(intensity)

        if emotional_state in HL_TO_MONIKA:
            candidates = HL_TO_MONIKA[emotional_state].get(tier)
            if candidates:
                return self._weighted_choice(candidates)

        if emotional_state in EXTENDED_EMOTION_MAP:
            mapped = EXTENDED_EMOTION_MAP[emotional_state]
            if mapped in HL_TO_MONIKA:
                candidates = HL_TO_MONIKA[mapped].get(tier)
                if candidates:
                    return self._weighted_choice(candidates)
            return mapped

        if emotional_state in self.VALID_EMOTIONS:
            return emotional_state

        logger.warning("Unknown emotion '%s', falling back to neutral", emotional_state)
        return "neutral"

    def _map_with_dyads(
        self,
        active_dyads: List[Dict],
        intensity: Optional[float] = None,
    ) -> Optional[str]:
        """Use active Plutchik dyads for more nuanced emotion mapping."""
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
        """Determine the intensity tier for candidate selection."""
        if intensity is None or intensity <= 0.0:
            return "mid"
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
