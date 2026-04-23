"""
HER-AI M1 — Telnyx SIP Trunk Setup  (v3 — fixed dispatch rule + Telnyx FQDN)
══════════════════════════════════════════════════════════════════════════════
Wires +18647880130 → LiveKit SIP → Sarah agent

Run ONCE (idempotent — safe to re-run):
    python setup_sip.py

Fixes vs original:
  • livekit-api 1.x: ListSIPInboundTrunk to detect existing trunk (no conflict)
  • livekit-api 1.x: dispatch rule type at top-level, not nested under "rule"
  • Telnyx: /sip_connections doesn't exist → use /fqdn_connections + /fqdns
"""

import json
import os
import sys
import urllib.request
import urllib.error
import urllib.parse
import time
import hmac
import hashlib
import base64
from dotenv import load_dotenv

load_dotenv()

LIVEKIT_URL        = os.getenv("LIVEKIT_URL", "").replace("wss://", "https://")
LIVEKIT_API_KEY    = os.getenv("LIVEKIT_API_KEY")
LIVEKIT_API_SECRET = os.getenv("LIVEKIT_API_SECRET")
TELNYX_API_KEY     = os.getenv("TELNYX_API_KEY")
TELNYX_PHONE       = os.getenv("TELNYX_PHONE_NUMBER")  # +18647880130

# Derived from wss://her-ai-project-8p1gwi1d.livekit.cloud
LIVEKIT_SIP_HOST = "her-ai-project-8p1gwi1d.sip.livekit.cloud"


# ── LiveKit JWT ────────────────────────────────────────────────────────────────

def make_livekit_token() -> str:
    header = base64.urlsafe_b64encode(
        json.dumps({"alg": "HS256", "typ": "JWT"}).encode()
    ).rstrip(b"=")
    payload = base64.urlsafe_b64encode(
        json.dumps({
            "iss": LIVEKIT_API_KEY,
            "exp": int(time.time()) + 600,
            "nbf": int(time.time()),
            "video": {"roomCreate": True, "roomAdmin": True},
            "sip":   {"admin": True, "call": True},
        }).encode()
    ).rstrip(b"=")
    sig_input = header + b"." + payload
    sig = hmac.new(LIVEKIT_API_SECRET.encode(), sig_input, hashlib.sha256).digest()
    return (sig_input + b"." + base64.urlsafe_b64encode(sig).rstrip(b"=")).decode()


# ── HTTP helpers ───────────────────────────────────────────────────────────────

def lk_post(path: str, body: dict) -> dict | None:
    url  = f"{LIVEKIT_URL}{path}"
    data = json.dumps(body).encode()
    req  = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", f"Bearer {make_livekit_token()}")
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            parsed = json.loads(r.read())
            print(f"  [debug] {json.dumps(parsed)[:300]}")
            return parsed
    except urllib.error.HTTPError as e:
        print(f"  ✗ LiveKit HTTP {e.code}: {e.read().decode()}")
        return None
    except Exception as e:
        print(f"  ✗ LiveKit error: {e}")
        return None


def telnyx(method: str, path: str, body: dict = None) -> dict | None:
    url  = f"https://api.telnyx.com/v2{path}"
    data = json.dumps(body).encode() if body else None
    req  = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {TELNYX_API_KEY}")
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        print(f"  ✗ Telnyx HTTP {e.code}: {e.read().decode()}")
        return None
    except Exception as e:
        print(f"  ✗ Telnyx error: {e}")
        return None


# ── Step 1: LiveKit Inbound Trunk (idempotent) ────────────────────────────────

def step1_livekit_trunk() -> str | None:
    print("\n[1/4] LiveKit SIP Inbound Trunk...")

    listing = lk_post("/twirp/livekit.SIP/ListSIPInboundTrunk", {})
    if listing is None:
        # None means HTTP error (401/403/5xx) — do NOT fall through to Create.
        # A 401 here means wrong API key or secret. Check your .env:
        #   LIVEKIT_API_KEY and LIVEKIT_API_SECRET must match your LiveKit project.
        print("  ✗ List call failed — cannot safely proceed (would cause conflict).")
        print("  ✗ If you saw 401: your LIVEKIT_API_KEY/SECRET in .env are wrong.")
        print(f"     Current key: {LIVEKIT_API_KEY}")
        print("     Check https://cloud.livekit.io → Settings → API Keys")
        return None
    for t in listing.get("items", []):
        if TELNYX_PHONE in t.get("numbers", []):
            tid = t.get("sip_trunk_id") or t.get("sid") or t.get("id") or ""
            if tid:
                print(f"  ✓ Reusing existing trunk: {tid}")
                return tid

    # No existing trunk found — safe to create
    result = lk_post("/twirp/livekit.SIP/CreateSIPInboundTrunk", {
        "trunk": {
            "name":              "HER-AI Sarah — Telnyx",
            "numbers":           [TELNYX_PHONE],
            "allowed_addresses": ["sip.telnyx.com", "185.98.234.0/24", "185.98.235.0/24"],
            "krisp_enabled":     True,
        }
    })
    if not result:
        return None

    trunk_obj = result.get("trunk", result)
    tid = trunk_obj.get("sip_trunk_id") or trunk_obj.get("sid") or trunk_obj.get("id") or ""
    if tid:
        print(f"  ✓ Trunk created: {tid}")
        return tid

    print("  ✗ Trunk returned but no ID found")
    return None


# ── Step 2: LiveKit Dispatch Rule (idempotent) ────────────────────────────────

def step2_dispatch_rule(trunk_id: str) -> str | None:
    print("\n[2/4] LiveKit Dispatch Rule...")

    listing = lk_post("/twirp/livekit.SIP/ListSIPDispatchRule", {})
    if listing:
        items = listing.get("items", [])
        if items:
            # LiveKit 1.x returns trunk_ids:[] and name:"" in list response —
            # just reuse the first (and only) rule that exists for this project.
            # There should only ever be one rule for Sarah.
            rid = (items[0].get("sip_dispatch_rule_id")
                   or items[0].get("sid")
                   or items[0].get("id") or "")
            if rid:
                print(f"  ✓ Reusing existing dispatch rule: {rid}")
                return rid

    # LiveKit 1.x: dispatch rule TYPE is at TOP LEVEL of rule object.
    # dispatch_rule_individual = one fresh room per call (correct for voice agents).
    # Nesting it under a "rule" sub-key causes the <nil> 500 error.
    result = lk_post("/twirp/livekit.SIP/CreateSIPDispatchRule", {
        "rule": {
            "name":      "Sarah — Route Inbound Calls",
            "trunk_ids": [trunk_id],
            "dispatch_rule_individual": {
                "room_prefix": "sarah-call-",
                "pin":              "",
            },
        }
    })
    if not result:
        print("  ✗ Failed to create dispatch rule")
        return None

    # In LiveKit 1.x the response is FLAT — sip_dispatch_rule_id is at top level
    rule_obj = result  # NOT result.get("rule", result)
    rid = (
        rule_obj.get("sip_dispatch_rule_id")
        or rule_obj.get("sid")
        or rule_obj.get("id")
        or ""
    )
    if rid:
        print(f"  ✓ Dispatch rule created: {rid}")
    else:
        print("  ⚠  Created but ID missing — check [debug] above")
    return rid or "see-dashboard"


# ── Step 3: Telnyx FQDN Connection (idempotent) ───────────────────────────────

def step3_telnyx_connection() -> str | None:
    """
    Telnyx routes inbound PSTN calls to an external SIP host via an FQDN connection.
    Correct endpoint: POST /fqdn_connections  (NOT /sip_connections — that 404s)
    Then attach the LiveKit SIP hostname via POST /fqdns.
    """
    print("\n[3/4] Telnyx FQDN Connection → LiveKit...")

    existing = telnyx("GET", "/fqdn_connections?page[size]=20")
    if existing and existing.get("data"):
        for conn in existing["data"]:
            name = conn.get("connection_name", "")
            if "her-ai" in name.lower() or "sarah" in name.lower():
                cid = conn.get("id", "")
                print(f"  ✓ Reusing existing FQDN connection: {cid}")
                return cid

    result = telnyx("POST", "/fqdn_connections", {
        "connection_name":                       "HER-AI Sarah",
        "active":                                True,
        "transport_protocol":                    "UDP",
        "default_on_hold_comfort_noise_enabled": False,
        "dtmf_type":                             "RFC 2833",
        "encode_contact_header_enabled":          False,
        "onnet_t38_passthrough_enabled":          False,
        "inbound": {
            "ani_number_format":      "E.164",
            "dnis_number_format":     "e164",
            "codecs":                 ["G722", "G711U", "G711A"],
            "channel_limit":          10,
            "generate_ringback_tone": False,
            "prack_enabled":          False,
            "sip_region":             "US",
            "timeout_1xx_secs":       3,
            "timeout_2xx_secs":       90,
        },
        "outbound": {
            "channel_limit":          10,
            "generate_ringback_tone": False,
            "localization":           "US",
        },
        "rtcp_settings": {
            "port":                  "rtp+1",
            "capture_enabled":       False,
            "report_frequency_secs": 5,
        },
    })

    if not (result and result.get("data")):
        print("  ✗ FQDN connection creation failed — see error above")
        return None

    cid = result["data"].get("id", "")
    print(f"  ✓ FQDN connection created: {cid}")

    # Attach LiveKit SIP hostname to the connection
    fqdn_result = telnyx("POST", "/fqdns", {
        "connection_id":  cid,
        "fqdn":           LIVEKIT_SIP_HOST,
        "port":           5060,
        "dns_record_type": "a",
    })
    if fqdn_result and fqdn_result.get("data"):
        print(f"  ✓ FQDN {LIVEKIT_SIP_HOST}:5060 attached")
    else:
        print(f"  ⚠  FQDN attach failed — add {LIVEKIT_SIP_HOST}:5060 manually in Telnyx portal")

    return cid


# ── Step 4: Link phone number to connection ───────────────────────────────────

def step4_link_number(connection_id: str) -> bool:
    print(f"\n[4/4] Linking {TELNYX_PHONE} → FQDN connection...")

    result = telnyx("GET", f"/phone_numbers?filter[phone_number]={urllib.parse.quote(TELNYX_PHONE)}")
    if not result or not result.get("data"):
        print("  ✗ Phone number not found in Telnyx account")
        return False

    number_id = result["data"][0]["id"]
    update = telnyx("PATCH", f"/phone_numbers/{number_id}", {
        "connection_id": connection_id,
    })
    if update and update.get("data"):
        print(f"  ✓ {TELNYX_PHONE} → Sarah's FQDN connection")
        return True

    print("  ✗ Link failed — assign manually in Telnyx portal → Phone Numbers")
    return False


# ── Manual fallback ────────────────────────────────────────────────────────────

def print_manual():
    print("""
╔══════════════════════════════════════════════════════════════╗
║  MANUAL SETUP — complete any steps that failed above         ║
╠══════════════════════════════════════════════════════════════╣
║                                                              ║
║  STEP 1 — LiveKit Inbound Trunk                              ║
║  https://cloud.livekit.io → SIP → Inbound Trunks            ║
║  • Name:    HER-AI Sarah — Telnyx                            ║
║  • Number:  +18647880130                                     ║
║  • Allowed: sip.telnyx.com                                   ║
║                                                              ║
║  STEP 2 — LiveKit Dispatch Rule                              ║
║  https://cloud.livekit.io → SIP → Dispatch Rules            ║
║  • Type:        Individual (one room per call)               ║
║  • Trunk:       select trunk from Step 1                     ║
║  • Room prefix: sarah-call-                                  ║
║                                                              ║
║  STEP 3 — Telnyx FQDN Connection                             ║
║  https://portal.telnyx.com → Connections → FQDN             ║
║  • Name: HER-AI Sarah                                        ║
║  • FQDN: her-ai-project-8p1gwi1d.sip.livekit.cloud          ║
║  • Port: 5060                                                ║
║                                                              ║
║  STEP 4 — Link number                                        ║
║  https://portal.telnyx.com → Phone Numbers                   ║
║  • +18647880130 → assign FQDN connection from Step 3         ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝
""")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    print("╔══════════════════════════════════════════════╗")
    print("║  HER-AI M1 — SIP Setup  (v3)                 ║")
    print("║  Telnyx +18647880130 → LiveKit → Sarah        ║")
    print("╚══════════════════════════════════════════════╝")

    missing = [k for k in [
        "LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET", "TELNYX_API_KEY"
    ] if not os.getenv(k)]
    if missing:
        print(f"\n✗ Missing env vars: {', '.join(missing)}")
        sys.exit(1)

    print(f"\n  LiveKit URL : {LIVEKIT_URL}")
    print(f"  LK API Key  : {LIVEKIT_API_KEY[:8]}...")
    print(f"  Telnyx Phone: {TELNYX_PHONE}")

    trunk_id = step1_livekit_trunk()
    if not trunk_id:
        print("\n✗ Cannot proceed without a trunk ID.")
        print_manual()
        sys.exit(1)

    rule_id = step2_dispatch_rule(trunk_id)
    conn_id = step3_telnyx_connection()

    if conn_id:
        step4_link_number(conn_id)
    else:
        print_manual()

    print("\n╔══════════════════════════════════════════════╗")
    print("║  Setup Summary                               ║")
    print("╠══════════════════════════════════════════════╣")
    print(f"║  LiveKit Trunk:   {(trunk_id or 'see dashboard')[:28]:<28} ║")
    print(f"║  Dispatch Rule:   {(rule_id  or 'see dashboard')[:28]:<28} ║")
    print(f"║  Telnyx Conn:     {(conn_id  or 'manual needed')[:28]:<28} ║")
    print(f"║  Phone Number:    {TELNYX_PHONE:<28} ║")
    print("╠══════════════════════════════════════════════╣")
    print("║  Next: python agent.py start                 ║")
    print("║  Then: call +18647880130                     ║")
    print("╚══════════════════════════════════════════════╝\n")


if __name__ == "__main__":
    main()