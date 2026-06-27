# Provenance Guard

A backend system for classifying whether submitted creative content is AI-generated or human-written, with confidence scoring, transparency labels, an appeals workflow, rate limiting, and a structured audit log.

---

## Setup

```bash
git clone <your-repo-url>
cd ai201-project4-provenance-guard
python -m venv .venv
source .venv/bin/activate   # Mac/Linux
pip install -r requirements.txt
```

Create a `.env` file in the repo root:
```
GROQ_API_KEY=your_key_here
```

Run the server:
```bash
python3 app.py
```

---

## Architecture Overview

A submitted piece of text travels through the following path:

1. **POST /submit** receives `{text, creator_id}` from the client
2. **Signal 1 (Groq LLM)** sends the text to `llama-3.3-70b-versatile` with a structured prompt; receives back an AI-probability score 0.0–1.0
3. **Signal 2 (Stylometrics)** computes sentence length variance, type-token ratio, and punctuation density in pure Python; outputs a combined structural AI-likelihood score 0.0–1.0
4. **Confidence Scorer** combines both signals: `(llm_score × 0.6) + (style_score × 0.4)` → one `confidence` float
5. **Label Generator** maps the confidence score to one of three transparency label variants
6. **Audit Log** writes a structured JSON entry capturing all scores, the label, and initial status
7. **Response** returns `{content_id, attribution, confidence, label, signals, status}` to the client

For appeals, the path is: **POST /appeal** → lookup `content_id` in audit log → update status to `"under_review"` → append `appeal_reasoning` and `appeal_timestamp` → return confirmation.

```
SUBMISSION FLOW
===============
[Client]
   |
   | POST /submit {text, creator_id}
   v
[Flask App]
   |
   |---> [Signal 1: Groq LLM] ────────> llm_score (0.0–1.0)
   |---> [Signal 2: Stylometrics] ────> style_score (0.0–1.0)
   |
   v
[Confidence Scorer]
   | combined = (llm × 0.6) + (style × 0.4)
   v
[Label Generator]
   | ≥ 0.70 → AI label
   | ≤ 0.35 → Human label
   | else   → Uncertain label
   v
[Audit Log] ←── writes full structured entry
   v
[Response] {content_id, attribution, confidence, label}

APPEAL FLOW
===========
[Client]
   |
   | POST /appeal {content_id, creator_reasoning}
   v
[Flask App]
   |──> [Lookup content_id]
   |──> [Update status → "under_review"]
   |──> [Audit Log] ←── appends appeal fields
   v
[Response] {message, content_id, status}
```

---

## API Endpoints

| Method | Endpoint  | Description                            |
|--------|-----------|----------------------------------------|
| POST   | `/submit` | Submit text for attribution analysis   |
| POST   | `/appeal` | Contest a classification decision      |
| GET    | `/log`    | Retrieve recent audit log entries      |
| GET    | `/health` | Health check                           |

### POST /submit

**Request:**
```json
{
  "text": "Your poem, story excerpt, or blog post here.",
  "creator_id": "user-123"
}
```

**Response:**
```json
{
  "content_id": "3f7a2b1e-...",
  "attribution": "likely_ai",
  "confidence": 0.756,
  "label": "⚠️ AI-Generated Content\nThis piece shows strong indicators of AI authorship...",
  "signals": {
    "llm_score": 0.85,
    "style_score": 0.615
  },
  "status": "classified"
}
```

### POST /appeal

**Request:**
```json
{
  "content_id": "3f7a2b1e-...",
  "creator_reasoning": "I wrote this myself. I am a non-native English speaker and my writing style may appear more formal than typical."
}
```

**Response:**
```json
{
  "message": "Appeal received. Your content has been flagged for human review.",
  "content_id": "3f7a2b1e-...",
  "status": "under_review"
}
```

---

## Detection Signals

### Signal 1: LLM Classification (Groq — llama-3.3-70b-versatile)

**What it measures:** Semantic and stylistic coherence holistically. The model reads the submitted text and assesses whether it reads as AI-generated based on register, word choice, hedging language, and overall stylistic consistency.

**Why these properties differ:** AI-generated text tends toward uniformly polished prose, avoids informal constructions, and frequently uses phrases like "it is important to note," "furthermore," and "in conclusion." Human writing has natural imperfections — abrupt tonal shifts, colloquialisms, personal asides, and sentence fragments — that are hard for AI to consistently produce.

**What it misses:** Lightly edited AI output. If a human cleans up AI-generated text, the LLM signal may still detect underlying structural patterns — or may not. It is also technically vulnerable to prompt injection if a submitted piece contains instruction-like text, though the prompt is designed to treat submitted content as data only.

**Output:** A float 0.0–1.0. Weight in combined score: **0.6**.

---

### Signal 2: Stylometric Heuristics (pure Python)

**What it measures:** Three statistical structural properties of the text:

- **Sentence length variance:** AI text has more uniform sentence lengths; human writing varies more. Low variance → higher AI score.
- **Type-token ratio (TTR):** Vocabulary diversity. Low TTR (repetitive word use) → higher AI score.
- **Punctuation density:** Counts informal punctuation (dashes, ellipses, exclamation marks, parentheses). Low informal punctuation → higher AI score.

**Why these properties differ:** AI models are optimized to produce coherent, consistently structured output. Human writers naturally vary their rhythm, repeat words in patterns reflecting memory and association, and use punctuation expressively in ways language models don't naturally replicate.

**What it misses:** Academic, legal, or technical writing by humans is intentionally uniform and may score high (false positive). Non-native English speakers writing carefully formal text are the highest-risk false positive case. Short texts (under ~5 sentences) have insufficient data for reliable stylometric analysis.

**Output:** A float 0.0–1.0 (average of three sub-scores). Weight in combined score: **0.4**.

---

## Confidence Scoring

**Combination formula:**
```
combined_score = (llm_score × 0.6) + (style_score × 0.4)
```

LLM gets higher weight (0.6) because it captures semantic coherence — the harder-to-fake dimension of writing style. Stylometrics gets 0.4 because it provides a structurally independent signal but carries higher false positive risk for certain human writing styles.

**Threshold mapping:**
| Score range   | Attribution    | Label variant         |
|---------------|----------------|-----------------------|
| 0.70 – 1.00   | `likely_ai`    | High-confidence AI    |
| 0.36 – 0.69   | `uncertain`    | Uncertain             |
| 0.00 – 0.35   | `likely_human` | High-confidence human |

**Design intent:** The uncertain band is deliberately wide (0.36–0.69) because a false positive — labeling a human's work as AI-generated — is more damaging on a creative platform than a false negative. Borderline cases surface to human review through the label's appeal prompt rather than receiving a definitive verdict.

**Example submissions with meaningfully different confidence scores:**

*High-confidence AI (confidence: 0.756):*
> "Artificial intelligence represents a transformative paradigm shift in modern society. It is important to note that while the benefits of AI are numerous, it is equally essential to consider the ethical implications. Furthermore, stakeholders across various sectors must collaborate to ensure responsible deployment."

→ `llm_score: 0.85`, `style_score: 0.615`, `combined: 0.756`, attribution: `likely_ai`

*High-confidence human (confidence: 0.269):*
> "ok so i finally tried that new ramen place downtown and honestly? underwhelming. the broth was fine but they put WAY too much sodium in it and i was thirsty for like three hours after. my friend got the spicy version and said it was better. probably wont go back unless someone drags me there"

→ `llm_score: 0.05`, `style_score: 0.597`, `combined: 0.269`, attribution: `likely_human`

---

## Transparency Label Variants

Three label variants are returned by the system based on the confidence score and attribution result. Exact text for each:

**High-confidence AI (attribution: `likely_ai`, score ≥ 0.70):**
```
⚠️ AI-Generated Content
This piece shows strong indicators of AI authorship based on our analysis. Confidence: 76%
If you created this yourself, you can submit an appeal.
```

**Uncertain (attribution: `uncertain`, score 0.36–0.69):**
```
🔍 Origin Uncertain
Our system detected mixed signals — this content may be human-written, AI-generated, or a combination of both. Confidence in either direction is low (47% toward AI). Creator attribution is unverified.
If you created this yourself, you can submit an appeal.
```

**High-confidence human (attribution: `likely_human`, score ≤ 0.35):**
```
✅ Likely Human-Written
This piece shows strong indicators of human authorship based on our analysis. Confidence: 27%
```

---

## Rate Limiting

**Limits applied to POST /submit:** `10 per minute` and `100 per day` per IP address.

**Reasoning:**
- A legitimate writer submitting their own creative work would rarely send more than a few pieces per session. 10/minute is generous for real use.
- 100/day prevents automated scripts from flooding the endpoint to probe detection weaknesses or overwhelm the Groq API.
- These limits target abuse patterns (rapid automated submission) without penalizing legitimate users who may submit revisions or multiple pieces in a day.

**Rate limit test output** (12 rapid requests, limit is 10/minute):
```
200
200
200
200
200
200
200
200
200
200
429
429
```
The first 10 return `200 OK`; the 11th and 12th return `429 Too Many Requests`.

---

## Audit Log

Every attribution decision is captured as a structured JSON entry. The log is accessible via `GET /log`.

**Example entries (3 submissions + 1 appeal):**

```json
[
  {
    "content_id": "8d49e524-0ed2-4e3a-a788-6a5748bd8b74",
    "creator_id": "test-user-1",
    "timestamp": "2026-06-27T04:29:10.393066+00:00",
    "attribution": "likely_ai",
    "confidence": 0.756,
    "llm_score": 0.85,
    "llm_reasoning": "The text features uniformly polished language, hedged statements, and transitional phrases like 'it is important to note' and 'furthermore', which are characteristic of AI-generated content.",
    "style_score": 0.615,
    "style_breakdown": {
      "sentence_length_variance_score": 0.728,
      "type_token_ratio_score": 0.116,
      "punctuation_density_score": 1.0
    },
    "label": "⚠️ AI-Generated Content\nThis piece shows strong indicators of AI authorship based on our analysis. Confidence: 76%\nIf you created this yourself, you can submit an appeal.",
    "status": "under_review",
    "appeal_reasoning": "I wrote this myself from personal experience. I am a non-native English speaker and my writing style may appear more formal than typical.",
    "appeal_timestamp": "2026-06-27T04:30:17.106878+00:00"
  },
  {
    "content_id": "1471f250-4d2f-430d-96cc-bfc06c7b9c42",
    "creator_id": "test-user-2",
    "timestamp": "2026-06-27T04:29:40.990835+00:00",
    "attribution": "likely_human",
    "confidence": 0.269,
    "llm_score": 0.05,
    "llm_reasoning": "The text contains informal constructions, colloquialisms, and personal voice, such as 'ok so', 'honestly?', and 'probably wont go back unless someone drags me there', which are characteristic of human writing.",
    "style_score": 0.597,
    "style_breakdown": {
      "sentence_length_variance_score": 0.664,
      "type_token_ratio_score": 0.127,
      "punctuation_density_score": 1.0
    },
    "label": "✅ Likely Human-Written\nThis piece shows strong indicators of human authorship based on our analysis. Confidence: 27%",
    "status": "classified",
    "appeal_reasoning": null,
    "appeal_timestamp": null
  },
  {
    "content_id": "6d0aecc7-7968-4537-aaae-c59ffaff72f3",
    "creator_id": "test-user-3",
    "timestamp": "2026-06-27T04:29:55.649657+00:00",
    "attribution": "likely_ai",
    "confidence": 0.759,
    "llm_score": 0.85,
    "llm_reasoning": "The text exhibits uniformly polished language, lacks personal voice, and features formal constructions typical of AI-generated content, such as the use of transitional phrases and complex sentence structures.",
    "style_score": 0.622,
    "style_breakdown": {
      "sentence_length_variance_score": 0.725,
      "type_token_ratio_score": 0.14,
      "punctuation_density_score": 1.0
    },
    "label": "⚠️ AI-Generated Content\nThis piece shows strong indicators of AI authorship based on our analysis. Confidence: 76%\nIf you created this yourself, you can submit an appeal.",
    "status": "classified",
    "appeal_reasoning": null,
    "appeal_timestamp": null
  }
]
```

---

## Known Limitations

**1. Non-native English speakers writing formal prose**
A non-native speaker who writes carefully and formally — avoiding contractions, using consistent sentence structures, avoiding colloquialisms — will produce text that scores high on both the stylometric signal (low variance, high TTR) and potentially the LLM signal. This is the primary false positive risk. The system's wide uncertain band and appeal workflow are the main mitigations, but the system cannot reliably distinguish this writing style from AI-generated text.

**2. Short-form poetry and experimental writing**
Poetry — especially haiku, concrete poetry, or work with heavy repetition — has extreme structural properties that break both signals. Repetitive vocabulary spikes the TTR score (looks AI-like), while unusual line breaks confuse sentence tokenization. The stylometric signal is essentially unreliable for texts under 100 words with unconventional structure.

---

## Spec Reflection

**One way the spec helped:** Writing out the three label variants in planning.md before touching any code forced a concrete decision about what "uncertain" actually means to a reader — not just what threshold produces it. That clarity made the `generate_label()` function straightforward to write; the label text was already decided.

**One way implementation diverged:** The planning spec called for equal weighting between signals initially. After testing, LLM scoring was clearly more reliable across edge cases — stylometrics consistently over-flagged formal human writing. The weights were adjusted to 0.6/0.4 during Milestone 4 testing, which wasn't anticipated in the original spec.

---

## AI Usage

**Instance 1:** Prompted Claude to generate the Flask app skeleton and the Groq LLM signal function, providing the architecture diagram and detection signals spec section as context. The generated code used `response.choices[0].message.content` correctly but assumed the model would always return valid JSON — it didn't handle markdown-wrapped responses (`\`\`\`json...\`\`\``). Added a `.replace()` strip before parsing.

**Instance 2:** Prompted Claude to generate the stylometric signal functions. The generated `_type_token_ratio_score` was inverted — it returned high scores for high-diversity text (opposite of what was needed, since low diversity = AI-like). Corrected the formula from `ttr` to `1.0 - ttr` and verified the direction against the spec's description of what each sub-signal should measure.

---

## Testing

```bash
# Submit AI-like text
curl -s -X POST http://localhost:5001/submit \
  -H "Content-Type: application/json" \
  -d '{"text": "Artificial intelligence represents a transformative paradigm shift in modern society. It is important to note that while the benefits of AI are numerous, it is equally essential to consider the ethical implications.", "creator_id": "test-user-1"}' | python3 -m json.tool

# Submit human-like text
curl -s -X POST http://localhost:5001/submit \
  -H "Content-Type: application/json" \
  -d '{"text": "ok so i finally tried that new ramen place downtown and honestly? underwhelming. the broth was fine but they put WAY too much sodium in it and i was thirsty for like three hours after.", "creator_id": "test-user-2"}' | python3 -m json.tool

# Appeal a classification (replace content_id with actual ID from submit response)
curl -s -X POST http://localhost:5001/appeal \
  -H "Content-Type: application/json" \
  -d '{"content_id": "PASTE-ID-HERE", "creator_reasoning": "I wrote this myself from personal experience. I am a non-native English speaker and my writing style may appear more formal than typical."}' | python3 -m json.tool

# View audit log
curl -s http://localhost:5001/log | python3 -m json.tool

# Test rate limiting (sends 12 requests, should see 429 after 10)
for i in $(seq 1 12); do
  curl -s -o /dev/null -w "%{http_code}\n" -X POST http://localhost:5001/submit \
    -H "Content-Type: application/json" \
    -d '{"text": "This is a test submission for rate limit testing.", "creator_id": "ratelimit-test"}'
done
```