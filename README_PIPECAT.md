# Quick Start: Running Acmevoice AI with Pipecat

## Overview

This is a **Pipecat-based implementation** of your Acmevoice AI agent. This is a significant migration from LiveKit to Pipecat framework.

## Key Changes from LiveKit Version

- ✅ Uses **Daily.co** for WebRTC (instead of LiveKit)
- ✅ Uses **Pipeline-based architecture** (instead of Agent-based)
- ✅ Uses **OpenAI** for LLM (Pipecat's native support - Gemini requires custom implementation)
- ✅ Maintains MongoDB logging
- ✅ Maintains Flask API endpoints

## Quick Installation

```bash
# 1. Install dependencies
pip install -r requirements_pipecat.txt

# 2. Set up environment variables (see .env.example)
cp .env.example .env
# Edit .env with your API keys

# 3. Get Daily.co account and create a room
# Go to https://dashboard.daily.co/ and create a room

# 4. Run the application
python main_pipecat.py
```

## Required API Keys

1. **Daily.co API Key**: Get from https://dashboard.daily.co/
2. **Deepgram API Key**: For speech-to-text
3. **Google API Key**: For text-to-speech
4. **OpenAI API Key**: For LLM (Pipecat's native support)

## Environment Variables

```env
# Required
DEEPGRAM_API_KEY=your_key
GOOGLE_API_KEY=your_key
OPENAI_API_KEY=your_key
DAILY_API_KEY=your_key

# Daily.co Room (get from dashboard)
DAILY_ROOM_URL=https://your-domain.daily.co/your-room
DAILY_ROOM_TOKEN=your_room_token

# Optional
FLASK_PORT=8051
MONGO_USER=admin
MONGO_PASS=your_password
# ... (see PIPECAT_MIGRATION_GUIDE.md for full list)
```

## Running the Application

### Method 1: Simple Run

```bash
export DAILY_ROOM_URL=https://your-domain.daily.co/your-room
export DAILY_ROOM_TOKEN=your_token
python main_pipecat.py
```

### Method 2: With Command Line Args (Pipecat Style)

Pipecat supports CLI arguments:

```bash
python main_pipecat.py --transport daily
```

## Testing

### 1. Test API Endpoints

```bash
# Health check
curl http://localhost:8051/health

# Get config
curl http://localhost:8051/config
```

### 2. Test Voice Bot

1. Create a Daily.co room in the dashboard
2. Join the room URL in a browser
3. Speak - the bot should respond

### 3. Verify MongoDB

Check that sessions are being saved to MongoDB.

## Important Notes

⚠️ **Google Gemini**: Pipecat natively supports OpenAI. For Google Gemini, you'll need to:
- Use OpenAI (easiest), OR
- Create a custom Gemini processor (complex)

⚠️ **Daily.co vs LiveKit**: This is a different WebRTC provider. Your frontend will need updates to use Daily.co instead of LiveKit.

## Files

- `main_pipecat.py` - Main Pipecat implementation
- `requirements_pipecat.txt` - Dependencies
- `PIPECAT_MIGRATION_GUIDE.md` - Detailed migration guide
- `README_PIPECAT.md` - This file

## Next Steps

1. Read `PIPECAT_MIGRATION_GUIDE.md` for detailed migration information
2. Set up Daily.co account
3. Configure environment variables
4. Test the application
5. Update frontend to use Daily.co

## Support

- Pipecat Docs: https://api.example.com/
- Daily.co Docs: https://docs.daily.co/
- Issues: Check the migration guide for troubleshooting

