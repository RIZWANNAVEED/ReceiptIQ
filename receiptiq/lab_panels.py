"""Reusable local charts, image displays and downloads for lab evidence."""

import json
from dataclasses import asdict

import altair as alt
import numpy as np
import streamlit as st
from PIL import Image

from receiptiq.lab_ocr import (
    MAX_EXPORT,
    comparison_png,
    csv_data,
    png_data,
    preview,
    trial_evidence,
)
from receiptiq.lab_processing import dimensions, histogram
from receiptiq.recognition import draw_word_boxes


def image_panel(image, label, parent=st):
    parent.image(
        preview(image), caption=f"{label} · {dimensions(image)} px", width="stretch"
    )


def image_pair(a, b, labels=("Input", "Result")):
    left, right = st.columns(2, gap="medium")
    image_panel(a, labels[0], left)
    image_panel(b, labels[1], right)


def table_frames(frames):
    st.dataframe(
        [
            {
                "Stage": f.name,
                "Status": f.status,
                "Time (ms)": round(f.ms, 3) if f.ms is not None else None,
                "Input": " × ".join(map(str, f.input_size)) if f.input_size else "—",
                "Output": dimensions(f.image) if f.image is not None else "—",
                "Parameters": ", ".join(
                    f"{k}={v}"
                    for k, v in f.settings.items()
                    if v is not None and k != "Homography"
                ),
                "Details": f.detail,
            }
            for f in frames
        ],
        hide_index=True,
        width="stretch",
    )


def plot_histogram(item, *, key, allow_rgb=True):
    rgb = (
        st.checkbox("Show RGB channel histograms", key=f"{key}_rgb")
        if allow_rgb
        else False
    )
    rows = [
        {"Image": label, "Channel": channel, "Intensity": i, "Pixels": int(value)}
        for label, image in (("Input", item.before), ("Result", item.after))
        for channel, bins in histogram(image, rgb).items()
        for i, value in enumerate(bins)
    ]
    colors = alt.Scale(
        domain=["Red", "Green", "Blue", "Gray"],
        range=["#b43a44", "#247d59", "#2448c5", "#465673"],
    )
    plot = (
        alt.Chart(alt.Data(values=rows))
        .mark_line()
        .encode(
            x=alt.X("Intensity:Q", scale=alt.Scale(domain=[0, 255])),
            y=alt.Y("Pixels:Q", title="Pixel frequency"),
            color=alt.Color("Channel:N", scale=colors),
            strokeDash="Image:N",
            tooltip=["Image:N", "Channel:N", "Intensity:Q", "Pixels:Q"],
        )
        .properties(height=240, title="Intensity histogram")
    )
    if item.cutoff is not None:
        marker = (
            alt.Chart(alt.Data(values=[{"Cutoff": item.cutoff}]))
            .mark_rule(color="#a65c00", strokeDash=[4, 3])
            .encode(x="Cutoff:Q", tooltip=["Cutoff:Q"])
        )
        plot += marker
    st.altair_chart(plot, width="stretch")
    st.caption(
        "Counts refer to the exact input and result arrays. Intensity 0 is darkest and 255 is brightest."
    )
    return csv_data(
        ("image", "channel", "intensity", "pixel_count"),
        ((r["Image"], r["Channel"], r["Intensity"], r["Pixels"]) for r in rows),
    )


def zoom_pair(before, after, key):
    with st.expander("Magnified comparison"):
        if before.shape[:2] != after.shape[:2]:
            st.caption(
                "Magnification uses a relative location because the image sizes differ."
            )
        left, right = st.columns(2)
        x = (
            left.slider("Horizontal crop position (%)", 0, 100, 50, key=f"{key}_zoom_x")
            / 100
        )
        y = (
            right.slider("Vertical crop position (%)", 0, 100, 52, key=f"{key}_zoom_y")
            / 100
        )

        def zoom(img):
            h, w = img.shape[:2]
            px, py = round((w - 1) * x), round((h - 1) * y)
            crop = Image.fromarray(
                img[max(0, py - 23) : py + 24, max(0, px - 33) : px + 34]
            )
            return crop.resize(
                (crop.width * 4, crop.height * 4), Image.Resampling.NEAREST
            )

        left.image(zoom(before), caption="Input magnified", width="stretch")
        right.image(zoom(after), caption="Result magnified", width="stretch")


def show_kernel(matrix):
    values = np.asarray(matrix)
    scale = values.max() or 1
    with st.expander("Kernel weights"):
        st.image(
            Image.fromarray(np.rint(values * 255 / scale).astype(np.uint8)).resize(
                (180, 180), Image.Resampling.NEAREST
            ),
            caption="Kernel weights, scaled for display",
            width="content",
        )
        st.dataframe(np.round(values, 6), hide_index=True)


def display_ocr(trial, key):
    result = trial.result
    st.markdown(f"**{trial.label}**")
    for warning in result.warnings:
        st.warning(warning)
    for error in result.errors:
        st.error(error)
    labeled = st.checkbox("Show confidence on boxes", key=f"{key}_labels")
    image_panel(
        draw_word_boxes(trial.image, result, labels=labeled),
        "OCR input and word locations",
    )
    st.code(result.text or "No text was recognized.", language=None, wrap_lines=True)
    stats = {
        "Words": result.word_count,
        "Mean confidence": result.mean_confidence,
        "Median confidence": result.median_confidence,
        "Low-confidence words": result.low_confidence_count,
        "Tesseract time (ms)": round(result.timings_ms["tesseract"], 2)
        if "tesseract" in result.timings_ms
        else None,
        "Total OCR time (ms)": round(result.timings_ms.get("total", 0), 2),
    }
    stats.update(
        {
            "CER": f"{trial.metrics.cer:.2%}"
            if trial.metrics and trial.metrics.cer is not None
            else "Unavailable",
            "WER": f"{trial.metrics.wer:.2%}"
            if trial.metrics and trial.metrics.wer is not None
            else "Unavailable",
        }
    )
    st.table([stats])
    if trial.metrics:
        st.caption(
            f"Reference: {trial.reference_source}. NFC and collapsed whitespace, with case and punctuation retained."
        )
    else:
        st.caption(
            "CER/WER unavailable. A nonempty independent reference and a completed, bounded OCR calculation are required."
        )
    with st.expander("Word confidence and coordinates"):
        st.dataframe(
            [asdict(word) for word in result.words], hide_index=True, width="stretch"
        )
    st.download_button(
        "Download OCR text",
        result.text,
        "lab-ocr.txt",
        "text/plain",
        key=f"{key}_text",
        on_click="ignore",
    )


def downloads(
    item, source, key, *, histogram_csv=None, trials=(), frames=None, details=None
):
    frames = item.frames if frames is None else frames
    details = item.details if details is None else details
    with st.expander("Experiment downloads"):
        if st.button("Prepare experiment files", key=f"{key}_prepare"):
            evidence = {
                "experiment": item.title,
                "source": source.label,
                "synthetic": source.synthetic,
                "details": details,
                "stages": [f.evidence() for f in frames],
                "ocr": [trial_evidence(trial) for trial in trials],
            }
            try:
                meta = json.dumps(evidence, ensure_ascii=False, indent=2).encode(
                    "utf-8"
                )
                if len(meta) > MAX_EXPORT:
                    raise ValueError("The JSON evidence exceeds the lab export limit.")
                csv = csv_data(
                    (
                        "stage",
                        "status",
                        "elapsed_ms",
                        "input_size",
                        "output_size",
                        "parameters",
                    ),
                    (
                        (
                            f.name,
                            f.status,
                            f.ms,
                            f.input_size,
                            dimensions(f.image) if f.image is not None else None,
                            json.dumps(f.settings, ensure_ascii=False),
                        )
                        for f in frames
                    ),
                )
                st.session_state["lab_prepared"] = (
                    key,
                    png_data(item.after),
                    comparison_png(item.before, item.after),
                    meta,
                    csv,
                )
            except ValueError as exc:
                st.error(str(exc))
        ready = st.session_state.get("lab_prepared")
        if ready and ready[0] == key:
            for label, filename, mime, data in (
                ("Download processed PNG", "lab-output.png", "image/png", ready[1]),
                (
                    "Download comparison PNG",
                    "lab-comparison.png",
                    "image/png",
                    ready[2],
                ),
                (
                    "Download experiment JSON",
                    "lab-experiment.json",
                    "application/json",
                    ready[3],
                ),
                ("Download timings CSV", "lab-timings.csv", "text/csv", ready[4]),
            ):
                st.download_button(
                    label,
                    data,
                    filename,
                    mime,
                    key=f"{key}_{filename}",
                    on_click="ignore",
                )
        if histogram_csv is not None:
            st.download_button(
                "Download histogram CSV",
                histogram_csv,
                "lab-histogram.csv",
                "text/csv",
                key=f"{key}_hist",
                on_click="ignore",
            )
