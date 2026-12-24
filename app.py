import asyncio
import base64
import os
from typing import AsyncGenerator, Literal
import numpy as np
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastrtc import (
    AsyncStreamHandler,
    Stream,
    wait_for_item,
)
from google import genai
from google.genai.types import (
    LiveConnectConfig,
    PrebuiltVoiceConfig,
    SpeechConfig,
    VoiceConfig,
)
from pydantic import BaseModel

load_dotenv()


def encode_audio(data: np.ndarray) -> str:
    """Encode Audio data to send to the server"""
    return base64.b64encode(data.tobytes()).decode("UTF-8")


class GeminiHandler(AsyncStreamHandler):
    """Handler for the Gemini API"""

    def __init__(
        self,
        expected_layout: Literal["mono"] = "mono",
        output_sample_rate: int = 24000,
    ) -> None:
        super().__init__(
            expected_layout,
            output_sample_rate,
            input_sample_rate=16000,
        )
        self.input_queue: asyncio.Queue = asyncio.Queue()
        self.output_queue: asyncio.Queue = asyncio.Queue()
        self.quit: asyncio.Event = asyncio.Event()

    def copy(self) -> "GeminiHandler":
        return GeminiHandler(
            expected_layout="mono",
            output_sample_rate=self.output_sample_rate,
        )

    async def start_up(self):
        if not self.phone_mode:
            await self.wait_for_args()
            _, voice_name = self.latest_args[1:]
        else:
            voice_name = "Kore"

        client = genai.Client(
            api_key=os.getenv("GEMINI_API_KEY"),
            http_options={"api_version": "v1alpha"},
        )

        config = LiveConnectConfig(
            response_modalities=["AUDIO"],  # type: ignore
            speech_config=SpeechConfig(
                voice_config=VoiceConfig(
                    prebuilt_voice_config=PrebuiltVoiceConfig(
                        voice_name=voice_name,
                    )
                )
            ),
        )
        async with client.aio.live.connect(
            model="gemini-2.0-flash-exp", config=config
        ) as session:
            async for audio in session.start_stream(
                stream=self.stream(), mime_type="audio/pcm"
            ):
                if audio.data:
                    array = np.frombuffer(audio.data, dtype=np.int16)
                    self.output_queue.put_nowait((self.output_sample_rate, array))

    async def stream(self) -> AsyncGenerator[bytes, None]:
        while not self.quit.is_set():
            try:
                audio = await asyncio.wait_for(self.input_queue.get(), 0.1)
                yield audio
            except (asyncio.TimeoutError, TimeoutError):
                pass

    async def receive(self, frame: tuple[int, np.ndarray]) -> None:
        _, array = frame
        array = array.squeeze()
        audio_message = encode_audio(array)
        self.input_queue.put_nowait(audio_message)

    async def emit(self) -> tuple[int, np.ndarray] | None:
        return await wait_for_item(self.output_queue)

    def shutdown(self) -> None:
        self.quit.set()


stream = Stream(
    modality="audio",
    mode="send-receive",
    handler=GeminiHandler(),
    rtc_configuration=None,
    concurrency_limit=None,
    time_limit=None,
)


class InputData(BaseModel):
    webrtc_id: str
    voice_name: str = "Kore"


class HealthResponse(BaseModel):
    status: str
    message: str


class VoiceListResponse(BaseModel):
    voices: list[str]
    default: str


app = FastAPI(
    title="Gemini Voice Chat API",
    description="Backend API for real-time voice chat with Gemini AI",
)

# Add CORS middleware for frontend access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure with specific origins in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount fastrtc stream endpoints
stream.mount(app)


@app.get("/health", response_model=HealthResponse, tags=["Health"])
async def health_check():
    """Health check endpoint"""
    return {"status": "ok", "message": "API is running"}


@app.get("/api/voices", response_model=VoiceListResponse, tags=["Configuration"])
async def get_voices():
    """Get list of available voices"""
    return {
        "voices": ["Puck", "Charon", "Kore", "Fenrir", "Aoede"],
        "default": "Kore"
    }


@app.post("/api/input_hook", tags=["WebRTC"])
async def set_input_hook(body: InputData):
    """
    Set input configuration for WebRTC session
    
    This endpoint is called by the frontend when a WebRTC connection is established
    to configure the voice for the session. API key is read from environment variable.
    
    - **webrtc_id**: Unique identifier for the WebRTC session
    - **voice_name**: Voice to use (default: "Kore")
    """
    # API key is read from .env file, pass None to use env variable
    stream.set_input(body.webrtc_id, None, body.voice_name)
    return {"status": "ok", "message": "Input configured successfully"}


if __name__ == "__main__":
    import os
    import uvicorn

    if (mode := os.getenv("MODE")) == "PHONE":
        stream.fastphone(host="0.0.0.0", port=7860)
    else:
        uvicorn.run(app, host="0.0.0.0", port=7860)