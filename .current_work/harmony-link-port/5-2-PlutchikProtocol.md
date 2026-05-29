# Phase 5.2: Enhanced AI_EXPRESSION_UPDATE Protocol

## Objective

Extend the `AI_EXPRESSION_UPDATE` event payload to expose all available emotion data from Harmony Link's EmotionEngine to plugins. This enables the MonikA.I bridge (and other plugins) to perform intensity-aware and dyad-informed emotion mapping.

## Current Protocol

The current `AI_EXPRESSION_UPDATE` event payload is a `CharacterExpression` struct:

```json
{
  "event_id": "evt_abc123",
  "event_type": "AI_EXPRESSION_UPDATE",
  "status": "SUCCESS",
  "payload": {
    "emotional_state": "happy",
    "facial_expression": "normal_smile"
  }
}
```

**Limitations**:
- Only carries the dominant emotion as a string label
- No intensity values for any emotion
- No full emotion intensity map
- No Plutchik dyad information
- No baseline or crystallization data

## Enhanced Protocol

### Proposed Payload Structure

```json
{
  "event_id": "evt_abc123",
  "event_type": "AI_EXPRESSION_UPDATE",
  "status": "SUCCESS",
  "payload": {
    "emotional_state": "happy",
    "facial_expression": "normal_smile",
    
    "dominant_emotion": "joy",
    "dominant_intensity": 5.2,
    "intensity_label": "moderate",
    
    "emotion_intensities": {
      "joy": 5.2,
      "sadness": 0.3,
      "trust": 4.1,
      "disgust": 0.1,
      "fear": 0.1,
      "anger": 0.1,
      "surprise": 0.8,
      "anticipation": 2.5
    },
    
    "emotion_baselines": {
      "joy": 0.1,
      "sadness": 0.1,
      "trust": 0.6,
      "disgust": 0.1,
      "fear": 0.1,
      "anger": 0.1,
      "surprise": 0.1,
      "anticipation": 0.1
    },
    
    "active_dyads": [
      {
        "keyword": "affection",
        "type": "primary",
        "source_emotions": ["joy", "trust"],
        "source_intensities": [5.2, 4.1],
        "combined_intensity": 9.3,
        "description": "a warm sense of affection blooms in your heart"
      }
    ],
    
    "top_emotions": [
      {"emotion": "joy", "intensity": 5.2, "label": "moderate"},
      {"emotion": "trust", "intensity": 4.1, "label": "moderate"},
      {"emotion": "anticipation", "intensity": 2.5, "label": "mild"}
    ]
  }
}
```

### Field Descriptions

| Field | Type | Description |
|-------|------|-------------|
| `emotional_state` | string | Dominant emotion mapped to string label (backwards compatible) |
| `facial_expression` | string | Facial expression name (backwards compatible) |
| `dominant_emotion` | string | Internal Ekman8 name of dominant emotion (e.g., "joy", "sadness") |
| `dominant_intensity` | float | Intensity of the dominant emotion (0.0-10.0) |
| `intensity_label` | string | Label: "neutral", "mild", "moderate", or "intense" |
| `emotion_intensities` | object | All 8 Ekman emotion intensities (0.0-10.0) |
| `emotion_baselines` | object | Crystallized baselines for each emotion (0.1-5.0) |
| `active_dyads` | array | Up to 3 active Plutchik dyads, sorted by combined intensity |
| `active_dyads[].keyword` | string | Dyad keyword (e.g., "affection", "excitement") |
| `active_dyads[].type` | string | "primary" (both >3.0) or "secondary" (both >=7.0) |
| `active_dyads[].source_emotions` | array | Pair of Ekman8 emotion names producing this dyad |
| `active_dyads[].source_intensities` | array | Intensity values of the source emotions |
| `active_dyads[].combined_intensity` | float | Sum of source emotion intensities |
| `active_dyads[].description` | string | Prose description of the dyad |
| `top_emotions` | array | Top 3 emotions by intensity with labels |
| `top_emotions[].emotion` | string | Ekman8 emotion name |
| `top_emotions[].intensity` | float | Intensity value (0.0-10.0) |
| `top_emotions[].label` | string | Intensity label |

### Backwards Compatibility

The enhanced payload is **fully backwards compatible**:
- `emotional_state` and `facial_expression` remain in their original positions
- Plugins that only read these two fields will continue to work unchanged
- New fields are additive — old plugins simply ignore them

### Implementation on Harmony Link Side

The changes required in Harmony Link are in two files:

#### 1. Extend `CharacterExpression` struct (`modules/cognition/base.go`)

```go
type CharacterExpression struct {
    // Existing fields (backwards compatible)
    EmotionalState   string `json:"emotional_state"`
    FacialExpression string `json:"facial_expression"`
    
    // Enhanced fields (added by EmotionEngine)
    DominantEmotion    string                     `json:"dominant_emotion,omitempty"`
    DominantIntensity  float64                    `json:"dominant_intensity,omitempty"`
    IntensityLabel     string                     `json:"intensity_label,omitempty"`
    EmotionIntensities map[string]float64         `json:"emotion_intensities,omitempty"`
    EmotionBaselines   map[string]float64         `json:"emotion_baselines,omitempty"`
    ActiveDyads        []ActiveDyad               `json:"active_dyads,omitempty"`
    TopEmotions        []TopEmotionEntry          `json:"top_emotions,omitempty"`
}

type ActiveDyad struct {
    Keyword           string  `json:"keyword"`
    Type              string  `json:"type"`              // "primary" or "secondary"
    SourceEmotions    []string `json:"source_emotions"`
    SourceIntensities []float64 `json:"source_intensities"`
    CombinedIntensity float64  `json:"combined_intensity"`
    Description       string  `json:"description"`
}

type TopEmotionEntry struct {
    Emotion   string  `json:"emotion"`
    Intensity float64 `json:"intensity"`
    Label     string  `json:"label"`
}
```

#### 2. Update `UpdateCharacterExpression()` (`modules/cognition/processor.go`)

When the EmotionEngine is available, populate the enhanced fields:

```go
func (c *ThoughtProcessor) UpdateCharacterExpression(expression *CharacterExpression) *CharacterExpression {
    newExpression := &CharacterExpression{}
    // ... existing logic ...
    
    if c.emotionEngine != nil {
        dominantEmotion := c.emotionEngine.GetCurrentDominantEmotion()
        state := c.emotionEngine.GetCurrentState()
        
        newExpression.EmotionalState = mapEkmanEmotionToEmotionalState(dominantEmotion)
        newExpression.DominantEmotion = emotion.Ekman8Names[dominantEmotion]
        newExpression.DominantIntensity = state[dominantEmotion]
        newExpression.IntensityLabel = emotion.IntensityLabel(state[dominantEmotion])
        
        // Full intensity map
        intensities := make(map[string]float64)
        baselines := make(map[string]float64)
        for _, emo := range emotion.AllEkmanEmotions() {
            intensities[emotion.Ekman8Names[emo]] = state[emo]
            // baselines would need a GetBaselines() method
        }
        newExpression.EmotionIntensities = intensities
        newExpression.EmotionBaselines = baselines
        
        // Active dyads
        newExpression.ActiveDyads = buildActiveDyadsForPayload(state)
        
        // Top 3 emotions
        newExpression.TopEmotions = buildTopEmotionsForPayload(state)
    }
    
    // ... rest of existing logic ...
}
```

#### 3. Expose baselines from EmotionEngine

Add a `GetCurrentBaselines()` method to `EmotionEngine`:

```go
func (e *EmotionEngine) GetCurrentBaselines() map[EkmanEmotion]float64 {
    e.emotionMutex.Lock()
    defer e.emotionMutex.Unlock()
    
    baselines := make(map[EkmanEmotion]float64)
    for emotion, baseline := range e.baselines {
        baselines[emotion] = baseline
    }
    return baselines
}
```

#### 4. Create dyad and top-emotion payload builders

Extract the existing `emotionActiveDyads()` and `emotionTopEmotions()` logic to also produce the structured payload types.

### Dyad Computation for Payload

The existing `emotionActiveDyads()` in `prompt_builder.go` returns prose strings. For the payload, we need structured data:

```go
func buildActiveDyadsForPayload(state map[emotion.EkmanEmotion]float64) []ActiveDyad {
    // Reuse the same threshold logic as emotionActiveDyads()
    // but return structured data instead of prose strings
    // ... (primary dyads: both > 3.0, secondary: both >= 7.0)
    // Sort by combined intensity, limit to top 3
}
```

## Files to Modify on Harmony Link Side

| File | Action | Purpose |
|------|--------|---------|
| `modules/cognition/base.go` | Modify | Add enhanced fields to `CharacterExpression` |
| `modules/cognition/processor.go` | Modify | Populate enhanced fields from EmotionEngine |
| `emotion/emotion_engine.go` | Modify | Add `GetCurrentBaselines()` method |
| `modules/cognition/prompt_builder.go` | Modify | Extract structured dyad builder for payload |

## Benefits for MonikA.I Bridge

1. **Intensity-aware mapping**: Select emotion variant based on actual intensity (e.g., high joy → ecstatic vs. low joy → happy)
2. **Dyad-informed mapping**: When Joy+Trust are both elevated, map to affectionate/flirtatious instead of generic happy
3. **Full emotion context**: Access to all 8 emotion intensities enables custom mapping logic
4. **Baseline tracking**: Long-term emotional tendencies inform emotion selection
5. **Graceful degradation**: Bridge works with current protocol (limited) or enhanced protocol (full fidelity)

## Progress Checklist

- [ ] Extend `CharacterExpression` struct with enhanced fields
- [ ] Add `GetCurrentBaselines()` to EmotionEngine
- [ ] Create `buildActiveDyadsForPayload()` function
- [ ] Create `buildTopEmotionsForPayload()` function
- [ ] Update `UpdateCharacterExpression()` to populate enhanced fields
- [ ] Test: Enhanced payload includes all fields when EmotionEngine is available
- [ ] Test: Backwards compatibility — old plugins still work with enhanced payload
- [ ] Test: All intensity values are in valid range (0.0-10.0)
- [ ] Test: Dyads are correctly computed and limited to top 3
