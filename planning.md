# Provenance Guard — Planning Document

## Architecture

### Submission Flow

```
[Client]
   |
   | POST /submit {text, creator_id}
   v
[Flask App]
   |
   |---> [Signal 1: Groq LLM] -----> llm_score (0.0–1.0)
   |---> [Signal 2: Stylometrics] --> style_score (0.0–1.0)
   |
   v
[Confidence Scorer]
   | combined_score = (llm_score * 0.6) + (style_score * 0.4)
   v
[Label Generator]
   | score >= 0.70 → "High confidence: AI-generated"
   | score <= 0.35 → "High confidence: Human-written"
   | else          → "Uncertain — could be either"
   v
[Audit Log] <-- writes structured JSON entry
   |
   v
[Response] {content_id, attribution, confidence, label}
```

### Appeal Flow

```
[Client]
   |
   | POST /appeal {content_id, creator_reasoning}
   v
[Flask App]
   |---> [Lookup content_id in log]
   |---> [Update status] → "under_review"
   |---> [Audit Log] ← appends appeal_reasoning
   v
[Response] {message: "Appeal received", content_id, status: "under_review"}
```

The submission flow touches: Flask route → two detection signal functions → confidence scorer → label generator → audit log → JSON response. The appeal flow touches: Flask route → audit log lookup → status update → audit log append → JSON response.

---

## Detection Signals

### Signal 1: LLM Classification (Groq — llama-3.3-70b-versatile)

**What it measures:** Semantic and stylistic coherence holistically. The model assesses whether the writing reads as AI-generated based on patterns in word choice, sentence structure, and overall register.

**Output:** A float 0.0–1.0, where 1.0 = very likely AI-generated.

**Why it differs between human and AI writing:** AI-generated text tends toward consistent register, hedged language ("it is important to note that"), and avoidance of informal constructions. Human writing is messier — colloquialisms, abrupt tonal shifts, personal asides.

**Blind spot:** Lightly edited AI output. If a human cleans up AI text, the LLM may still detect the underlying structural patterns — or may not. Also vulnerable to prompt injection in submitted text.

### Signal 2: Stylometric Heuristics (pure Python)

**What it measures:** Statistical structural properties:
- **Sentence length variance:** AI text has more uniform sentence lengths; human writing varies more.
- **Type-token ratio (TTR):** Vocabulary diversity. AI text reuses the same words more predictably.
- **Punctuation density:** Human writing uses more dashes, ellipses, informal punctuation.

**Output:** A float 0.0–1.0, where 1.0 = very uniform/low-variance = more AI-like.

**Why it differs:** AI models are trained to produce coherent, uniform text. Human writers naturally vary their rhythm, vocabulary, and punctuation in ways that statistical measures can detect.

**Blind spot:** Academic or legal writing by humans is intentionally uniform. Non-native English speakers writing carefully formal text may produce high stylometric scores. This is the primary false positive risk.

---

## Confidence Scoring and Uncertainty

**Combining signals:**
```
combined_score = (llm_score * 0.6) + (style_score * 0.4)
```
LLM gets higher weight (0.6) because it captures semantic coherence — the harder-to-fake dimension. Stylometrics gets 0.4 because it's faster and independent, but has more false positive risk.

**What scores mean:**
- `0.0–0.35` → Likely human-written (high confidence)
- `0.36–0.69` → Uncertain — genuine ambiguity
- `0.70–1.0` → Likely AI-generated (high confidence)

**A score of 0.6** means: the system detects some AI-like patterns but cannot confidently classify. The label will reflect this uncertainty explicitly, not round it to a binary verdict.

**Calibration intent:** A false positive (labeling a human's work as AI) is worse than a false negative on a creative platform. The uncertain band is deliberately wide (0.36–0.69) so borderline cases surface to human review rather than getting a definitive label.

---

## Transparency Label Variants

### High-confidence AI (score ≥ 0.70)

```
⚠️ AI-Generated Content
This piece shows strong indicators of AI authorship based on our analysis.
Confidence: [score]%
If you created this yourself, you can submit an appeal below.
```

### Uncertain (score 0.36–0.69)

```
🔍 Origin Uncertain
Our system detected mixed signals — this content may be human-written, AI-generated, or a combination.
Confidence in either direction is low. Creator attribution is unverified.
If you created this yourself, you can submit an appeal below.
```

### High-confidence human (score ≤ 0.35)

```
✅ Likely Human-Written
This piece shows strong indicators of human authorship based on our analysis.
Confidence: [score]%
```

---

## Appeals Workflow

**Who can appeal:** Any creator, using their `creator_id` and the `content_id` returned at submission.

**What they provide:** `content_id` (required) and `creator_reasoning` (free text, required).

**What the system does:**
1. Looks up the content_id in the audit log
2. Updates the entry's `status` field from `"classified"` to `"under_review"`
3. Appends `appeal_reasoning` and `appeal_timestamp` to the log entry
4. Returns a confirmation response

**What a human reviewer sees:** The full audit log entry — original scores, both signals, the label that was shown, and the creator's written reasoning.

**Automated re-classification:** Not implemented. Appeals go to human review queue.

---

## Anticipated Edge Cases

1. **Carefully written non-native English:** A non-native speaker writing formal, grammatically correct prose will have low sentence variance and high consistency — exactly what stylometrics flags as AI-like. The LLM signal may also be fooled. This is the hardest false positive case. Mitigation: the wide uncertain band and the appeals flow.

2. **Poetry and highly stylized creative writing:** Short-form poems often have extreme sentence length variance and unusual punctuation — stylometrics will score them as very human even if AI-generated. Haiku, concrete poetry, and experimental prose are likely detection failures.

3. **Mixed-origin content:** Human-written text lightly edited with AI assistance sits in a genuine gray zone. Neither signal can reliably separate "human draft, AI-polished" from "AI draft, human-edited." The uncertain label is the honest answer here.

---

## Rate Limiting Rationale

**Chosen limits:** 10 requests per minute, 100 requests per day per IP.

**Reasoning:**
- A legitimate writer submitting their own work would rarely submit more than a few pieces per session. 10/minute is generous for real use.
- 100/day prevents a script from flooding the system with thousands of submissions to probe for detection weaknesses.
- These limits target abuse patterns (rapid automated submission) without penalizing legitimate users.

---

## AI Tool Plan

### M3: Submission endpoint + Signal 1
- **Provide to AI:** Detection signals section + architecture diagram
- **Ask for:** Flask app skeleton with POST /submit stub + Groq LLM signal function
- **Verify:** Test signal function independently with 2–3 inputs before wiring in; confirm it returns a float 0–1

### M4: Signal 2 + Confidence scoring
- **Provide to AI:** Detection signals section + uncertainty representation section + diagram
- **Ask for:** Stylometrics function + scoring combination logic
- **Verify:** Run 4 test inputs (clearly AI, clearly human, 2 borderline); check scores vary meaningfully

### M5: Production layer
- **Provide to AI:** Label variants + appeals workflow + diagram
- **Ask for:** Label generation function + POST /appeal endpoint
- **Verify:** Confirm all 3 label variants are reachable; test appeal updates status in log
