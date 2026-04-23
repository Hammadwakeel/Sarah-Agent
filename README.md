# HER-AI: Sarah — M1 Production

**Stack:** Telnyx → LiveKit SIP → AssemblyAI STT → Claude Sonnet → Cartesia Sonic 3  
**Phone:** +1 (864) 788-0130  
**Voice:** Caroline (Southern Guide) — Sonic 3  

---

## Launch Sequence (3 steps)

### Step 1 — Install
```bash
cd Sarah-Agent
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### Step 2 — Run SIP setup (once only)
```bash
python setup_sip.py
```
This wires Telnyx → LiveKit automatically.

### Step 3 — Test all APIs
```bash
python test_all.py
```
All 5 must pass. A `sarah_voice.wav` is saved — play it to hear Sarah's voice.

### Step 4 — Start Sarah
```bash
python agent.py start # for deployment

#or 

python terminal_agent.py console # for testing in terminal
```

### Step 5 — Call the number
```
+1 (864) 788-0130
```
Sarah answers in ~2 seconds.

---

## Files

| File | Purpose |
|------|---------|
| `agent.py` | Sarah — full M1 agent |
| `setup_sip.py` | Wires Telnyx → LiveKit SIP (run once) |
| `test_all.py` | Validates all 5 APIs before going live |
| `.env` | All credentials (filled in) |
| `requirements.txt` | Python dependencies |

---

## M1 Checklist

- [ ] `pip install -r requirements.txt` succeeded
- [ ] `python setup_sip.py` completed
- [ ] `python test_all.py` shows 5/5 pass
- [ ] `sarah_voice.wav` sounds human
- [ ] `python agent.py start` running
- [ ] Called +18647880130 — Sarah answered 

---

## Troubleshooting

| Issue | Fix |
|-------|-----|
| Call goes to voicemail | Re-run `setup_sip.py`, check Telnyx portal number connection |
| `cartesia` import error | `pip install "livekit-agents[cartesia]"` |
| `anthropic` import error | `pip install "livekit-agents[anthropic]"` |
| Sarah cuts seller off | Increase `min_silence_duration` in agent.py (try 0.9) |
| Audio choppy | Check internet connection — Cartesia needs stable connection |
| 401 on LiveKit | Double-check `LIVEKIT_API_SECRET` in .env |
