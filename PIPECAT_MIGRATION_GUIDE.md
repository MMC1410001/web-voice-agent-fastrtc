# Pipecat Migration Guide

This guide explains how to migrate from LiveKit to Pipecat framework and how to run and test your application.

## Important Architectural Changes

### Key Differences:

1. **WebRTC Transport**: 
   - **LiveKit**: Uses LiveKit Cloud/Server for WebRTC
   - **Pipecat**: Uses Daily.co for WebRTC transport

2. **LLM Integration**:
   - **LiveKit**: Supports Google Gemini natively
   - **Pipecat**: Primarily supports OpenAI natively. For Google Gemini, you'll need a custom implementation.

3. **Architecture Pattern**:
   - **LiveKit**: Agent-based with session management
   - **Pipecat**: Pipeline-based with frame processors

## Prerequisites

1. **Daily.co Account**: 
   - Sign up at https://dashboard.daily.co/
   - Get your API key from the dashboard
   - Daily.co provides WebRTC infrastructure (similar to LiveKit)

2. **API Keys Required**:
   - `DEEPGRAM_API_KEY` - For speech-to-text
   - `GOOGLE_API_KEY` - For text-to-speech (Google Cloud TTS)
   - `OPENAI_API_KEY` - For LLM (Pipecat's native support)
   - `DAILY_API_KEY` - For Daily.co room management

3. **Python Version**: Python 3.10 or later

## Installation Steps

### 1. Install Dependencies

```bash
# Install Pipecat and dependencies
pip install -r requirements_pipecat.txt

# Or install directly:
pip install pipecat-ai[deepgram,openai]
pip install flask flask-cors waitress
pip install pymongo python-dotenv pyyaml
pip install google-cloud-texttospeech
```

### 2. Set Up Environment Variables

Create or update your `.env` file:

```env
# Deepgram for STT
DEEPGRAM_API_KEY=your_deepgram_api_key

# Google for TTS
GOOGLE_API_KEY=your_google_api_key
GOOGLE_APPLICATION_CREDENTIALS=accounts_key.json

# OpenAI for LLM (Pipecat's native support)
OPENAI_API_KEY=your_openai_api_key

# Daily.co for WebRTC transport
DAILY_API_KEY=your_daily_api_key
DAILY_API_URL=https://api.daily.co/v1
DAILY_ROOM_URL=https://your-domain.daily.co/your-room
DAILY_ROOM_TOKEN=your_daily_room_token

# Flask
FLASK_PORT=8051

# MongoDB
MONGO_USER=admin
MONGO_PASS=your_password
MONGO_HOST=203.0.113.10
MONGO_PORT=27017
MONGO_DB=realestate_db
MONGO_AUTHDB=admin
MONGO_COLLECTION=realestate_sessions

# Agent
AGENT_IDENTITY=acmevoice-pipecat
```

### 3. Create Daily.co Room

You need to create a Daily.co room before running the bot. You can do this via:

**Option A: Daily.co Dashboard**
- Go to https://dashboard.daily.co/
- Create a new room
- Get the room URL and token

**Option B: API (programmatically)**
```python
import requests

headers = {
    "Authorization": f"Bearer {DAILY_API_KEY}",
    "Content-Type": "application/json"
}

# Create room
response = requests.post(
    "https://api.daily.co/v1/rooms",
    headers=headers,
    json={"properties": {"enable_knocking": False}}
)
room = response.json()
room_url = room["url"]
room_token = room["token"]

print(f"Room URL: {room_url}")
print(f"Token: {room_token}")
```

## Running the Application

### Basic Run

```bash
# Set the Daily.co room URL and token
export DAILY_ROOM_URL=https://your-domain.daily.co/your-room
export DAILY_ROOM_TOKEN=your_token

# Run the application
python main_pipecat.py
```

### Using Command Line Arguments (Pipecat Style)

Pipecat supports command-line arguments. You can run:

```bash
python main_pipecat.py --transport daily --room-url https://your-domain.daily.co/your-room
```

## Testing the Application

### 1. Test Flask API Endpoints

```bash
# Health check
curl http://localhost:8051/health

# Get config
curl http://localhost:8051/config

# Update config
curl -X POST http://localhost:8051/config \
  -H "Content-Type: application/json" \
  -d '{"temperature": 0.8, "voice": "hi-IN-Standard-A"}'
```

### 2. Test Daily.co Connection

1. Open the Daily.co room URL in a browser
2. Join the room
3. The bot should be listening and responding

### 3. Test Voice Interaction

- Speak into your microphone
- The bot should:
  1. Convert speech to text (Deepgram STT)
  2. Process with LLM (OpenAI)
  3. Convert response to speech (Google TTS)
  4. Play audio response

### 4. Verify MongoDB Logging

Check MongoDB to verify sessions are being saved:

```python
from pymongo import MongoClient

client = MongoClient(MONGO_URI)
db = client[MONGO_DB]
collection = db[MONGO_COLLECTION]

# Get latest session
latest = collection.find_one(sort=[("started_at", -1)])
print(latest)
```

## Integration with Frontend

### Daily.co Integration

Pipecat uses Daily.co, so your frontend needs to connect to Daily.co rooms:

```javascript
// Frontend example (simplified)
import DailyIframe from '@daily-co/daily-js';

const iframe = DailyIframe.createFrame();
await iframe.join({
  url: 'https://your-domain.daily.co/your-room',
  token: 'your-room-token'
});

// The bot will automatically be in the room
```

## Migration Challenges and Solutions

### Challenge 1: Google Gemini Support

**Problem**: Pipecat natively supports OpenAI, not Google Gemini.

**Solutions**:
1. **Use OpenAI** (easiest): Replace Gemini with OpenAI GPT-4
2. **Create Custom Gemini Processor**: Implement a custom LLM processor for Gemini (complex)
3. **Use OpenAI-Compatible API**: Some services provide OpenAI-compatible APIs for Gemini

### Challenge 2: LiveKit Token Generation

**Problem**: Your original code uses LiveKit's token generation endpoint.

**Solution**: 
- Pipecat uses Daily.co, which has different room/token management
- You'll need to update your frontend to use Daily.co rooms instead
- Daily.co provides similar functionality via their SDK

### Challenge 3: SIP Integration

**Problem**: Your original code handles SIP participants from LiveKit.

**Solution**:
- Daily.co also supports SIP/telephony
- You'll need to configure SIP in Daily.co dashboard
- Modify the code to handle Daily.co's participant events

## Comparison: LiveKit vs Pipecat

| Feature | LiveKit | Pipecat |
|---------|---------|---------|
| WebRTC Transport | LiveKit Cloud/Server | Daily.co |
| LLM Support | Multiple (Gemini, OpenAI, etc.) | Primarily OpenAI (custom for others) |
| STT | Deepgram, Google, etc. | Deepgram, OpenAI Whisper |
| TTS | Google, OpenAI, etc. | Google, OpenAI, Cartesia |
| Architecture | Agent-based | Pipeline-based |
| Session Management | Built-in | Custom implementation needed |
| Token Generation | LiveKit API | Daily.co API |

## Next Steps

1. **Set up Daily.co account** and get API keys
2. **Install dependencies** from `requirements_pipecat.txt`
3. **Configure environment variables**
4. **Create a Daily.co room** for testing
5. **Run the application** and test basic functionality
6. **Update frontend** to use Daily.co instead of LiveKit
7. **Test MongoDB logging** to ensure sessions are saved
8. **Customize for your needs** (Gemini integration, SIP, etc.)

## Additional Resources

- Pipecat Documentation: https://api.example.com/
- Pipecat GitHub: https://github.com/pipecat-ai/pipecat
- Daily.co Documentation: https://docs.daily.co/
- Daily.co Dashboard: https://dashboard.daily.co/

## Troubleshooting

### Issue: "DAILY_API_KEY must be set"
- Solution: Get API key from Daily.co dashboard and set in `.env`

### Issue: "Failed to connect to Daily.co room"
- Solution: Verify room URL and token are correct
- Check Daily.co dashboard to ensure room exists

### Issue: "OpenAI API key error"
- Solution: Get OpenAI API key or implement custom Gemini processor

### Issue: "MongoDB connection failed"
- Solution: Verify MongoDB credentials and network connectivity

### Issue: "Import errors for pipecat"
- Solution: Install with `pip install pipecat-ai[deepgram,openai]`

