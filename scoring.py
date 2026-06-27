def compute_confidence(llm_score: float, style_score: float) -> dict:
    """
    Combine LLM and stylometric signals into a single confidence score.
    
    Weighting rationale:
    - LLM (0.6): captures semantic/stylistic coherence holistically — harder to fake
    - Stylometrics (0.4): structural/statistical signal — independent but higher false positive risk
    
    Returns a dict with combined_score and attribution label.
    """
    combined = round((llm_score * 0.6) + (style_score * 0.4), 3)

    if combined >= 0.70:
        attribution = "likely_ai"
    elif combined <= 0.35:
        attribution = "likely_human"
    else:
        attribution = "uncertain"

    return {
        "confidence": combined,
        "attribution": attribution,
    }
