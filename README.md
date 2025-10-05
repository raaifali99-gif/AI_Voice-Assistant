# 🧠 BrainCx AI - Voice Assistant

A modern, real-time voice AI assistant built with React, FastAPI, LiveKit, and advanced speech recognition technologies. Features a beautiful circular microphone interface with live audio frequency visualization.

![License](https://img.shields.io/badge/license-MIT-blue.svg)
![React](https://img.shields.io/badge/React-19.1.1-blue.svg)
![TypeScript](https://img.shields.io/badge/TypeScript-4.9.5-blue.svg)
![Python](https://img.shields.io/badge/Python-3.11+-green.svg)

## ✨ Features

### 🎤 **Advanced Voice Interface**
- **Circular Microphone Button**: Beautiful, intuitive UI with microphone symbol
- **Real-time Audio Visualization**: Live frequency rings that pulse with your voice
- **Smart Audio Processing**: Optimized for various microphone types including earbuds
- **Microphone Status Indicator**: Clear visual feedback for connection state

### 🗣️ **Intelligent Speech Recognition**
- **Dual STT Engine**: Deepgram (primary) with Whisper fallback for maximum accuracy
- **Hallucination Detection**: Smart filtering to prevent repetitive or nonsensical outputs
- **Audio Format Auto-Detection**: Automatically handles int16/float32 audio formats
- **Enhanced VAD**: Voice Activity Detection optimized for real-world conditions

### 🤖 **Multi-LLM Support**
- **Groq Integration**: Lightning-fast responses with Llama models
- **OpenAI Fallback**: GPT-4o-mini for reliable AI conversations
- **Context Management**: Maintains conversation history for natural flow

### 🔊 **High-Quality Text-to-Speech**
- **ElevenLabs TTS**: Premium voice synthesis with natural intonation
- **Real-time Audio Streaming**: Low-latency voice playback
- **Audio Resampling**: Optimized for web audio standards

### 🎨 **Modern UI/UX**
- **Glass Morphism Design**: Beautiful gradient backgrounds with blur effects
- **Responsive Layout**: Works perfectly on desktop and mobile
- **Real-time Transcription**: Live conversation display with timestamps
- **Speaking Guidelines**: Built-in tips for optimal voice recognition

## 🏗️ Architecture

```
BrainCx AI/
├── frontend/                 # React TypeScript application
│   ├── src/
│   │   ├── App.tsx          # Main application component
│   │   ├── components/      # Reusable UI components
│   │   └── services/        # API service layer
│   └── package.json         # Frontend dependencies
│
├── backend/                 # Python FastAPI backend
│   ├── .venv/
│   │   └── app/
│   │       ├── main.py      # FastAPI server & room management
│   │       ├── livekit_agent.py  # Voice processing agent
│   │       └── config.py    # Configuration management
│   └── .env                 # Environment variables
│
└── README.md               # This file
```

## 🚀 Quick Start

### Prerequisites

- **Node.js** 18+ and npm
- **Python** 3.11+
- **LiveKit** account (free tier available)
- **API Keys** for speech services (optional but recommended)

### 1. Clone & Setup

```bash
git clone <your-repo-url>
cd "BrainCx AI"
```

### 2. Backend Setup

```bash
cd backend

# Create virtual environment
python -m venv .venv

# Activate virtual environment
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

# Install dependencies
pip install fastapi uvicorn livekit-server-sdk-python
pip install faster-whisper openai aiohttp soundfile scipy numpy
pip install deepgram-sdk  # Optional: for enhanced speech recognition
pip install python-dotenv pydantic-settings
```

### 3. Frontend Setup

```bash
cd ../frontend
npm install
```

### 4. Configuration

Create `.env` file in the `backend` directory:

```env
# LiveKit Configuration (Required)
LIVEKIT_URL=wss://your-livekit-url
LIVEKIT_API_KEY=your-api-key
LIVEKIT_API_SECRET=your-api-secret

# AI Configuration
SYSTEM_PROMPT=You are a helpful and friendly AI assistant.

# Speech Recognition (Optional - improves quality)
DEEPGRAM_API_KEY=your-deepgram-key

# LLM Services (Choose one or both)
OPENAI_API_KEY=your-openai-key
GROQ_API_KEY=your-groq-key

# Text-to-Speech (Optional - improves voice quality)
ELEVEN_API_KEY=your-elevenlabs-key
ELEVEN_VOICE_ID=your-voice-id
```

### 5. Run the Application

**Backend** (Terminal 1):
```bash
cd backend/.venv
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**Frontend** (Terminal 2):
```bash
cd frontend
npm start
```

Visit `http://localhost:3000` to use the voice assistant!

## 🔧 API Keys Setup

### Required: LiveKit
1. Sign up at [LiveKit Cloud](https://cloud.livekit.io/)
2. Create a new project
3. Copy API Key, Secret, and WebSocket URL

### Optional but Recommended:

**Deepgram** (Enhanced Speech Recognition):
1. Sign up at [Deepgram](https://console.deepgram.com/)
2. Get API key from dashboard
3. Provides superior accuracy over local Whisper

**Groq** (Fast AI Responses):
1. Sign up at [Groq](https://console.groq.com/)
2. Get API key for Llama models
3. Lightning-fast response times

**ElevenLabs** (Premium Voice):
1. Sign up at [ElevenLabs](https://elevenlabs.io/)
2. Get API key and select a voice ID
3. High-quality, natural-sounding speech

**OpenAI** (Reliable AI):
1. Get API key from [OpenAI](https://platform.openai.com/)
2. Fallback for when Groq is unavailable

## 🎛️ Usage

### Starting a Conversation
1. **Grant Microphone Permission** when prompted
2. **Click the Microphone Button** to start
3. **Watch the Status Indicator** for connection state
4. **Speak Naturally** when you see the frequency visualization
5. **Wait for AI Response** after a brief pause

### Tips for Best Results
- **Speak Clearly** at normal conversational pace
- **Minimize Background Noise** for better recognition
- **Wait for Visual Feedback** before speaking
- **Use Normal Volume** - no need to shout or whisper
- **Brief Pauses** help trigger AI responses

## 🔧 Technical Details

### Audio Processing Pipeline
1. **Microphone Capture**: LiveKit WebRTC audio stream
2. **Format Detection**: Auto-detect int16/float32 audio data
3. **Audio Enhancement**: DC removal, normalization, optional filtering
4. **Voice Activity Detection**: Smart silence/speech detection
5. **Speech Recognition**: Deepgram → Whisper fallback
6. **Hallucination Filtering**: Remove repetitive/nonsensical text

### Real-time Features
- **60fps Audio Visualization**: Web Audio API frequency analysis
- **Low-latency Voice**: Optimized audio pipeline
- **Live Transcription**: Real-time conversation display
- **Connection Status**: Visual feedback for all states

### Performance Optimizations
- **Smart Fallbacks**: Multiple STT/LLM/TTS options
- **Efficient Polling**: Optimized transcript updates
- **Memory Management**: Context window management
- **Error Recovery**: Graceful handling of service failures

## 🛠️ Development

### Backend Development
```bash
cd backend/.venv
python -m uvicorn app.main:app --reload --port 8000
```

### Frontend Development
```bash
cd frontend
npm start
```

### Key Files
- `frontend/src/App.tsx` - Main React component with UI and audio
- `backend/.venv/app/main.py` - FastAPI server and room management
- `backend/.venv/app/livekit_agent.py` - Voice processing agent
- `backend/.venv/app/config.py` - Configuration management

## 📱 Browser Compatibility

- **Chrome/Edge**: Full support with best performance
- **Firefox**: Full support
- **Safari**: Full support (requires HTTPS for microphone)
- **Mobile**: Responsive design works on all devices

## 🔒 Security Notes

- **HTTPS Required**: Microphone access requires secure context
- **API Keys**: Keep all API keys in `.env` file (never commit)
- **CORS**: Backend configured for frontend domain
- **Permissions**: Browser will request microphone permission

## 🐛 Troubleshooting

### Common Issues

**"Microphone access denied"**
- Check browser permissions in address bar
- Ensure HTTPS (required for microphone)
- Try refreshing the page

**"No audio detected"**
- Check microphone isn't muted
- Try different microphone in system settings
- Check browser's microphone permissions

**"Connection failed"**
- Verify LiveKit credentials in `.env`
- Check backend server is running on port 8000
- Ensure no firewall blocking connections

**"Poor transcription quality"**
- Add Deepgram API key for better accuracy
- Check microphone positioning
- Reduce background noise

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## 🙏 Acknowledgments

- **LiveKit** - Real-time audio infrastructure
- **Deepgram** - Advanced speech recognition
- **OpenAI/Groq** - Large language models
- **ElevenLabs** - High-quality text-to-speech
- **React** - Frontend framework
- **FastAPI** - Backend framework

## 📞 Support

If you encounter any issues or have questions:

1. Check the troubleshooting section above
2. Review the configuration requirements
3. Ensure all API keys are properly set
4. Check browser console for error messages

---

**Built with ❤️ for seamless voice AI interactions**

