# Voice AI System

A production-ready, modular AI voice calling system built with **Python 3.11**, **FastAPI**, **Twilio Media Streams**, **Deepgram STT**, and **OpenAI / Claude LLM** integration.

---

## Architecture Overview

```
Incoming call
    │
    ▼
Twilio  ──(webhook)──▶  FastAPI  /incoming-call
    │                        │
    │                        ▼  returns TwiML with <Stream>
    │
    └──(WebSocket)──▶  FastAPI  /audio-stream
                            │
                    WebSocketHandler
                            │
             ┌──────────────┴──────────────┐
             ▼                             ▼
     DeepgramClient                  AgentOrchestrator
     (STT streaming)                       │
             │                   ┌─────────┴──────────┐
             │ transcript        ▼                     ▼
             └──────────▶  ToolRouter            ModelRouter
                               │                      │
                         WeatherTool            OpenAI / Claude
                         CalendarTool
                         CRMTool
                               │
                               ▼
                        ResponseSpeaker
                               │
                               ▼
                         TwilioTTS (REST)
                               │
                               ▼
                        Caller hears response
```

### Module Map

| Module | Responsibility |
|--------|---------------|
| `voice_gateway/` | FastAPI app, Twilio webhooks, WebSocket handler, call session management |
| `stt_service/` | Deepgram streaming client, transcript post-processing, audio utilities |
| `llm_service/` | Provider abstraction, OpenAI + Claude implementations, model router, prompts |
| `agent_orchestrator/` | Conversation orchestration, memory, tool routing, conversation management |
| `tools/` | Weather, Calendar, CRM tool implementations |
| `tts/` | Twilio TTS REST injection, response speaker abstraction |
| `shared/` | Pydantic models, structured logger, utilities |

---

## Quick Start

### Prerequisites

- Python 3.11+
- Twilio account with a phone number
- Deepgram account (free tier works)
- OpenAI **or** Anthropic API key
- [ngrok](https://ngrok.com) for local development

### 1. Clone and install

```bash
git clone <repo>
cd voice_ai_system
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env and fill in all required values
```

Key variables:

| Variable | Description |
|----------|-------------|
| `PUBLIC_BASE_URL` | Publicly reachable URL (ngrok or deployment URL) |
| `TWILIO_ACCOUNT_SID` | From Twilio Console |
| `TWILIO_AUTH_TOKEN` | From Twilio Console |
| `DEEPGRAM_API_KEY` | From Deepgram Console |
| `OPENAI_API_KEY` | From OpenAI Platform |
| `ANTHROPIC_API_KEY` | From Anthropic Console |
| `DEFAULT_LLM_PROVIDER` | `openai` or `claude` |

### 3. Run the server

```bash
python -m uvicorn voice_gateway.main:app --host 0.0.0.0 --port 8000 --reload
```

Visit http://localhost:8000/health – you should see `{"status":"ok"}`.

---

## ngrok Local Testing

ngrok creates a secure tunnel so Twilio can reach your local server.

### Install ngrok

```bash
# macOS
brew install ngrok/ngrok/ngrok

# Or download from https://ngrok.com/download
```

### Start the tunnel

```bash
ngrok http 8000
```

You'll see output like:
```
Forwarding  https://abc123def456.ngrok.io -> http://localhost:8000
```

### Update .env

```env
PUBLIC_BASE_URL=https://abc123def456.ngrok.io
```

Restart the FastAPI server after updating `.env`.

---

## Twilio Webhook Setup

### Step 1: Buy/configure a Twilio phone number

1. Log in to [Twilio Console](https://console.twilio.com)
2. Go to **Phone Numbers → Manage → Active Numbers**
3. Click your phone number

### Step 2: Set the webhook URL

Under **Voice & Fax → A Call Comes In**:

- **Webhook URL**: `https://your-url.com/incoming-call`
- **HTTP Method**: `POST`

Under **Call Status Changes** (optional):

- **Webhook URL**: `https://your-url.com/call-status`
- **HTTP Method**: `POST`

Click **Save**.

### Step 3: Test

Call your Twilio number.  You should hear **"Hello! How can I help you today?"**.

---

## Switching LLM Providers

Edit `.env`:

```env
# Use OpenAI
DEFAULT_LLM_PROVIDER=openai
OPENAI_MODEL=gpt-4o

# Or use Claude
DEFAULT_LLM_PROVIDER=claude
ANTHROPIC_MODEL=claude-sonnet-4-5
```

No code changes required – the ModelRouter handles the rest.

---

## Adding a New Tool

1. Create `tools/my_tool.py`:

```python
from shared.models import ToolResult

class MyTool:
    async def run(self, arguments: dict) -> ToolResult:
        # Your implementation here
        return ToolResult(tool_name="my_tool", success=True, data="Result text")
```

2. Register it in `agent_orchestrator/tool_router.py`:

```python
from tools.my_tool import MyTool
my_tool = MyTool()
self.register("my_tool", my_tool.run)
```

3. Add keyword detection in `agent_orchestrator/orchestrator.py` inside `_handle_tools()`.

---

## Running Tests

```bash
pytest tests/ -v
```

---

## Docker

### Build and run

```bash
docker-compose up --build
```

The app starts on port 8000.

### Environment

Create a `.env` file from `.env.example` before running Docker.  The compose file mounts it as a read-only volume.

---

## Deployment

### Railway

1. Create a new project at [railway.app](https://railway.app)
2. Connect your GitHub repository
3. Set all environment variables in the Railway **Variables** tab (copy from `.env.example`)
4. Railway auto-detects the `Dockerfile` and deploys
5. Copy the generated Railway URL → set as `PUBLIC_BASE_URL` in Railway variables
6. Update Twilio webhook URL to `https://<railway-url>/incoming-call`

### Render

1. Create a new **Web Service** at [render.com](https://render.com)
2. Connect your repository
3. **Runtime**: Docker
4. **Port**: 8000
5. Add all environment variables in the Render dashboard
6. Deploy → copy the Render URL → set `PUBLIC_BASE_URL`
7. Update Twilio webhook URL

### Environment variables checklist for production

```
PUBLIC_BASE_URL=https://your-production-url.com
TWILIO_ACCOUNT_SID=...
TWILIO_AUTH_TOKEN=...
DEEPGRAM_API_KEY=...
OPENAI_API_KEY=...       # or ANTHROPIC_API_KEY
DEFAULT_LLM_PROVIDER=openai
LOG_LEVEL=INFO
DEBUG=false
```

---

## Extending for Production

### Redis-backed memory

Replace `MemoryManager` with a Redis client:

```python
# agent_orchestrator/memory_manager.py
import aioredis

class RedisMemoryStore:
    def __init__(self, redis: aioredis.Redis, call_sid: str): ...
```

The interface (`add_message`, `get_messages`, `set_context`) stays the same.

### ElevenLabs / OpenAI TTS

Implement `BaseTTSProvider` in `tts/`:

```python
class ElevenLabsProvider(BaseTTSProvider):
    async def synthesize(self, text: str) -> bytes:
        # Call ElevenLabs API, return mulaw 8kHz bytes
        ...
```

Then inject the audio bytes over the Twilio Media Stream WebSocket.

### Conversation analytics

Add a post-call hook in `WebSocketHandler._cleanup()` to persist
`CallSession` data to a database (Postgres, MongoDB, etc.).

---

## Project Structure

```
voice_ai_system/
├── voice_gateway/          # FastAPI app + Twilio WebSocket handler
│   ├── main.py
│   ├── twilio_routes.py
│   ├── websocket_handler.py
│   ├── call_manager.py
│   └── config.py
├── stt_service/            # Deepgram STT client
│   ├── deepgram_client.py
│   ├── transcription_handler.py
│   └── audio_processor.py
├── llm_service/            # LLM provider abstraction
│   ├── __init__.py         # BaseLLMProvider
│   ├── openai_client.py
│   ├── claude_client.py
│   ├── model_router.py
│   └── prompts.py
├── agent_orchestrator/     # Conversation orchestration
│   ├── orchestrator.py
│   ├── memory_manager.py
│   ├── tool_router.py
│   └── conversation_manager.py
├── tools/                  # Tool implementations
│   ├── weather_tool.py
│   ├── calendar_tool.py
│   └── crm_tool.py
├── tts/                    # Text-to-speech
│   ├── twilio_tts.py
│   └── response_speaker.py
├── shared/                 # Shared models, logger, utils
│   ├── models.py
│   ├── logger.py
│   └── utils.py
├── tests/
├── .env.example
├── docker-compose.yml
├── Dockerfile
├── pytest.ini
├── requirements.txt
└── README.md
```

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| Twilio says "Application Error" | Check `PUBLIC_BASE_URL` is correct and server is running |
| No transcript received | Verify `DEEPGRAM_API_KEY` and check Deepgram console for usage |
| LLM not responding | Check API key and provider name in `DEFAULT_LLM_PROVIDER` |
| Call connects but silent | Ensure the WebSocket URL uses `wss://` not `ws://` for HTTPS deployments |
| Docker health check failing | Ensure port 8000 is exposed and not blocked by a firewall |
