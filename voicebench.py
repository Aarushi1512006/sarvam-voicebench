"""Sarvam VoiceBench runner.  python voicebench.py --model flash|pro [--break-bulbul] [--mock]"""
import argparse, base64, io, json, os, random, re, time, unicodedata
from pathlib import Path
import numpy as np
import soundfile as sf
from dotenv import load_dotenv
from dotenv import load_dotenv
from jiwer import cer

load_dotenv()

load_dotenv(Path(__file__).with_name(".env"))

# text, language, category, extra accepted transcripts
CASES = [
    ("आपका बिल ₹500 है।", "hi-IN", "numbers", ["आपका बिल 500 रुपये है"]),
    ("मेरा flight कल सुबह है, please reminder लगा दो।", "hi-IN", "hinglish", []),
    ("Dr. Meena will see you at 4:30 pm on 12 January.", "en-IN", "dates", ["Doctor Meena will see you at 4:30 pm on 12 January"]),
    ("Your OTP is 4 0 7 2. Do not share it.", "en-IN", "numbers", ["Your OTP is 4072 do not share it"]),
    ("अरे वाह! आपने तो कमाल कर दिया!", "hi-IN", "emotion", []),
    ("मुझे थोड़ा डर लग रहा है।", "hi-IN", "emotion", []),
]

CASES += [(t, "en-IN", "tags", []) for t in [
    "<happy>You got the job!", "<sad>I have to leave tonight.", "<angry>You broke it again.",
    "<fear>The door is open. I locked it!", "<confused>Wait, was that today?", "<whisper>Don't wake them up.",
    "<shout>Watch out for the car!", "That was so silly. [LAUGH]", "I can't believe he's gone. [CRY]",
    "Fine, we'll do it your way. [SIGH]", "Well, [COUGH] that was awkward."]]

def strip_tags(t):
    return " ".join(re.sub(r"</?[a-z]+>|\[[A-Z]+\]", " ", t).split())

def break_cases(n=30, seed=7):
    r, out = random.Random(seed), []
    names = ["Aarav", "Ishita", "Qureshi", "Venkatesh"]
    for i in range(n):
        amt, name = r.randint(1000, 999999), r.choice(names)
        out.append(r.choice([
            (f"{name} जी, आपका ₹{amt:,} का payment pending है।", "hi-IN", "hinglish", [f"{name} जी आपका {amt} रुपये का payment pending है"]),
            (f"Order {amt} ships on {r.randint(1,28)}/0{r.randint(1,9)}/2027.", "en-IN", "numeric-date", []),
            (f"<shout>क्या?! {name}, तुम सच में {amt} km चले??", "hi-IN", "emotion", []),
        ]))
    return out

def parse_cases(raw):
    """Keep only well-formed, short Hindi/English cases from a model reply."""
    found = re.search(r"\[.*\]", raw or "", re.S)
    out = []
    for c in json.loads(found.group()) if found else []:
        if isinstance(c, dict) and c.get("lang") in ("hi-IN", "en-IN") and 0 < len(str(c.get("text", ""))) <= 200:
            out.append((c["text"], c["lang"], "llm", []))
    return out

def llm_cases(client, n):
    prompt = (f"Write {n} short sentences that are hard for text-to-speech: Hinglish, Indian names, amounts, "
              "abbreviations, tongue twisters. Write Hindi words in Devanagari. Return only a JSON array of "
              'objects like {"text": "...", "lang": "hi-IN"}; lang is hi-IN or en-IN.')
    res = client.chat.completions(model="sarvam-105b", reasoning_effort="low", max_tokens=4000,
                                  messages=[{"role": "user", "content": prompt}])
    cases = parse_cases(res.choices[0].message.content)[:n]
    if not cases:
        raise SystemExit("Sarvam 105B returned no usable cases. Try again or use a smaller --count.")
    return cases

def norm(t):
    t = unicodedata.normalize("NFC", strip_tags(t)).lower()
    t = re.sub(r"(?<=\d),(?=\d)", "", t)
    t = "".join(" " if unicodedata.category(c)[0] in "PS" else c for c in t)
    return " ".join(t.split())

class Sarvam:
    def __init__(self, model):
        from sarvamai import SarvamAI
        self.client = SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"], timeout=90)
        if model == "pro":
            self.model = os.environ.get("BULBUL_PRO_MODEL") or "bulbul:v4-pro"
            self.speaker = os.environ.get("BULBUL_PRO_SPEAKER") or "shubh_enhi_ads"
        else:
            self.model, self.speaker = "bulbul:v4-flash", "shubh_enhi_ads"

    def speak(self, text, lang):
        res = self.client.text_to_speech.convert(text=text, language_code=lang, model=self.model, speaker=self.speaker,
                                                 request_options={"max_retries": 3})
        self.warnings = [str(w) for w in (getattr(res, "warnings", None) or [])]
        self.request_id = getattr(res, "request_id", None)
        return base64.b64decode(res.audios[0])

    def hear(self, path, lang):
        with open(path, "rb") as f:
            return self.client.speech_to_text.transcribe(file=f, model="saaras:v4", mode="codemix", language_code=lang).transcript

class Mock:
    """Offline plumbing test: a beep, with a transcript copied from the input."""
    model = "mock"
    def speak(self, text, lang):
        t = np.linspace(0, 1, 16000, False)
        b = io.BytesIO()
        sf.write(b, 0.3 * np.sin(2 * np.pi * 220 * t) * np.hanning(t.size), 16000, format="WAV")
        self.last = text
        return b.getvalue()
    def hear(self, path, lang):
        return self.last

def audio_checks(path):
    y, sr = sf.read(path)
    y = y.mean(axis=1) if y.ndim > 1 else y
    hop = max(1, sr // 50)
    loud = np.array([np.sqrt(np.mean(y[i:i+hop]**2)) > 0.01 for i in range(0, len(y), hop)])
    idx = np.flatnonzero(loud)
    gap = float((np.diff(idx).max() - 1) * hop / sr) if len(idx) > 1 else 0.0
    issues = []
    if not len(idx): issues.append("silent audio")
    if np.mean(np.abs(y) > 0.99) > 0.001: issues.append("clipping")
    if gap > 1.2: issues.append(f"pause of {gap:.1f}s")
    if np.sqrt(np.mean(y[-hop:]**2)) > 0.08: issues.append("ending may be cut off")
    return round(len(y) / sr, 2), issues

def run(tts, cases, out, repeats=1):
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for n, (text, lang, cat, variants) in enumerate(cases):
        row = {"id": f"{cat}-{n:03d}", "text": text, "lang": lang, "category": cat, "model": tts.model}
        try:
            durations = []
            for k in range(repeats):
                t0 = time.perf_counter()
                audio = tts.speak(text if "pro" in tts.model else strip_tags(text), lang)
                latency = time.perf_counter() - t0
                path = out / f"{row['id']}-{k}.wav"
                path.write_bytes(audio)
                dur, issues = audio_checks(path)
                durations.append(dur)
                if k == 0:
                    row.update(audio=str(path), latency_s=round(latency, 2), duration_s=dur, issues=issues)
                    row["heard"] = tts.hear(path, lang)
                    row["request_id"] = getattr(tts, "request_id", None)
                    row["issues"] += getattr(tts, "warnings", [])
                    tags = re.findall(r"[<\[]([A-Za-z]+)[>\]]", text)
                    if any(w.lower() in norm(row["heard"]).split() and w.lower() not in norm(text).split() for w in tags):
                        row["issues"].append("tag may be read aloud")
            row["cer"] = round(min(cer(norm(v), norm(row["heard"])) for v in [text, *variants]), 3)
            row["variation"] = round(float(np.std(durations) / (np.mean(durations) or 1)), 3)
            row["status"] = "review" if row["cer"] > 0.1 or row["issues"] or row["variation"] > 0.15 else "pass"
        except Exception as e:
            row.update(status="error", issues=[f"{type(e).__name__}: {e}"])
        rows.append(row)
        print(row["id"], row["status"])
        (out / "results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    return rows

def failure_reports(rows, out, model_flag):
    for r in (r for r in rows if r["status"] != "pass"):
        (out / f"{r['id']}.md").write_text(
            f"# {r['id']} ({r['model']})\n\nInput: {r['text']}\nLanguage: {r['lang']}\n"
            f"Heard: {r.get('heard', '-')}\nCER: {r.get('cer', '-')}\nIssues: {r['issues']}\nAudio: {r.get('audio', '-')}\n\n"
            f"Reproduce: send the input above with `--model {model_flag}`.\n"
            "Confirmed by listening: [ ]\n", encoding="utf-8")

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--model", choices=["flash", "pro"], default="flash")
    p.add_argument("--break-bulbul", action="store_true")
    p.add_argument("--count", type=int, default=30)
    p.add_argument("--repeats", type=int, default=1)
    p.add_argument("--mock", action="store_true")
    p.add_argument("--llm", action="store_true", help="generate cases with Sarvam 105B")
    p.add_argument("--cases", help="reuse cases.json from an earlier run")
    a = p.parse_args()
    tts = Mock() if a.mock else Sarvam(a.model)
    out = Path("runs") / f"{'mock' if a.mock else a.model}-{time.strftime('%m%d-%H%M%S')}"
    if a.cases:
        cases = json.loads(Path(a.cases).read_text(encoding="utf-8"))
    elif a.llm:
        if a.mock:
            p.error("--llm needs a real API key, so it cannot be used with --mock")
        cases = llm_cases(tts.client, a.count)
    else:
        cases = break_cases(a.count) if a.break_bulbul else CASES
    out.mkdir(parents=True, exist_ok=True)
    (out / "cases.json").write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")
    rows = run(tts, cases, out, a.repeats)
    failure_reports(rows, out, a.model)
    print("Saved to", out)