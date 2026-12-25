# Sarvam VoiceBench

```
pip install -U -r requirements.txt
python voicebench.py --mock                 # offline check, no key
export SARVAM_API_KEY=...                   # PowerShell: $env:SARVAM_API_KEY="..."
python voicebench.py --model flash
export BULBUL_PRO_MODEL=... BULBUL_PRO_SPEAKER=...   # from the client guide
python voicebench.py --model pro
python voicebench.py --model pro --break-bulbul --count 100
streamlit run dashboard.py
```

"review" means listen to the clip: the error may be from speech-to-text, not the voice.
Latency is the full REST request, not time to first audio.
