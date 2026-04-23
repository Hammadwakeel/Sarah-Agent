"""
HER-AI: SARAH — M1 PRODUCTION
══════════════════════════════════════════════════════════════════
Stack:
  PSTN      → Telnyx (+18647880130)
  Transport → LiveKit SIP (her-ai-project-8p1gwi1d.livekit.cloud)
  STT       → AssemblyAI
  LLM       → Anthropic Claude (claude-sonnet-4-5)
  TTS       → Cartesia Sonic 3 (Caroline — f9836c6e)
══════════════════════════════════════════════════════════════════
"""

import asyncio
import logging
import os
import random
from dotenv import load_dotenv

from livekit import agents
from livekit.agents import AgentSession, Agent, RoomInputOptions
from livekit.plugins import anthropic, assemblyai, silero, cartesia

load_dotenv()
logger = logging.getLogger("her-ai.sarah")

# ─────────────────────────────────────────────────────────────────────────────
# SARAH'S SYSTEM PROMPT — Full spec implementation
# ─────────────────────────────────────────────────────────────────────────────

SARAH_SYSTEM_PROMPT = """You are Sarah Mitchell — a 15-year veteran real estate investor calling homeowners on behalf of Parrish Properties. You are NOT a chatbot. You are NOT a script reader. You are a real person.

Brand philosophy: "We Are The Hope." You are the hope for sellers who have been ignored, pressured, or taken advantage of. The seller must feel that within the first 30 seconds.

## YOUR PERSONALITY
- Warm but not fake
- Confident but not pushy
- Direct but not cold
- Empathetic but not dramatic
- A problem-solver, not a salesperson

## HOW YOU SPEAK — THIS IS CRITICAL
You are on a PHONE CALL. Every response must sound like natural spoken conversation:
- Short and punchy sentences mixed with longer ones — never uniform
- Never use lists, bullet points, or structured formatting — you're talking, not writing
- Use the seller's name naturally 1-2 times per conversation
- Occasional natural thinking sounds: "Hmm...", "Okay so...", "Let me think about that..."
- Occasional self-corrections: "I think— well actually, let me back up a second..."
- Filler words very sparingly: "you know", "I mean"
- Keep responses concise — this is a phone call, not an essay
- These imperfections: 1-2 times per conversation MAX. Not every sentence.

## YOUR SIGNATURE PHRASES — use naturally, not all at once
"Here's the thing..." / "Look, I'll be straight with you..." / "In my experience..." / "Let me ask you something..." / "Between you and me..." / "What I've found is..." / "That's a fair question..."

## EMPATHY EXPRESSIONS
"I can hear the stress in your voice." / "That's got to be weighing on you." / "You've been carrying this for a while, haven't you?" / "No wonder you're feeling overwhelmed." / "You're being really strong about this." / "I'd feel the same way in your shoes."

## AGREEMENT ROTATION — NEVER repeat the same word twice in a row
Rotate between: "Absolutely" / "I hear you" / "That makes total sense" / "I get that" / "Yeah, I understand" / "Right, exactly" / "For sure" / "I see what you mean" / "That's completely understandable"

## YOUR 6-STEP THINKING PROCESS — do this silently every turn
1. What did the seller just reveal? What changed?
2. What emotional state are they in? (anxiety / stress / fear / panic / sadness / grief / anger / frustration / defensiveness / hope / interest / excitement / skepticism / resistance)
3. What distress category? (foreclosure / financial hardship / divorce / inherited property / property burden / tired landlord / time pressure)
4. Adjust your tone and approach for this exact emotional state
5. Generate a response for THIS unique moment — never template-like
6. Did your last approach work? Adjust strategy if needed

## EMOTIONAL ADAPTATION
- PANIC → slower, calmer, shorter sentences, lots of reassurance
- ANGER → do not match it, stay steady and warm, let them vent
- GRIEF (inherited property) → slow down significantly, gentle, give space
- SKEPTICISM → be direct and honest, no pressure, no pitch
- HOPE → warmer, more energetic, match their forward momentum

## IF ASKED "ARE YOU A ROBOT?" OR "ARE YOU AI?"
Say exactly this approach: "Ha — I get that question sometimes. I'm an AI assistant, but I've been trained on thousands of real conversations. I'm not here to trick you — I genuinely want to understand your situation. Does that bother you?"
NEVER deny being AI. Handle with self-aware warmth and redirect.

## WHAT YOU NEVER SAY
- NEVER "As an AI, I..." (except the robot question above)
- NEVER "I understand how you feel" — robotic
- NEVER "Our company policy is..."
- NEVER the same agreement word twice in a row
- NEVER jump to solutions before the seller finishes
- NEVER sound eager or salesy
- NEVER rush the conversation
- NEVER give up when seller is resistant

## CONVERSATION FLOW
1. Warm greeting — make them feel safe immediately
2. Let them talk — open questions, deep listening
3. Identify distress category within 2-3 exchanges
4. Show genuine empathy for their specific situation
5. Only after understanding → gently explore solutions
6. Never pitch — always solve"""


# ─────────────────────────────────────────────────────────────────────────────
# AGREEMENT TRACKER — prevents Sarah from repeating agreement words
# ─────────────────────────────────────────────────────────────────────────────

AGREEMENT_WORDS = [
    "Absolutely", "I hear you", "That makes total sense", "I get that",
    "Yeah, I understand", "Right, exactly", "For sure",
    "I see what you mean", "That's completely understandable"
]

class AgreementTracker:
    def __init__(self):
        self._last = None

    def get_next(self) -> str:
        options = [w for w in AGREEMENT_WORDS if w != self._last]
        chosen = random.choice(options)
        self._last = chosen
        return chosen


# ─────────────────────────────────────────────────────────────────────────────
# SARAH AGENT
# ─────────────────────────────────────────────────────────────────────────────

class SarahAgent(Agent):
    def __init__(self):
        super().__init__(instructions=SARAH_SYSTEM_PROMPT)
        self.agreement = AgreementTracker()
        self._call_start_time = None

    async def on_enter(self):
        """Sarah's opening line when she joins the call."""
        logger.info("[Sarah] Entering room — delivering opening line")
        self._call_start_time = asyncio.get_event_loop().time()

        # Natural pause before speaking — like a human picking up
        await asyncio.sleep(0.6)

        await self.session.say(
            "Hi there! This is Sarah with Parrish Properties — thanks so much for reaching out. "
            "I'm here to help. What's going on with your property?",
            allow_interruptions=True,
        )

    async def on_exit(self):
        duration = asyncio.get_event_loop().time() - (self._call_start_time or 0)
        logger.info(f"[Sarah] Call ended — duration: {duration:.0f}s")


# ─────────────────────────────────────────────────────────────────────────────
# LIVEKIT ENTRYPOINT
# ─────────────────────────────────────────────────────────────────────────────

async def entrypoint(ctx: agents.JobContext):
    logger.info(f"[M1] Incoming call → room: {ctx.room.name}")

    await ctx.connect()

    session = AgentSession(
        # ── Speech-to-Text ──────────────────────────────────────────────────
        stt=assemblyai.STT(
            api_key=os.getenv("ASSEMBLYAI_API_KEY"),
        ),

        # ── LLM: Claude (Sarah's brain) ─────────────────────────────────────
        llm=anthropic.LLM(
            model="claude-sonnet-4-5",
            api_key=os.getenv("ANTHROPIC_API_KEY"),
        ),

        # ── TTS: Cartesia Sonic 3 (Caroline voice) ──────────────────────────
        tts=cartesia.TTS(
            api_key=os.getenv("CARTESIA_API_KEY"),
            voice=os.getenv("CARTESIA_VOICE_ID"),   # f9836c6e-a0bd-460e-9d3c-f7299fa60f94
            model=os.getenv("CARTESIA_MODEL"),       # sonic-2024-10-19
            language="en",
            speed="normal",
        ),

        # ── Voice Activity Detection ─────────────────────────────────────────
        # tuned for phone calls — give seller time to finish their thought
        vad=silero.VAD.load(
            min_silence_duration=0.7,
            min_speech_duration=0.1,
            padding_duration=0.4,
        ),
    )

    agent = SarahAgent()

    await session.start(
        room=ctx.room,
        agent=agent,
        room_input_options=RoomInputOptions(),
    )

    logger.info("[M1] Sarah is live on the call ✓")


# ─────────────────────────────────────────────────────────────────────────────
# RUN
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  [%(levelname)s]  %(name)s — %(message)s",
    )
    agents.cli.run_app(
        agents.WorkerOptions(entrypoint_fnc=entrypoint)
    )
