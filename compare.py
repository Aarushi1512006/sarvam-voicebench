"""Flash vs Pro comparison.  streamlit run compare.py"""
import hashlib, json
from pathlib import Path
import streamlit as st

def load(p, default):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default

st.set_page_config(page_title="VoiceBench Compare", layout="wide")
st.title("Compare two runs")
runs = sorted(p.parent for p in Path("runs").glob("*/results.json"))
if len(runs) < 2:
    st.info("Two runs are needed, for example one with --model flash and one with --model pro.")
    st.stop()
a = st.selectbox("Run A", runs, index=0, format_func=lambda p: p.name)
b = st.selectbox("Run B", runs, index=1, format_func=lambda p: p.name)
if a == b:
    st.warning("Pick two different runs.")
    st.stop()
if "mock" in a.name + b.name:
    st.warning("Mock runs are not Bulbul results.")
ra = {r["text"]: r for r in load(a / "results.json", [])}
rb = {r["text"]: r for r in load(b / "results.json", [])}
shared = [t for t in ra if t in rb]
if not shared:
    st.error("These runs have no test text in common.")
    st.stop()

st.subheader("Automatic checks on shared cases")
for col, name, rows in zip(st.columns(2), [a.name, b.name], [ra, rb]):
    col.metric(f"Passed: {name}", f"{sum(rows[t]['status'] == 'pass' for t in shared)} / {len(shared)}")

st.subheader("Blind listening test")
i = st.number_input("Case", 1, len(shared), 1) - 1
text = shared[i]
st.write(text)
swap = int(hashlib.sha256(text.encode()).hexdigest(), 16) % 2
pair = [(a.name, ra[text]), (b.name, rb[text])]
if swap: pair.reverse()
for col, label, (_, row) in zip(st.columns(2), ["Clip 1", "Clip 2"], pair):
    col.write(label)
    if row.get("audio"): col.audio(row["audio"])
    else: col.write("No audio")
listener = st.text_input("Listener name").strip()
votes_file = Path("runs") / f"votes-{a.name}-vs-{b.name}.json"
votes = load(votes_file, {})
for col, label, winner in zip(st.columns(3), ["Clip 1 is better", "Clip 2 is better", "No difference"],
                              [pair[0][0], pair[1][0], "tie"]):
    if col.button(label, disabled=not listener):
        votes[f"{listener}|{text}"] = winner
        votes_file.write_text(json.dumps(votes, ensure_ascii=False), encoding="utf-8")
        st.success("Vote saved")
tally = {k: list(votes.values()).count(k) for k in [a.name, b.name, "tie"]}
if st.checkbox("Reveal results (after listening)"):
    st.write(tally)

st.subheader("Feedback report")
lines = ["# VoiceBench findings", "", f"Runs: {a.name} and {b.name}", f"Shared cases: {len(shared)}",
         f"Blind votes: {tally}", "", "## Failures confirmed by listening"]
found = 0
for run, rows in [(a, ra), (b, rb)]:
    ratings = load(run / "ratings.json", {})
    for r in rows.values():
        if ratings.get(r["id"]) == "wrong":
            found += 1
            lines += ["", f"### {r['id']} ({r['model']})", f"- Input: {r['text']}",
                      f"- Heard by speech-to-text: {r.get('heard', '-')}", f"- Audio: {r.get('audio', '-')}"]
if not found:
    lines.append("\nNone marked yet. Rate clips in dashboard.py first.")
st.download_button("Download report", "\n".join(lines), "findings.md")