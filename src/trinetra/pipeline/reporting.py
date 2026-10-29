"""Report assembly and JSON / CSV / PDF export (spec §31–§33, §37, §61).

Every value row carries a ``source`` label so real measurements, heuristic
classifications, ground-truth evaluation and "not estimated" items are never
confused (spec §44, §60).
"""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

PRODUCT = "Trinetra — Computational Semen Analysis (research prototype)"
ANALYSIS_TYPE = "Research Demonstration"
VALIDATION_STATUS = "Not clinically validated"

LIMITATIONS = [
    "This application is a research prototype and has not been clinically validated.",
    "Velocities are reported in pixels per second; no microscope calibration was supplied, so µm/s values cannot be derived.",
    "Tracking uses greedy nearest-centroid linking; identity switches between neighbouring cells in crowded fields are possible and track identity has not been validated against annotated track IDs.",
    "Motility classes use explicit heuristic thresholds (shown in the report), not WHO-validated CASA settings.",
    "Morphology categories are coarse geometric descriptors of ~10–60 px² head blobs, not a WHO/Kruger morphology assessment.",
    "Sperm concentration and viability are not estimated from video in this prototype.",
    "Only a sampled window of the video is analysed (see Analysis Information).",
]

DETECTOR_LIMITATIONS = {
    "yolo": "Detection uses YOLO11s fine-tuned on 17 VISEM-Tracking videos and tested on one held-out video; accuracy on "
            "other videos and microscopes is unmeasured, and a sperm cluster counts as one detection (weights/MODEL_CARD.md).",
    "classical_cv": "Detection uses a heuristic image-processing detector (white top-hat + threshold + connected components), "
                    "not a trained model.",
}


def limitations(detector: str | None) -> list[str]:
    """The fixed limitations, with the line for the detector that actually ran second."""
    line = DETECTOR_LIMITATIONS.get(detector or "")
    return [LIMITATIONS[0], *([line] if line else []), *LIMITATIONS[1:]]

DISCLAIMER = (
    "RESEARCH DISCLAIMER: Results are produced by an experimental research prototype for educational and "
    "research purposes. They must not be used for diagnosis, treatment or any clinical decision."
)

ATTRIBUTION = (
    "Sample data: VISEM (Haugen et al., ACM MMSys 2019, CC BY-NC 4.0) and VISEM-Tracking annotations "
    "(Thambawita et al., Scientific Data 10:260, 2023, CC BY 4.0), used for research/educational purposes."
)


def _fmt(v, nd: int = 2):
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


def build_report(result: dict) -> dict:
    """Assemble the 14 spec §31 sections from a pipeline result."""
    v = result["video"]
    fr = result.get("frames", {})
    det = result.get("detection") or {}
    trk = result.get("tracking") or {}
    mot = result.get("motility") or {}
    mor = result.get("morphology") or {}
    agg = result.get("aggregation") or {}
    ev = result.get("evaluation") or {}
    interp = result.get("interpretation") or {}
    seq = result["analysis_id"][:8].upper()
    now = datetime.now(timezone.utc)

    sections = [
        ("1. Sample Information", [
            ("Sample ID", f"DEMO-{now.year}-{seq}", "synthetic"),
            ("Patient ID", f"ANON-DEMO-{seq}", "synthetic"),
            ("Analysis date (UTC)", now.strftime("%Y-%m-%d %H:%M"), "system"),
        ]),
        ("2. Analysis Information", [
            ("Analysis type", ANALYSIS_TYPE, "label"),
            ("Validation status", VALIDATION_STATUS, "label"),
            ("Detector", det.get("method"), "config"),
            ("Sampling rate (fps)", fr.get("sampling_fps"), "config"),
            ("Window analysed (s)", fr.get("window_s"), "measured"),
            ("Frames analysed", fr.get("sampled"), "measured"),
        ]),
        ("3. Video Information", [
            ("File", v.get("filename"), "measured"),
            ("Resolution", f"{v.get('width')}×{v.get('height')}", "measured"),
            ("Frame rate (fps)", v.get("fps"), "assumed" if v.get("fps_assumed") else "measured"),
            ("Duration (s)", v.get("duration_s"), "measured"),
            ("Codec", v.get("codec"), "measured"),
            ("Size (MB)", round(v.get("size_bytes", 0) / 1e6, 2), "measured"),
        ]),
        ("4. Detection Summary", [
            ("Total head detections (all frames)", det.get("total"), "measured"),
            ("Mean detections per frame", det.get("mean_per_frame"), "measured"),
            ("Min / max per frame", f"{det.get('min_per_frame')} / {det.get('max_per_frame')}", "measured"),
            ("Mean contrast score (not a probability)", det.get("score_mean"), "measured"),
            ("Note", "Frame-level detections are not unique cells.", "label"),
        ]),
        ("5. Tracking Summary", [
            ("Tracks formed", trk.get("total_tracks"), "measured"),
            (f"Tracks ≥ {trk.get('min_track_length')} frames (analysed)", trk.get("valid_tracks"), "measured"),
            ("Mean track length (frames)", trk.get("mean_track_length"), "measured"),
            ("Mean VCL (px/s)", mot.get("mean_vcl_px_s"), "measured"),
            ("Mean VSL (px/s)", mot.get("mean_vsl_px_s"), "measured"),
            ("Mean straightness (VSL/VCL)", mot.get("mean_straightness"), "measured"),
        ]),
        ("6. Motility Analysis", [
            ("Tracked objects", mot.get("total"), "measured"),
            ("Motile %", mot.get("motile_percent"), "heuristic"),
            ("Progressive %", mot.get("progressive_percent"), "heuristic"),
            ("Non-progressive %", mot.get("non_progressive_percent"), "heuristic"),
            ("Immotile %", mot.get("immotile_percent"), "heuristic"),
            ("Thresholds", json.dumps(mot.get("config", {})), "config"),
        ]),
        ("7. Morphology Analysis (image-derived categories)", [
            (f"{k.replace('_', ' ')} %", pct, "heuristic") for k, pct in (mor.get("percent") or {}).items()
        ] + [
            ("Objects analysed", mor.get("total"), "measured"),
            ("Mean head area (px²)", mor.get("mean_area"), "measured"),
            ("Mean aspect ratio", mor.get("mean_aspect_ratio"), "measured"),
        ]),
        ("8. Statistical Summary", [
            ("Detections per frame (mean ± sd)", f"{_fmt(agg.get('count', {}).get('mean'))} ± {_fmt(agg.get('count', {}).get('std'))}", "measured"),
            ("Concentration", agg.get("concentration", {}).get("status"), "not estimated"),
            ("Viability", agg.get("viability", {}).get("status"), "not estimated"),
        ]),
        ("9. Visualization Summary", [
            ("Figures", "Detection overlay, trajectories by motility class, motility distribution, VCL histogram, "
                        "morphology distribution, detections per frame" + (", precision–recall curve" if ev.get("detection") else ""), "label"),
        ]),
        ("10. Evaluation Metrics", _evaluation_rows(ev)),
        ("11. AI-Assisted Interpretation", [
            ("Source", {"groq": f"LLM ({interp.get('model')})", "fallback": "Template fallback (not LLM-generated)",
                        "disabled": "Disabled"}.get(interp.get("source"), "—"), "label"),
            ("Interpretation", interp.get("text") or "Not generated.", "llm" if interp.get("source") == "groq" else "template"),
        ]),
        ("12. Limitations", [(f"L{i + 1}", t, "label") for i, t in enumerate(limitations(det.get("detector")))]),
        ("13. Research Disclaimer", [("Disclaimer", DISCLAIMER, "label")]),
        ("14. Dataset Attribution", [("Attribution", ATTRIBUTION, "label")]),
    ]
    return {
        "title": PRODUCT,
        "analysis_id": result["analysis_id"],
        "analysis_type": ANALYSIS_TYPE,
        "validation_status": VALIDATION_STATUS,
        "generated_at": now.isoformat(),
        "sections": [{"title": t, "rows": [{"field": f, "value": val, "source": s} for f, val, s in rows]} for t, rows in sections],
    }


def _evaluation_rows(ev: dict) -> list[tuple]:
    d = ev.get("detection")
    if not d:
        return [("Mode", "Not available", "label"),
                ("Reason", ev.get("reason") or "Ground-truth annotations not supplied for this video.", "label"),
                ("Precision–recall curve", "Evaluation curve unavailable: ground-truth annotations not supplied.", "label")]
    rows = [
        ("Mode", "Experimental evaluation against expert annotations", "ground truth"),
        ("Ground truth", ev.get("source"), "ground truth"),
        ("Frames evaluated", d.get("frames_evaluated"), "ground truth"),
        ("Match rule", f"IoU ≥ {d.get('iou_threshold')}, greedy one-to-one", "config"),
        ("Precision", _fmt(d.get("precision"), 3), "ground truth"),
        ("Recall (sensitivity)", _fmt(d.get("recall"), 3), "ground truth"),
        ("F1", _fmt(d.get("f1"), 3), "ground truth"),
        ("Mean IoU of matches", _fmt(d.get("mean_iou_matched"), 3), "ground truth"),
        ("Average precision", _fmt(d.get("average_precision"), 3), "ground truth"),
        ("Per-frame count MAE / RMSE", f"{_fmt(d.get('count_mae'))} / {_fmt(d.get('count_rmse'))}", "ground truth"),
        ("Specificity / accuracy", "Not defined for object detection (no true-negative class).", "label"),
    ]
    mc = ev.get("motility_comparison")
    if mc:
        rows.append(("Motility % from GT tracks (same rules)",
                     f"prog {mc['gt']['progressive_percent']} / non-prog {mc['gt']['non_progressive_percent']} / "
                     f"immotile {mc['gt']['immotile_percent']}", "ground truth"))
        rows.append(("Motility % abs. error (pp), MAE", _fmt(mc.get("mae_pp")), "ground truth"))
    return rows


def report_to_json(report: dict) -> str:
    return json.dumps(report, indent=2, default=str)


def report_to_csv(report: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["section", "field", "value", "source"])
    for s in report["sections"]:
        for r in s["rows"]:
            w.writerow([s["title"], r["field"], r["value"], r["source"]])
    return buf.getvalue()


def report_to_pdf(report: dict, figures: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    styles = getSampleStyleSheet()
    small = ParagraphStyle("small", parent=styles["BodyText"], fontSize=8, leading=10)
    body = ParagraphStyle("body", parent=styles["BodyText"], fontSize=9, leading=11.5)

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.grey)
        canvas.drawString(15 * mm, 8 * mm, f"{ANALYSIS_TYPE} · {VALIDATION_STATUS} · page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm, bottomMargin=15 * mm,
                            title="Trinetra analysis report")
    story = [
        Paragraph(report["title"], styles["Title"]),
        Paragraph(f"<b>Analysis type:</b> {report['analysis_type']} &nbsp;&nbsp; <b>Validation status:</b> "
                  f"<font color='#b91c1c'>{report['validation_status']}</font>", body),
        Spacer(1, 6),
    ]
    for s in report["sections"]:
        story.append(Paragraph(s["title"], styles["Heading3"]))
        data = [[Paragraph("<b>Field</b>", small), Paragraph("<b>Value</b>", small), Paragraph("<b>Source</b>", small)]]
        for r in s["rows"]:
            val = _fmt(r["value"]) if not isinstance(r["value"], str) else r["value"]
            data.append([Paragraph(str(r["field"]), small), Paragraph(str(val).replace("\n", "<br/>"), small), Paragraph(r["source"], small)])
        t = Table(data, colWidths=[55 * mm, 100 * mm, 25 * mm])
        t.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2f7")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story += [t, Spacer(1, 4)]
        if s["title"].startswith("9.") and figures:
            story.append(PageBreak())
            for name, png in figures.items():
                if not png:
                    continue
                img = Image(io.BytesIO(png))
                ratio = img.imageHeight / img.imageWidth
                img.drawWidth = 120 * mm
                img.drawHeight = 120 * mm * ratio
                story += [Paragraph(name, small), img, Spacer(1, 4)]
            story.append(PageBreak())
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
