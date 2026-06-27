import uuid
from dotenv import load_dotenv
from flask import Flask, request, jsonify
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from signals import llm_signal, stylometric_signal
from scoring import compute_confidence
from labels import generate_label
from audit import write_entry, get_log, update_entry, get_entry, make_timestamp

load_dotenv()

app = Flask(__name__)

# ─── Rate Limiting ─────────────────────────────────────────────────────────────
# 10/minute: generous for a real writer submitting their own work
# 100/day: prevents automated flooding/probing of the detection system
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[],
    storage_uri="memory://",
)


# ─── Submission Endpoint ───────────────────────────────────────────────────────

@app.route("/submit", methods=["POST"])
@limiter.limit("10 per minute;100 per day")
def submit():
    data = request.get_json(silent=True)

    if not data or "text" not in data or "creator_id" not in data:
        return jsonify({"error": "Request must include 'text' and 'creator_id' fields."}), 400

    text = data["text"].strip()
    creator_id = data["creator_id"].strip()

    if len(text) < 20:
        return jsonify({"error": "Text is too short for meaningful analysis (minimum 20 characters)."}), 400

    content_id = str(uuid.uuid4())

    # ── Run both detection signals ──
    llm_score, llm_reasoning = llm_signal(text)
    style_score, style_breakdown = stylometric_signal(text)

    # ── Combine into confidence score ──
    result = compute_confidence(llm_score, style_score)
    confidence = result["confidence"]
    attribution = result["attribution"]

    # ── Generate transparency label ──
    label = generate_label(attribution, confidence)

    # ── Write to audit log ──
    log_entry = {
        "content_id": content_id,
        "creator_id": creator_id,
        "timestamp": make_timestamp(),
        "attribution": attribution,
        "confidence": confidence,
        "llm_score": round(llm_score, 3),
        "llm_reasoning": llm_reasoning,
        "style_score": round(style_score, 3),
        "style_breakdown": style_breakdown,
        "label": label,
        "status": "classified",
        "appeal_reasoning": None,
        "appeal_timestamp": None,
    }
    write_entry(log_entry)

    return jsonify({
        "content_id": content_id,
        "attribution": attribution,
        "confidence": confidence,
        "label": label,
        "signals": {
            "llm_score": round(llm_score, 3),
            "style_score": round(style_score, 3),
        },
        "status": "classified",
    }), 200


# ─── Appeal Endpoint ───────────────────────────────────────────────────────────

@app.route("/appeal", methods=["POST"])
def appeal():
    data = request.get_json(silent=True)

    if not data or "content_id" not in data or "creator_reasoning" not in data:
        return jsonify({"error": "Request must include 'content_id' and 'creator_reasoning' fields."}), 400

    content_id = data["content_id"].strip()
    reasoning = data["creator_reasoning"].strip()

    if not reasoning:
        return jsonify({"error": "'creator_reasoning' cannot be empty."}), 400

    # check entry exists
    entry = get_entry(content_id)
    if not entry:
        return jsonify({"error": f"No submission found with content_id '{content_id}'."}), 404

    if entry.get("status") == "under_review":
        return jsonify({"message": "An appeal is already under review for this content.", "content_id": content_id}), 200

    # update the log entry
    updated = update_entry(content_id, {
        "status": "under_review",
        "appeal_reasoning": reasoning,
        "appeal_timestamp": make_timestamp(),
    })

    if not updated:
        return jsonify({"error": "Failed to update entry. Please try again."}), 500

    return jsonify({
        "message": "Appeal received. Your content has been flagged for human review.",
        "content_id": content_id,
        "status": "under_review",
    }), 200


# ─── Audit Log Endpoint ────────────────────────────────────────────────────────

@app.route("/log", methods=["GET"])
def log():
    entries = get_log(limit=20)
    return jsonify({"entries": entries, "count": len(entries)}), 200


# ─── Health Check ──────────────────────────────────────────────────────────────

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"}), 200


# ─── Rate Limit Error Handler ──────────────────────────────────────────────────

@app.errorhandler(429)
def rate_limit_exceeded(e):
    return jsonify({
        "error": "Rate limit exceeded.",
        "message": "Too many requests. Limit is 10 per minute and 100 per day.",
    }), 429


if __name__ == "__main__":
    app.run(debug=True, port=5001)
