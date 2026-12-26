# Sarvam VoiceBench

Automated quality testing for Sarvam's Bulbul text-to-speech models, built for the Sarvam Year-End Hackathon (Beta Testers track).

## How it works
Test text -> Bulbul speaks it -> Saaras v4 transcribes it -> checks run -> failures get a report.

- Character error rate between the input and the transcript
- Audio checks: silence, clipping, long pauses, cut-off endings
- Total request latency and, with `--repeats`, variation in duration
- Break Bulbul: generated Hinglish, number and emotion cases
- Dashboard with audio playback and human ratings

## Setup
    pip install -U -r requirements.txt
    python voicebench.py --mock        # offline check, no key

Fill in `.env` with your `SARVAM_API_KEY`. For v4 Pro, also fill in `BULBUL_PRO_MODEL` and `BULBUL_PRO_SPEAKER`. Never commit this file.

## Run
    python voicebench.py --model flash
    python voicebench.py --model pro
    python voicebench.py --model pro --break-bulbul --count 100
    streamlit run dashboard.py

## Limits
- A "review" result needs listening: speech-to-text may be the source of the error.
- Automatic checks do not judge emotion.
- Latency is the full request, not time to first audio.

## Status
Early version. Findings will be added after real runs.

## More options
    python voicebench.py --model pro --llm --count 20            # cases from Sarvam 105B
    python voicebench.py --model flash --cases runs/<pro run>/cases.json   # same cases on Flash
    streamlit run compare.py                                     # blind Flash vs Pro test
    python -m unittest                                           # offline tests