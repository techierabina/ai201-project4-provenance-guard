def generate_label(attribution: str, confidence: float) -> str:
    pct = round(confidence * 100)

    if attribution == "likely_ai":
        return (
            f"⚠️ AI-Generated Content\n"
            f"This piece shows strong indicators of AI authorship based on our analysis. "
            f"Confidence: {pct}%\n"
            f"If you created this yourself, you can submit an appeal."
        )
    elif attribution == "likely_human":
        return (
            f"✅ Likely Human-Written\n"
            f"This piece shows strong indicators of human authorship based on our analysis. "
            f"Confidence: {pct}%"
        )
    else:
        return (
            f"🔍 Origin Uncertain\n"
            f"Our system detected mixed signals — this content may be human-written, "
            f"AI-generated, or a combination of both. "
            f"Confidence in either direction is low ({pct}% toward AI). "
            f"Creator attribution is unverified.\n"
            f"If you created this yourself, you can submit an appeal."
        )
