"""Groq-backed report interpretation (spec §34–§36).

Only aggregated metrics are sent (never pixels, paths or identifiers). The key
is read from the environment / Streamlit secrets and never logged. Any failure
(no key, HTTP error, empty answer) degrades to a clearly-labelled deterministic
template so the report still completes.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass

import httpx

DISCLAIMER = (
    "This interpretation is generated from a research prototype and should not be "
    "considered a clinical diagnosis."
)

SYSTEM_PROMPT = (
    "You interpret the output of a research-prototype computer-vision pipeline for "
    "sperm microscopy videos. Use ONLY the numbers in the JSON you are given. Do not "
    "invent measurements, diagnoses, patient history, laboratory values, validation "
    "statistics, WHO classifications or reference ranges, and do not draw medical "
    "conclusions. Velocities are uncalibrated pixel units. Explain what the numbers "
    "show, how reliable they are given the stated limitations and evaluation results, "
    "and what a researcher should check next. Write 2-4 short paragraphs of plain "
    f"prose. End with exactly this sentence: \"{DISCLAIMER}\""
)


@dataclass
class Interpretation:
    text: str
    source: str  # "groq" | "fallback" | "disabled"
    model: str | None = None
    reason: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def build_llm_payload(result: dict) -> dict:
    """Spec §35 structure, aggregated values only."""
    v, mot, mor = result["video"], result.get("motility") or {}, result.get("morphology") or {}
    ev = (result.get("evaluation") or {}).get("detection") or {}
    return {
        "analysis_mode": "research_demonstration",
        "video": {
            "duration_seconds": v.get("duration_s"),
            "fps": v.get("fps"),
            "resolution": f"{v.get('width')}x{v.get('height')}",
            "analysed_window_seconds": result.get("frames", {}).get("window_s"),
        },
        "detection": {
            "method": result.get("detection", {}).get("method"),
            "detections": result.get("detection", {}).get("total"),
            "mean_per_frame": result.get("detection", {}).get("mean_per_frame"),
            "tracks": mot.get("total"),
        },
        "motility": {k: mot.get(k) for k in (
            "motile_percent", "progressive_percent", "non_progressive_percent", "immotile_percent",
            "mean_vcl_px_s", "mean_vsl_px_s", "mean_straightness")},
        "morphology": {f"{k}_percent": val for k, val in (mor.get("percent") or {}).items()},
        "evaluation_against_ground_truth": (
            {k: ev.get(k) for k in ("precision", "recall", "f1", "mean_iou_matched", "iou_threshold", "frames_evaluated")}
            if ev else "not available (no ground-truth annotations for this video)"
        ),
        "limitations": [
            "Trained YOLO11s detector, tested on one held-out video only; clusters count as one detection"
            if result.get("detection", {}).get("detector") == "yolo"
            else "Heuristic image-processing detector, not a trained model",
            "Velocities in uncalibrated pixels/second",
            "Morphology categories are coarse geometric heuristics, not WHO morphology",
            "Concentration and viability are not estimated from video",
        ],
    }


def fallback_text(payload: dict, reason: str) -> str:
    m = payload["motility"]
    d = payload["detection"]
    parts = [
        f"[Template fallback — not LLM-generated; reason: {reason}]",
        f"The pipeline analysed {payload['video'].get('analysed_window_seconds')} s of a "
        f"{payload['video']['resolution']} video and made {d.get('detections')} head detections "
        f"(~{d.get('mean_per_frame')} per frame), linked into {d.get('tracks')} tracks long enough for motility analysis.",
    ]
    if m.get("motile_percent") is not None:
        parts.append(
            f"By the configured heuristic thresholds, {m['motile_percent']}% of tracks were motile "
            f"({m['progressive_percent']}% progressive, {m['non_progressive_percent']}% non-progressive) and "
            f"{m['immotile_percent']}% immotile; mean VSL was {m['mean_vsl_px_s']} px/s (uncalibrated)."
        )
    ev = payload["evaluation_against_ground_truth"]
    if isinstance(ev, dict) and ev.get("f1") is not None:
        parts.append(
            f"Against expert annotations on {ev['frames_evaluated']} frames, detection precision was "
            f"{ev['precision']:.2f}, recall {ev['recall']:.2f} and F1 {ev['f1']:.2f} (IoU ≥ {ev['iou_threshold']})."
        )
    parts.append(DISCLAIMER)
    return " ".join(parts)


class ReportInterpreter:
    def __init__(self, api_key: str, model: str, endpoint: str, timeout_s: float = 45.0) -> None:
        self._api_key = (api_key or "").strip()
        self.model = model
        self.endpoint = endpoint
        self.timeout_s = timeout_s

    @property
    def configured(self) -> bool:
        return bool(self._api_key)

    def generate(self, result: dict, client: httpx.Client | None = None) -> Interpretation:
        payload = build_llm_payload(result)
        if not self.configured:
            reason = "GROQ_API_KEY not configured"
            return Interpretation(fallback_text(payload, reason), "fallback", None, reason)

        body = {
            "model": self.model,
            "temperature": 0.2,
            "max_completion_tokens": 1200,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": "Analysis summary JSON:\n" + json.dumps(payload, indent=2)},
            ],
        }
        if self.model.startswith("openai/gpt-oss"):
            body["reasoning_effort"] = "low"
            body["include_reasoning"] = False
        try:
            http = client or httpx.Client(timeout=self.timeout_s)
            try:
                resp = http.post(self.endpoint, json=body, headers={"Authorization": f"Bearer {self._api_key}"})
            finally:
                if client is None:
                    http.close()
            if resp.status_code != 200:
                try:
                    detail = resp.json().get("error", {}).get("message", "")
                except ValueError:
                    detail = ""
                reason = f"Groq API returned HTTP {resp.status_code}" + (f": {detail}" if detail else "")
                return Interpretation(fallback_text(payload, reason), "fallback", self.model, reason)
            text = (resp.json()["choices"][0]["message"].get("content") or "").strip()
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            reason = f"Groq request failed ({type(exc).__name__})"
            return Interpretation(fallback_text(payload, reason), "fallback", self.model, reason)
        if not text:
            reason = "Groq returned an empty answer"
            return Interpretation(fallback_text(payload, reason), "fallback", self.model, reason)
        if DISCLAIMER not in text:
            text = f"{text}\n\n{DISCLAIMER}"
        return Interpretation(text, "groq", self.model)
