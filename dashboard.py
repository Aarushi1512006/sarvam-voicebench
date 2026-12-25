import json
from pathlib import Path
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Sarvam VoiceBench", layout="wide")
st.title("Sarvam VoiceBench")
runs = sorted(Path("runs").glob("*/results.json"), key=lambda p: p.stat().st_mtime, reverse=True)
if not runs:
    st.info("No runs yet. Start with: python voicebench.py --mock")
    st.stop()
path = st.selectbox("Run", runs, format_func=lambda p: p.parent.name)
if path.parent.name.startswith("mock"):
    st.warning("Mock run: beeps and copied transcripts. These are not Bulbul results.")
df = pd.DataFrame(json.loads(path.read_text(encoding="utf-8")))
for col in ["cer", "latency_s", "heard", "audio"]:
    if col not in df: df[col] = None
a, b, c = st.columns(3)
a.metric("Passed", f"{(df.status == 'pass').sum()} / {len(df)}")
b.metric("Mean character error", "-" if df.cer.isna().all() else f"{df.cer.mean():.1%}")
c.metric("Median total latency", "-" if df.latency_s.isna().all() else f"{df.latency_s.median():.2f}s")
st.dataframe(df[["id", "category", "status", "cer", "latency_s", "text"]], hide_index=True)
row = df[df.id == st.selectbox("Case", df.id)].iloc[0]
st.write("**Input:**", row.text)
st.write("**Heard:**", row.heard or "-")
st.write("**Issues:**", ", ".join(row.issues) or "none")
if isinstance(row.audio, str): st.audio(row.audio)
file = path.parent / "ratings.json"
ratings = json.loads(file.read_text()) if file.exists() else {}
for col, label, value in zip(st.columns(2), ["Sounds right", "Sounds wrong"], ["right", "wrong"]):
    if col.button(label):
        ratings[row.id] = value
        file.write_text(json.dumps(ratings))
if ratings:
    status = dict(zip(df.id, df.status))
    agree = sum((status.get(i) == "pass") == (v == "right") for i, v in ratings.items())
    st.write(f"Automatic checks agree with your ratings on {agree} of {len(ratings)} clips.")
