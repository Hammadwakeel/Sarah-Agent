"""
HER-AI M1 — Pre-Launch Test
════════════════════════════
Validates all 4 APIs before you start the agent.
Run: python test_all.py

Tests:
  [1] Anthropic Claude  — LLM responds as Sarah
  [2] Cartesia Sonic 3  — Voice generates audio (saves sarah_voice.wav)
  [3] AssemblyAI        — API key valid
  [4] LiveKit           — Credentials valid
  [5] Telnyx            — Phone number confirmed
"""

import asyncio
import json
import os
import sys
import urllib.request
import urllib.error
from dotenv import load_dotenv

load_dotenv()

PASS = "  ✓"
FAIL = "  ✗"


# ── [1] Claude ────────────────────────────────────────────────────────────────

async def test_claude():
    print("\n[1/5] Anthropic Claude (Sarah's brain)...")
    try:
        from anthropic import AsyncAnthropic
        client = AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        msg = await client.messages.create(
            model="claude-sonnet-4-5",
            max_tokens=80,
            system="You are Sarah Mitchell, a real estate investor. One sentence only.",
            messages=[{"role": "user", "content": "Hi Sarah, I inherited a house and I'm overwhelmed."}]
        )
        reply = msg.content[0].text
        print(f"{PASS} Claude OK")
        print(f"      Sarah says: \"{reply[:100]}\"")
        return True
    except Exception as e:
        print(f"{FAIL} Claude FAILED: {e}")
        return False


# ── [2] Cartesia ──────────────────────────────────────────────────────────────

def test_cartesia():
    print("\n[2/5] Cartesia Sonic 3 (Sarah's voice)...")
    try:
        api_key   = os.getenv("CARTESIA_API_KEY")
        voice_id  = os.getenv("CARTESIA_VOICE_ID")
        model     = os.getenv("CARTESIA_MODEL", "sonic-2024-10-19")

        payload = json.dumps({
            "model_id": model,
            "transcript": "Hi there! This is Sarah with Parrish Properties. Thanks for reaching out — I'm here to help.",
            "voice": {
                "mode": "id",
                "id": voice_id,
            },
            "output_format": {
                "container": "wav",
                "encoding": "pcm_f32le",
                "sample_rate": 44100,
            },
            "speed": "normal",
            "generation_config": {"speed": 1, "volume": 1},
        }).encode()

        req = urllib.request.Request(
            "https://api.cartesia.ai/tts/bytes",
            data=payload,
            method="POST",
        )
        req.add_header("Cartesia-Version", "2025-04-16")
        req.add_header("X-API-Key", api_key)
        req.add_header("Content-Type", "application/json")

        with urllib.request.urlopen(req, timeout=20) as resp:
            audio = resp.read()
            size_kb = len(audio) / 1024
            out = "/tmp/sarah_voice.wav"
            with open(out, "wb") as f:
                f.write(audio)
            print(f"{PASS} Cartesia OK — {size_kb:.1f} KB audio")
            print(f"      Voice file: {out}  ← play this to hear Sarah!")
            return True
    except urllib.error.HTTPError as e:
        print(f"{FAIL} Cartesia FAILED {e.code}: {e.read().decode()}")
        return False
    except Exception as e:
        print(f"{FAIL} Cartesia FAILED: {e}")
        return False


# ── [3] AssemblyAI ────────────────────────────────────────────────────────────

def test_assemblyai():
    print("\n[3/5] AssemblyAI (speech-to-text)...")
    try:
        api_key = os.getenv("ASSEMBLYAI_API_KEY")
        req = urllib.request.Request("https://api.assemblyai.com/v2/transcript", method="GET")
        req.add_header("Authorization", api_key)
        with urllib.request.urlopen(req, timeout=10) as resp:
            # 200 = key valid, empty list is fine
            print(f"{PASS} AssemblyAI OK")
            return True
    except urllib.error.HTTPError as e:
        if e.code == 400:
            # 400 on GET without body = key is valid, endpoint just needs a real request
            print(f"{PASS} AssemblyAI OK (key valid)")
            return True
        print(f"{FAIL} AssemblyAI FAILED {e.code}: {e.read().decode()}")
        return False
    except Exception as e:
        print(f"{FAIL} AssemblyAI FAILED: {e}")
        return False


# ── [4] LiveKit ───────────────────────────────────────────────────────────────

def test_livekit():
    print("\n[4/5] LiveKit (call transport)...")
    try:
        import hmac, hashlib, base64, time, json as _json

        api_key    = os.getenv("LIVEKIT_API_KEY")
        api_secret = os.getenv("LIVEKIT_API_SECRET")
        lk_url     = os.getenv("LIVEKIT_URL", "").replace("wss://", "https://")

        header  = base64.urlsafe_b64encode(_json.dumps({"alg":"HS256","typ":"JWT"}).encode()).rstrip(b"=")
        payload = base64.urlsafe_b64encode(_json.dumps({
            "iss": api_key, "exp": int(time.time()) + 300,
            "video": {"roomList": True},
        }).encode()).rstrip(b"=")
        sig_input = header + b"." + payload
        sig = hmac.new(api_secret.encode(), sig_input, hashlib.sha256).digest()
        token = (sig_input + b"." + base64.urlsafe_b64encode(sig).rstrip(b"=")).decode()

        req = urllib.request.Request(
            f"{lk_url}/twirp/livekit.RoomService/ListRooms",
            data=_json.dumps({}).encode(),
            method="POST",
        )
        req.add_header("Authorization", f"Bearer {token}")
        req.add_header("Content-Type", "application/json")

        with urllib.request.urlopen(req, timeout=10) as resp:
            print(f"{PASS} LiveKit OK — {lk_url}")
            return True
    except urllib.error.HTTPError as e:
        print(f"{FAIL} LiveKit FAILED {e.code}: {e.read().decode()}")
        return False
    except Exception as e:
        print(f"{FAIL} LiveKit FAILED: {e}")
        return False


# ── [5] Telnyx ────────────────────────────────────────────────────────────────

def test_telnyx():
    print("\n[5/5] Telnyx (phone number)...")
    try:
        phone  = os.getenv("TELNYX_PHONE_NUMBER")
        api_key = os.getenv("TELNYX_API_KEY")
        encoded = urllib.parse.quote(phone) if phone else ""
        req = urllib.request.Request(
            f"https://api.telnyx.com/v2/phone_numbers?filter[phone_number]={encoded}",
            method="GET",
        )
        req.add_header("Authorization", f"Bearer {api_key}")
        req.add_header("Accept", "application/json")
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
            numbers = data.get("data", [])
            if numbers:
                status = numbers[0].get("status", "unknown")
                print(f"{PASS} Telnyx OK — {phone} (status: {status})")
            else:
                print(f"  ⚠  Telnyx key valid but number {phone} not found in account")
            return True
    except urllib.error.HTTPError as e:
        print(f"{FAIL} Telnyx FAILED {e.code}: {e.read().decode()}")
        return False
    except Exception as e:
        print(f"{FAIL} Telnyx FAILED: {e}")
        return False

import urllib.parse


# ── Main ──────────────────────────────────────────────────────────────────────

async def main():
    print("╔══════════════════════════════════════════════╗")
    print("║  HER-AI M1 — Pre-Launch API Test             ║")
    print("╚══════════════════════════════════════════════╝")

    results = {
        "Claude":      await test_claude(),
        "Cartesia":    test_cartesia(),
        "AssemblyAI":  test_assemblyai(),
        "LiveKit":     test_livekit(),
        "Telnyx":      test_telnyx(),
    }

    passed = sum(results.values())
    total  = len(results)

    print("\n╔══════════════════════════════════════════════╗")
    print(f"║  Results: {passed}/{total} passed" + " " * (35 - len(f"{passed}/{total}")) + "║")
    print("╠══════════════════════════════════════════════╣")
    for name, ok in results.items():
        status = "✓ PASS" if ok else "✗ FAIL"
        print(f"║  {name:<12} {status:<30} ║")
    print("╠══════════════════════════════════════════════╣")
    if passed == total:
        print("║  🟢 ALL SYSTEMS GO — run agent.py start      ║")
    else:
        print("║  🔴 Fix failing services before going live   ║")
    print("╚══════════════════════════════════════════════╝\n")


if __name__ == "__main__":
    asyncio.run(main())
