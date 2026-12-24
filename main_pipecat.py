"""
Pipecat-based implementation of Acmevoice AI Agent

IMPORTANT NOTES:
1. Pipecat uses Daily.co for WebRTC transport (not LiveKit)
2. You'll need a Daily.co account and API key
3. Pipecat natively supports OpenAI for LLM - Google Gemini support may require custom implementation
4. This is a significant architectural change from LiveKit-based code
"""

import json
import logging
import uuid
from enum import Enum
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
import os
import yaml
from dotenv import load_dotenv
from datetime import datetime, timezone
import urllib.parse
from pymongo import MongoClient
import asyncio
from flask import Flask, jsonify, request, make_response
from flask_cors import CORS
import threading

# Pipecat imports
try:
    from pipecat.processors.aggregators.llm_response import (
        LLMUserResponseAggregator,
        LLMAssistantResponseAggregator,
    )
    from pipecat.processors.frame_processor import FrameProcessor, FrameDirection
    from pipecat.frames.frames import (
        AudioRawFrame,
        LLMMessagesFrame,
        TextFrame,
        UserStartedSpeakingFrame,
        UserStoppedSpeakingFrame,
    )
    from pipecat.pipeline.pipeline import Pipeline
    from pipecat.pipeline.runner import PipelineRunner
    from pipecat.processors.openai_llm import OpenAILLMProcessor
    from pipecat.services.deepgram import DeepgramSTTService
    from pipecat.services.google import GoogleTTSService
    from pipecat.transports.services.daily import DailyTransport, DailyParams
    from pipecat.runner.run import main as pipecat_main
    from pipecat.runner.arguments import RunnerArguments
    from pipecat.transport import create_transport
except ImportError as e:
    logging.error(f"Pipecat imports failed: {e}. Please install pipecat-ai package.")
    raise

# ----------------- Load YAML Prompt -----------------
SYSTEM_PROMPT: str = ""
SYSTEM_GUARDRAILS: str = ""
try:
    with open("prompt.yaml", encoding="utf-8") as fh:
        loaded_data = yaml.safe_load(fh)
        SYSTEM_PROMPT = loaded_data.get("system", "")
        SYSTEM_GUARDRAILS = loaded_data.get("guardrails", "")
except FileNotFoundError:
    logging.warning("prompt.yaml not found, using defaults")

# ----------------- Logging & Environment -----------------
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("acmevoice-pipecat")

load_dotenv()

DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY")
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")  # Pipecat uses OpenAI for LLM
DAILY_API_KEY = os.getenv("DAILY_API_KEY")
DAILY_API_URL = os.getenv("DAILY_API_URL", "https://api.daily.co/v1")

if not DEEPGRAM_API_KEY:
    raise RuntimeError("DEEPGRAM_API_KEY must be set as an environment variable.")
if not GOOGLE_API_KEY:
    raise RuntimeError("GOOGLE_API_KEY must be set as an environment variable.")
if not OPENAI_API_KEY:
    logger.warning("OPENAI_API_KEY not set. Pipecat requires OpenAI API key for LLM (or custom Gemini implementation).")
if not DAILY_API_KEY:
    raise RuntimeError("DAILY_API_KEY must be set. Get one from https://dashboard.daily.co/")

# ---------------- MongoDB (env-driven) ----------------
MONGO_USER = os.getenv("MONGO_USER", "admin")
MONGO_PASS = os.getenv("MONGO_PASS", "AcmeaiPharma@123")
MONGO_HOST = os.getenv("MONGO_HOST", "203.0.113.10")
MONGO_PORT = int(os.getenv("MONGO_PORT", "27017"))
MONGO_DB = os.getenv("MONGO_DB", "realestate_db")
MONGO_AUTHDB = os.getenv("MONGO_AUTHDB", "admin")
MONGO_COLLECTION = os.getenv("MONGO_COLLECTION", "realestate_sessions")

_u = urllib.parse.quote_plus(MONGO_USER)
_p = urllib.parse.quote_plus(MONGO_PASS)
MONGO_URI = f"mongodb://{_u}:{_p}@{MONGO_HOST}:{MONGO_PORT}/{MONGO_DB}?authSource={MONGO_AUTHDB}"

def _utcnow() -> datetime:
    """Timezone-aware UTC now."""
    return datetime.now(timezone.utc)

def _utc_iso(dt: Optional[datetime] = None) -> str:
    """ISO-8601 string with Z suffix (UTC)."""
    dt = dt or _utcnow()
    return dt.isoformat(timespec="seconds").replace("+00:00", "Z")

def _hms(total_seconds: int) -> str:
    """Format seconds to HH:MM:SS."""
    h, rem = divmod(total_seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"

# ----------------- Data Models -----------------
class Language(Enum):
    ENGLISH = "english"
    HINDI = "hindi"

@dataclass
class SessionData:
    session_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    room_name: str = ""
    transcript: List[Dict[str, Any]] = field(default_factory=list)
    started_at: Optional[datetime] = None
    language_preference: Language = Language.ENGLISH
    user_messages: List[str] = field(default_factory=list)
    assistant_messages: List[str] = field(default_factory=list)
    greeted: bool = False

# Global session storage (in production, use a proper session manager)
active_sessions: Dict[str, SessionData] = {}

def save_session_to_mongo(session_data: SessionData) -> Optional[str]:
    """Persist transcripts to MongoDB."""
    try:
        with MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000) as client:
            db = client[MONGO_DB]
            collection = db[MONGO_COLLECTION]

            started_dt = session_data.started_at or _utcnow()
            ended_dt = _utcnow()
            duration_seconds = int((ended_dt - started_dt).total_seconds())

            # Build transcript from messages
            transcript = []
            turn = 1
            max_len = max(len(session_data.user_messages), len(session_data.assistant_messages))
            for i in range(max_len):
                if i < len(session_data.user_messages):
                    transcript.append({
                        "id": str(uuid.uuid4()),
                        "role": "user",
                        "text": session_data.user_messages[i],
                        "turn": turn,
                    })
                    turn += 1
                if i < len(session_data.assistant_messages):
                    transcript.append({
                        "id": str(uuid.uuid4()),
                        "role": "assistant",
                        "text": session_data.assistant_messages[i],
                        "turn": turn,
                    })
                    turn += 1

            doc = {
                "session_id": session_data.session_id,
                "room": {"name": session_data.room_name},
                "agent_identity": os.getenv("AGENT_IDENTITY", "acmevoice-pipecat"),
                "language_preference": session_data.language_preference.value,
                "transcript": transcript,
                "started_at": _utc_iso(started_dt),
                "ended_at": _utc_iso(ended_dt),
                "duration": {
                    "seconds": duration_seconds,
                    "hms": _hms(duration_seconds),
                },
            }

            res = collection.insert_one(doc)
            logger.info(f"[Mongo] Insert OK, _id={res.inserted_id}")
            return str(res.inserted_id)
    except Exception as e:
        logger.error(f"[Mongo] Failed to save session: {e}")
        return None

# ----------------- Custom Processors -----------------
class TranscriptLogger(FrameProcessor):
    """Logs user and assistant messages for MongoDB."""
    
    def __init__(self, session_data: SessionData):
        super().__init__()
        self.session_data = session_data
    
    async def process_frame(self, frame, direction: FrameDirection):
        if isinstance(frame, TextFrame) and frame.text:
            if direction == FrameDirection.DOWNSTREAM:
                self.session_data.user_messages.append(frame.text)
                logger.info(f"[User] {frame.text}")
            else:
                self.session_data.assistant_messages.append(frame.text)
                logger.info(f"[Assistant] {frame.text}")
        
        await self.push_frame(frame, direction)

# --- Config Helper ---
CONFIG_PATH = "assistant_config.json"
DEFAULT_CONFIG = {
    "voice": "hi-IN-Standard-D",
    "language": "hi-IN",
    "speed": 1.0,
    "prompt": SYSTEM_PROMPT,
    "temperature": 0.7,
    "guardrails": SYSTEM_GUARDRAILS,
    "greeting": "Hello! Welcome to acmefinance. I'm Acmevoice, your AI assistant. Would you like to continue in English or Hindi?"
}

def load_config():
    if not os.path.exists(CONFIG_PATH):
        return DEFAULT_CONFIG
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = f.read().strip()
            if not data:
                return DEFAULT_CONFIG
            parsed = json.loads(data)
            return {**DEFAULT_CONFIG, **parsed}
    except Exception as e:
        logger.error(f"Error loading config: {e}")
        return DEFAULT_CONFIG

def save_config(config):
    with open(CONFIG_PATH, "w") as f:
        json.dump(config, f, indent=2)

# ---------------- Flask app for API endpoints ----------------
flask_app = Flask(__name__)
CORS(flask_app, resources={r"*": {"origins": "*"}})

@flask_app.route('/health', methods=['GET'])
def health():
    return jsonify({"status": "ok", "service": "acmevoice-pipecat"})

@flask_app.route("/config", methods=["GET"])
def get_config_endpoint():
    return jsonify(load_config())

@flask_app.route("/config", methods=["POST"])
def update_config_endpoint():
    config_update = request.json or {}
    current_config = load_config()
    for key, value in config_update.items():
        current_config[key] = value
    save_config(current_config)
    return jsonify({"status": "updated", "new_config": current_config})

# ----------------- Main Bot Function (Pipecat Entry Point) -----------------
async def bot(runner_args: RunnerArguments):
    """
    Main bot function - entry point for Pipecat.
    This function is called by Pipecat's runner.
    """
    config = load_config()
    
    # Get room name from environment or runner args
    room_url = os.getenv("DAILY_ROOM_URL", "")
    if not room_url:
        logger.error("DAILY_ROOM_URL environment variable must be set")
        return
    
    # Create session data
    session_data = SessionData(room_name=room_url)
    session_data.started_at = _utcnow()
    active_sessions[room_url] = session_data
    
    try:
        # Configure Daily.co transport parameters
        transport_params = {
            "daily": lambda: DailyParams(
                room_url=room_url,
                token=os.getenv("DAILY_ROOM_TOKEN", ""),  # Daily.co room token
                audio_in_enabled=True,
                audio_out_enabled=True,
            ),
        }
        
        # Create transport
        transport = await create_transport(runner_args, transport_params)
        
        # Setup STT (Deepgram)
        stt = DeepgramSTTService(
            api_key=DEEPGRAM_API_KEY,
            model="nova-2",
            language="hi",  # Multi-language
        )
        
        # Setup LLM (OpenAI - Pipecat's native support)
        # Note: For Google Gemini, you'd need to create a custom LLM processor
        system_prompt = config.get("prompt", SYSTEM_PROMPT)
        if config.get("guardrails"):
            system_prompt += f"\n\nGuardrails:\n{config.get('guardrails')}"
        
        llm = OpenAILLMProcessor(
            api_key=OPENAI_API_KEY,
            model="gpt-4-turbo-preview",
            system_message=system_prompt,
            temperature=config.get("temperature", 0.7),
        )
        
        # Setup TTS (Google)
        tts = GoogleTTSService(
            api_key=GOOGLE_API_KEY,
            voice=config.get("voice", "hi-IN-Standard-D"),
            language_code=config.get("language", "hi-IN"),
        )
        
        # Setup response aggregators
        user_response_aggregator = LLMUserResponseAggregator()
        assistant_response_aggregator = LLMAssistantResponseAggregator()
        
        # Setup custom processors
        transcript_logger = TranscriptLogger(session_data)
        
        # Build pipeline
        pipeline = Pipeline([
            transport.input(),
            stt,
            user_response_aggregator,
            llm,
            assistant_response_aggregator,
            transcript_logger,
            tts,
            transport.output(),
        ])
        
        # Run pipeline
        runner = PipelineRunner(handle_sigint=False)
        await runner.run(pipeline)
        
    except Exception as e:
        logger.error(f"Error in bot: {e}", exc_info=True)
    finally:
        # Save session to MongoDB
        save_session_to_mongo(session_data)
        active_sessions.pop(room_url, None)

# ----------------- Entry Point -----------------
if __name__ == "__main__":
    # Run Flask in a separate thread for API endpoints
    def run_flask():
        try:
            from waitress import serve
            serve(flask_app, host="0.0.0.0", port=int(os.getenv("FLASK_PORT", 8051)))
        except ImportError:
            flask_app.run(host="0.0.0.0", port=int(os.getenv("FLASK_PORT", 8051)), debug=False)
    
    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()
    logger.info("Flask API server started on port 8051")
    
    # Run Pipecat bot
    logger.info("Starting Pipecat bot...")
    logger.info("Note: Pipecat uses Daily.co for WebRTC transport")
    logger.info("Set DAILY_ROOM_URL and DAILY_ROOM_TOKEN environment variables")
    
    # Use Pipecat's main runner
    pipecat_main()
