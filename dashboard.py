import difflib
import html
import json
import os
import subprocess
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import soundfile as sf
import streamlit as st
from voicebench import norm

st.set_page_config(page_title="Sarvam VoiceBench", layout="wide")
st.title("Sarvam VoiceBench")
st.caption("Find where Bulbul breaks, hear it, and report it.")
st.markdown("""<style>
[data-testid="stMetric"]{border:1px solid rgba(128,128,128,.35);border-radius:12px;padding:14px}
.box{border:1px solid rgba(128,128,128,.35);border-radius:12px;padding:12px;margin-bottom:12px;font-size:1.1rem}
.diff{background:rgba(239,68,68,.35);border-radius:4px;padding:0 3px}
</style>""", unsafe_allow_html=True)

with st.expander("Break Bulbul", expanded=not any(Path("runs").glob("*/results.json"))):
    model = st.radio("Model", ["pro", "flash", "mock"], horizontal=True)
    count = st.number_input("Number of cases", 1, 100, 5)
    llm = st.checkbox("Write cases with Sarvam 105B", disabled=model == "mock")
    if st.button("Break Bulbul", type="primary"):
        cmd = [sys.executable, str(Path(__file__).with_name("voicebench.py")), "--count", str(count),
               "--mock" if model == "mock" else f"--model={model}",
               "--llm" if llm and model != "mock" else "--break-bulbul"]
        with st.spinner("Running. This uses API credits unless you chose mock."):
            done = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        if done.returncode:
            st.error(done.stderr[-1500:])
        else:
            st.success(done.stdout.strip().splitlines()[-1] + ". Newest run is selected below.")
runs = sorted(Path("runs").glob("*/results.json"), key=lambda p: p.stat().st_mtime, reverse=True)
if not runs:
    st.info("No runs yet. Open Break Bulbul above to start one.")
    st.stop()
path = st.selectbox("Run", runs, key=f"run-{runs[0].parent.name}", format_func=lambda p: p.parent.name)
if path.parent.name.startswith("mock"):
    st.warning("Mock run: beeps and copied transcripts. These are not Bulbul results.")
df = pd.DataFrame(json.loads(path.read_text(encoding="utf-8")))
for col in ["cer", "latency_s", "heard", "audio"]:
    if col not in df: df[col] = None
file = path.parent / "ratings.json"
ratings = json.loads(file.read_text()) if file.exists() else {}
status = dict(zip(df.id, df.status))

a, b, c, d, e = st.columns(5)
a.metric("Passed", f"{(df.status == 'pass').sum()} / {len(df)}")
b.metric("To review or errored", int((df.status != "pass").sum()))
c.metric("Character error", "-" if df.cer.isna().all() else f"{df.cer.mean():.1%}")
d.metric("Median latency", "-" if df.latency_s.isna().all() else f"{df.latency_s.median():.2f}s")
agree = sum((status.get(i) == "pass") == (v == "right") for i, v in ratings.items())
e.metric("Checks match your ear", f"{agree} / {len(ratings)}" if ratings else "Not rated")

results, detail = st.columns([1, 1], gap="large")
with results:
    st.subheader("Needs attention by category")
    st.bar_chart(df.assign(flagged=df.status != "pass").groupby("category").flagged.sum())
    only = st.toggle("Show only flagged cases")
    view = df[df.status != "pass"] if only else df
    view = view.sort_values("status", key=lambda s: s == "pass", kind="stable")
    if view.empty:
        st.success("Nothing flagged by the automatic checks. Still listen to some clips.")
        st.stop()
    st.dataframe(view[["id", "status", "cer", "latency_s", "text"]], hide_index=True)

with detail:
    st.subheader("Listen and judge")
    row = view[view.id == st.selectbox("Case", view.id)].iloc[0]
    st.markdown(f"**{row.status.upper()}** · {row.category} · {row.model}")
    heard = row.heard if isinstance(row.heard, str) else ""
    said, got = norm(row.text).split(), norm(heard).split()
    marked = []
    for op, _, _, j1, j2 in difflib.SequenceMatcher(None, said, got).get_opcodes():
        words = html.escape(" ".join(got[j1:j2]))
        if words: marked.append(words if op == "equal" else f'<span class="diff">{words}</span>')
    st.write("Input")
    st.markdown(f'<div class="box">{html.escape(row.text)}</div>', unsafe_allow_html=True)
    st.write("Speech-to-text heard (differences highlighted, missing words not shown)")
    st.markdown(f'<div class="box">{" ".join(marked) or "-"}</div>', unsafe_allow_html=True)
    if row["issues"]: st.error(", ".join(row["issues"]))
    if isinstance(row.audio, str) and Path(row.audio).exists():
        st.audio(row.audio)
        y, _ = sf.read(row.audio)
        y = y.mean(axis=1) if y.ndim > 1 else y
        st.line_chart([float(np.abs(x).max()) for x in np.array_split(y, min(300, len(y)))], height=140)
    for col, label, value in zip(st.columns(2), ["Sounds right", "Sounds wrong"], ["right", "wrong"]):
        if col.button(label, use_container_width=True):
            ratings[row.id] = value
            file.write_text(json.dumps(ratings))
            st.rerun()
    if row.id in ratings: st.info(f"You rated this: sounds {ratings[row.id]}")