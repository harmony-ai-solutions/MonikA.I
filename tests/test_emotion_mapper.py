"""Tests for emotion mapping."""
from harmony_bridge.config import BridgeConfig
from harmony_bridge.emotion_mapper import EmotionMapper

def setup_mapper():
    config = BridgeConfig(config_path="/nonexistent")
    return EmotionMapper(config)

def test_ekman8_maps_to_valid_emotion():
    """Each Ekman8 emotion maps to a valid MonikA.I emotion."""
    mapper = setup_mapper()
    valid_emotions = {
        "triumphant", "smug", "teasing", "outraged", "annoyed", "pouty",
        "ecstatic", "happy", "passionate", "flirtatious", "affectionate",
        "revolted", "disgusted", "displeased", "terrified", "afraid",
        "anxious", "devastated", "saddened", "disappointed", "shocked",
        "surprised", "startled", "neutral"
    }
    for ekman8 in ["neutral", "happy", "sad", "angry", "afraid", "surprised", "disgusted", "annoyed"]:
        for _ in range(10):  # Multiple calls to account for randomness
            mapper.update_from_harmony_link(ekman8)
            emotion = mapper.get_current_emotion()
            assert emotion in valid_emotions, f"Ekman8 '{ekman8}' mapped to invalid emotion '{emotion}'"

def test_unknown_emotion_falls_to_neutral():
    """Unknown emotions fall back to neutral."""
    mapper = setup_mapper()
    mapper.update_from_harmony_link("completely_unknown_emotion")
    assert mapper.get_current_emotion() == "neutral"

def test_happy_variety():
    """Happy emotion produces variety over multiple calls."""
    mapper = setup_mapper()
    results = set()
    for _ in range(100):
        mapper.update_from_harmony_link("happy")
        results.add(mapper.get_current_emotion())
    assert len(results) >= 2, f"Expected variety, got: {results}"

def test_intensity_tiers():
    """Intensity affects emotion selection."""
    mapper = setup_mapper()
    # Low intensity happy should be more "happy", high should be "ecstatic"/"passionate"
    low_results = set()
    high_results = set()
    for _ in range(50):
        mapper.update_from_harmony_link("happy", intensity=1.5)
        low_results.add(mapper.get_current_emotion())
        mapper.update_from_harmony_link("happy", intensity=8.0)
        high_results.add(mapper.get_current_emotion())
    # High intensity should include more intense emotions
    assert "ecstatic" in high_results or "passionate" in high_results or "flirtatious" in high_results

def test_dyad_mapping():
    """Dyad-informed mapping produces nuanced emotions."""
    mapper = setup_mapper()
    dyads = [{"keyword": "affection", "combined_intensity": 9.0, "type": "primary"}]
    results = set()
    for _ in range(50):
        mapper.update_from_harmony_link("happy", active_dyads=dyads)
        results.add(mapper.get_current_emotion())
    assert "affectionate" in results or "flirtatious" in results or "passionate" in results

def test_disabled_mapper():
    """Disabled mapper does not update."""
    config = BridgeConfig(config_path="/nonexistent")
    config._raw["emotion"] = {"enabled": False}
    mapper = EmotionMapper(config)
    mapper.update_from_harmony_link("happy")
    assert mapper.get_current_emotion() == "neutral"

def test_get_emotion_for_text():
    """get_emotion_for_text returns current emotion when non-neutral."""
    mapper = setup_mapper()
    mapper.update_from_harmony_link("happy")
    assert mapper.get_emotion_for_text("some text") == mapper.get_current_emotion()
