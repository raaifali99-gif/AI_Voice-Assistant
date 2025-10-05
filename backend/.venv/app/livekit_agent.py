import asyncio
from typing import AsyncIterator
from faster_whisper import WhisperModel
import numpy as np
import io
import soundfile as sf
from openai import AsyncOpenAI
import aiohttp
import time
from app.config import get_settings
from livekit.agents import AutoSubscribe
from livekit import rtc
# JWT is not needed for this implementation
from pydantic_settings import BaseSettings
from dotenv import load_dotenv
try:
    from deepgram import DeepgramClient, PrerecordedOptions, FileSource
    DEEPGRAM_AVAILABLE = True
except ImportError:
    DEEPGRAM_AVAILABLE = False
    print("Deepgram SDK not available. Install with: pip install deepgram-sdk")
# -----------------------------
# Settings & Clients
# -----------------------------
import os

# loads .env from backend folder
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))

s = get_settings()

client = AsyncOpenAI()

# Whisper model (CPU/GPU)
model = WhisperModel("small", device="cpu", compute_type="int8")

# Deepgram client
deepgram_client = None
if DEEPGRAM_AVAILABLE and s.DEEPGRAM_API_KEY:
    try:
        deepgram_client = DeepgramClient(s.DEEPGRAM_API_KEY)
        print("✅ Deepgram client initialized")
    except Exception as e:
        print(f"⚠️ Failed to initialize Deepgram client: {e}")
else:
    print("⚠️ Deepgram not available - missing SDK or API key")

# ElevenLabs TTS
ELEVEN_API_KEY = s.ELEVEN_API_KEY
VOICE_ID = s.ELEVEN_VOICE_ID
ELEVEN_BASE = "https://api.elevenlabs.io"

# Flag to skip mic frames while TTS is playing
tts_playing = False

# -----------------------------
# Transcription
# -----------------------------
async def transcribe_audio_to_text(audio_chunks: list[bytes]) -> str:
    """
    Transcribe audio to text using Deepgram (primary) with Whisper fallback.
    Optimized for earbuds microphone input.
    """
    # Combine all audio chunks into single bytes
    audio_bytes = b"".join(audio_chunks)
    
    if len(audio_bytes) == 0:
        return ""
    
    try:
        # Convert raw PCM to numpy array 
        audio_data = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        
        print(f"Original audio: {len(audio_data)} samples, {len(audio_data)/48000:.2f}s at 48kHz")
        
        # Audio preprocessing for better compatibility
        # 1. Remove DC offset
        audio_data = audio_data - np.mean(audio_data)
        
        # 2. Gentle normalization to preserve dynamics
        max_val = np.max(np.abs(audio_data))
        if max_val > 0:
            audio_data = audio_data / max_val * 0.7
        
        # 3. Basic audio filtering (earbuds optimization removed)
        audio_filtered = audio_data
        print(f"🎛️ Using basic audio processing")
        
        # 4. Resample from 48kHz to 16kHz
        original_sample_rate = 48000
        target_sample_rate = 16000
        
        if len(audio_filtered) > 0:
            try:
                from scipy import signal
                audio_resampled = signal.resample(audio_filtered, int(len(audio_filtered) * target_sample_rate / original_sample_rate))
            except ImportError:
                print("Scipy not available, using simple downsampling")
                audio_resampled = audio_filtered[::3]
        else:
            audio_resampled = audio_filtered
        
        print(f"Resampled audio: {len(audio_resampled)} samples, {len(audio_resampled)/target_sample_rate:.2f}s at 16kHz")
        
        # 5. Audio analysis
        rms_energy = np.sqrt(np.mean(audio_resampled**2))
        max_amplitude = np.max(np.abs(audio_resampled))
        print(f"Audio stats: RMS={rms_energy:.6f}, Max={max_amplitude:.6f}")
        
        if rms_energy < 0.0001:
            print("❌ Audio energy too low, likely silence")
            return ""
        
        print(f"✅ Audio energy sufficient: {rms_energy:.6f}")
        
        # 6. Skip Deepgram for now due to SDK issues
        # TODO: Re-enable Deepgram once SDK issues are resolved
        print("⚠️ Deepgram temporarily disabled due to SDK issues")
        
        # 7. Fallback to Whisper transcription with improved settings
        print("🤖 Using Whisper for transcription...")
        
        # Additional audio quality check and cleanup
        if len(audio_resampled) < 1600:  # Less than 0.1 seconds at 16kHz
            print("❌ Audio too short for reliable transcription")
            return ""
        
        # Ensure audio is properly normalized for Whisper
        audio_whisper = audio_resampled.copy()
        
        # Remove any remaining DC bias
        audio_whisper = audio_whisper - np.mean(audio_whisper)
        
        # Check for clipping/saturation in original audio
        max_val = np.max(np.abs(audio_whisper))
        clipped_samples = np.sum(np.abs(audio_whisper) > 0.95)
        clipping_ratio = clipped_samples / len(audio_whisper) if len(audio_whisper) > 0 else 0
        
        if clipping_ratio > 0.1:  # More than 10% clipped
            print(f"⚠️ WARNING: Audio appears clipped ({clipping_ratio:.1%} of samples at max)")
            print("   This may cause transcription issues. Check microphone levels.")
        
        # More conservative normalization to prevent artifacts
        if max_val > 0:
            if max_val > 0.95:  # Likely clipped
                audio_whisper = audio_whisper / max_val * 0.7  # More conservative
            else:
                audio_whisper = audio_whisper / max_val * 0.8  # Normal case
        
        # Check for silence again after processing
        final_rms = np.sqrt(np.mean(audio_whisper**2))
        if final_rms < 0.001:
            print("❌ Audio still too quiet after processing")
            return ""
        
        print(f"📊 Final audio stats: RMS={final_rms:.6f}, Length={len(audio_whisper)/16000:.2f}s")
        
        # Anti-hallucination Whisper parameters
        segments, info = model.transcribe(
            audio_whisper,
            # Core parameters
            beam_size=1,  # Single beam to reduce hallucinations
            language="en",
            
            # Disable problematic features
            condition_on_previous_text=False,
            vad_filter=False,
            
            # Aggressive anti-hallucination settings
            temperature=0.0,  # Completely deterministic
            compression_ratio_threshold=2.0,  # Stricter compression check
            log_prob_threshold=-0.5,  # Much stricter quality threshold
            no_speech_threshold=0.8,  # Very high no-speech threshold
            
            # Advanced anti-repetition parameters
            patience=0.5,  # Less patience for repetitive patterns
            length_penalty=0.8,  # Penalize overly long outputs
            suppress_tokens=[-1],
            
            # No prefix to avoid bias
            prefix="",
            
            # Strict hallucination detection
            hallucination_silence_threshold=0.2,  # More aggressive
            
            # Maximum repetition penalty
            repetition_penalty=1.5,  # Strong penalty for repetitions
            without_timestamps=True,  # Disable timestamps to reduce artifacts
        )
        
        print(f"📝 Whisper detected language: {info.language} (confidence: {info.language_probability:.3f})")
        
        # More strict segment filtering for quality
        filtered_segments = []
        for segment in segments:
            # Check log probability if available
            if hasattr(segment, 'avg_logprob'):
                if segment.avg_logprob > -1.0:  # Stricter threshold
                    filtered_segments.append(segment)
                else:
                    print(f"⚠️ Rejected segment '{segment.text}' (low confidence: {segment.avg_logprob:.3f})")
            else:
                # If no log prob, check text quality
                text_clean = segment.text.strip()
                if len(text_clean) > 0 and not _is_likely_hallucination(text_clean):
                    filtered_segments.append(segment)
                else:
                    print(f"⚠️ Rejected segment '{text_clean}' (likely hallucination)")
        
        text = " ".join(segment.text.strip() for segment in filtered_segments)
        print(f"🤖 Whisper transcription: '{text}' ({len(filtered_segments)} segments)")
        
        return text.strip()
        
    except Exception as e:
        print(f"STT Error: {e}")
        import traceback
        traceback.print_exc()
        return ""

def _is_likely_hallucination(text: str) -> bool:
    """Detect likely hallucinated text from Whisper"""
    text_lower = text.lower().strip()
    
    # Empty or very short
    if len(text_lower) < 2:
        return True
    
    # Common hallucination patterns
    hallucination_patterns = [
        "thank you",
        "thanks for watching",
        "subscribe",
        "like and subscribe",
        "uh",
        "um",
        "...",
        "music",
        "[music]",
        "(music)",
        "applause",
        "[applause]",
        "laughter",
        "[laughter]",
    ]
    
    # Check for exact matches or very similar
    for pattern in hallucination_patterns:
        if pattern in text_lower or text_lower == pattern:
            return True
    
    # Check for repetitive word patterns (like "no, no, no...")
    words = text_lower.replace(",", "").replace(".", "").split()
    if len(words) > 3:
        # Count most common word
        word_counts = {}
        for word in words:
            word_counts[word] = word_counts.get(word, 0) + 1
        
        if word_counts:
            max_count = max(word_counts.values())
            total_words = len(words)
            repetition_ratio = max_count / total_words
            
            # If one word makes up more than 70% of the text, it's likely a hallucination
            if repetition_ratio > 0.7:
                most_common_word = max(word_counts, key=word_counts.get)
                print(f"⚠️ Detected repetitive pattern: '{most_common_word}' appears {max_count}/{total_words} times ({repetition_ratio:.1%})")
                return True
    
    # Check for repetitive characters
    if len(set(text_lower.replace(" ", ""))) < 3 and len(text_lower) > 5:
        return True
    
    # Check for nonsensical character combinations
    vowels = "aeiou"
    consonants = "bcdfghjklmnpqrstvwxyz"
    if len(text_lower) > 3:
        clean_text = text_lower.replace(" ", "").replace(",", "").replace(".", "")
        if clean_text:
            vowel_ratio = sum(1 for c in clean_text if c in vowels) / len(clean_text)
            consonant_ratio = sum(1 for c in clean_text if c in consonants) / len(clean_text)
            
            # Too many consonants or too few vowels suggests garbled text
            if consonant_ratio > 0.8 or vowel_ratio < 0.1:
                return True
    
    return False

# -----------------------------
# LLM
# -----------------------------
async def complete_with_llm(messages: list[dict]) -> str:
    # Try Groq first for faster responses
    if s.GROQ_API_KEY:
        try:
            print("Using Groq LLM...")
            async with aiohttp.ClientSession() as session:
                headers = {
                    "Authorization": f"Bearer {s.GROQ_API_KEY}",
                    "Content-Type": "application/json"
                }
                payload = {
                    "model": "llama-3.1-8b-instant",  # Updated model
                    "messages": messages,
                    "temperature": 0.7,
                    "max_tokens": 150
                }
                async with session.post("https://api.groq.com/openai/v1/chat/completions", 
                                      headers=headers, json=payload) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        return data["choices"][0]["message"]["content"]
                    else:
                        error_text = await resp.text()
                        print(f"Groq failed: {resp.status}, {error_text}")
        except Exception as e:
            print(f"Groq error: {e}")
    
    # Fallback to OpenAI
    try:
        print("Using OpenAI LLM...")
        resp = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            temperature=0.7
        )
        return resp.choices[0].message.content
    except Exception as e:
        print("LLM error:", e)
        return "Sorry, I didn't get that!"

# -----------------------------
# ElevenLabs TTS - FIXED VERSION
# -----------------------------
async def synthesize_tts_to_pcm(reply_text: str) -> AsyncIterator[bytes]:
    if not ELEVEN_API_KEY or not VOICE_ID:
        print("ElevenLabs credentials missing, using placeholder TTS")
        # Generate silence as placeholder
        silence = np.zeros(16000, dtype=np.int16)  # 1 second of silence
        yield silence.tobytes()
        return
    
    print(f"🎤 Using ElevenLabs TTS with voice ID: {VOICE_ID}")
    print(f"🔑 ElevenLabs API Key: {ELEVEN_API_KEY[:10]}...")
    
    # Use streaming API for faster response
    url = f"{ELEVEN_BASE}/v1/text-to-speech/{VOICE_ID}/stream"
    headers = {
        "xi-api-key": ELEVEN_API_KEY, 
        "Content-Type": "application/json",
        "Accept": "audio/mpeg"
    }
    payload = {
        "text": reply_text, 
        "model_id": "eleven_turbo_v2",  # Faster model
        "voice_settings": {
            "stability": 0.5,
            "similarity_boost": 0.8,
            "style": 0.2,
            "use_speaker_boost": True
        }
    }
    print(f"🚀 TTS Streaming URL: {url}")
    print(f"📝 TTS Payload: {payload}")

    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
            async with session.post(url, headers=headers, json=payload) as resp:
                print(f"⚡ ElevenLabs response status: {resp.status}")
                if resp.status != 200:
                    text = await resp.text()
                    print(f"❌ ElevenLabs TTS failed: {resp.status}, {text}")
                    # Fallback to silence
                    silence = np.zeros(16000, dtype=np.int16)
                    yield silence.tobytes()
                    return
                
                # Stream the audio data as it comes
                audio_chunks = []
                async for chunk in resp.content.iter_chunked(8192):
                    audio_chunks.append(chunk)
                
                data = b''.join(audio_chunks)
                print(f"✅ ElevenLabs TTS success: received {len(data)} bytes")

        # Process MP3 audio
        audio_buffer = io.BytesIO(data)
        try:
            audio, sr = sf.read(audio_buffer, dtype="int16")
            print(f"🎵 TTS audio: sample_rate={sr}, length={len(audio)}, duration={len(audio)/sr:.2f}s")
            
            # Resample to 16kHz if needed
            if sr != 16000:
                from scipy import signal
                audio = signal.resample(audio, int(len(audio) * 16000 / sr)).astype(np.int16)
                sr = 16000
                print(f"🔄 Resampled to 16kHz: {len(audio)} samples")
            
            raw = audio.tobytes()
            frame_size = 16000  # Smaller frames for lower latency
            frame_count = 0
            for i in range(0, len(raw), frame_size):
                frame_count += 1
                yield raw[i:i+frame_size]
            print(f"🎯 TTS: yielded {frame_count} audio frames")
        except Exception as e:
            print(f"❌ Audio processing error: {e}")
            silence = np.zeros(16000, dtype=np.int16)
            yield silence.tobytes()
    except Exception as e:
        print(f"TTS Error: {e}")
        # Fallback to silence
        silence = np.zeros(16000, dtype=np.int16)
        yield silence.tobytes()

# -----------------------------
# Wait for User Speech (VAD + End-of-speech)
# -----------------------------
async def _wait_for_user_utterance(room: rtc.Room) -> str | None:
    """
    Real remote participant mic capture with VAD and end-of-speech detection.
    Ignores frames if TTS is playing.
    """
    global tts_playing
    if tts_playing:
        await asyncio.sleep(0.1)
        return None

    silence_threshold = 0.5  # 500 ms - faster capture
    last_voice_time = time.time()
    audio_chunks = []

    # Subscribe to first remote participant's mic
    participants = list(room.remote_participants.values())
    if not participants:
        print("No remote participants found")
        await asyncio.sleep(0.1)
        return None
    participant = participants[0]
    print(f"Found participant: {participant.identity}")

    # Get audio track publications
    audio_pubs = [pub for pub in participant.track_publications.values() 
                  if pub.kind == rtc.TrackKind.KIND_AUDIO and pub.track is not None]
    
    if not audio_pubs:
        print("No audio tracks found")
        await asyncio.sleep(0.1)
        return None
    
    track = audio_pubs[0].track
    print("Audio track found, starting to listen...")

    # Create AudioStream from RemoteAudioTrack
    audio_stream = rtc.AudioStream(track)
    frame_count = 0
    start_time = time.time()
    timeout = 10.0  # 10 second timeout
    
    print("Starting audio collection with AudioStream...")
    
    try:
        # Use AudioStream to receive audio frames
        async for audio_frame_event in audio_stream:
            frame_count += 1
            frame = audio_frame_event.frame
            
            # Convert AudioFrame to PCM bytes properly
            # LiveKit frame.data is memoryview, convert to numpy array first
            audio_bytes = bytes(frame.data)
            
            # Debug: Check audio format
            if frame_count == 1:
                print(f"Audio frame info: sample_rate={frame.sample_rate}, channels={frame.num_channels}, samples={frame.samples_per_channel}")
                print(f"Frame data length: {len(audio_bytes)} bytes")
            
            # Debug: Print raw audio bytes info
            if frame_count <= 3:
                print(f"Frame {frame_count}: Raw bytes length={len(audio_bytes)}, first 16 bytes: {audio_bytes[:16].hex()}")
            
            # Try both int16 and float32 formats to determine the correct one
            try:
                # First try int16 (most common with LiveKit)
                if len(audio_bytes) % 2 != 0:
                    audio_bytes += b'\x00'
                
                audio_int16_direct = np.frombuffer(audio_bytes, dtype=np.int16)
                max_int16 = np.max(np.abs(audio_int16_direct)) if len(audio_int16_direct) > 0 else 0
                
                # Also try float32 interpretation
                if len(audio_bytes) % 4 == 0:
                    audio_float32_test = np.frombuffer(audio_bytes, dtype=np.float32)
                    audio_float32_test = np.nan_to_num(audio_float32_test, nan=0.0, posinf=1.0, neginf=-1.0)
                    max_float32 = np.max(np.abs(audio_float32_test)) if len(audio_float32_test) > 0 else 0
                else:
                    max_float32 = 0
                
                if frame_count <= 3:
                    print(f"Frame {frame_count}: Int16 max={max_int16}, Float32 max={max_float32}")
                    print(f"Frame {frame_count}: Int16 samples: {audio_int16_direct[:5]}")
                    if max_float32 > 0:
                        print(f"Frame {frame_count}: Float32 samples: {audio_float32_test[:5]}")
                
                # Determine which format to use based on which gives reasonable values
                if max_int16 > 100:  # Int16 values should be in range of hundreds to thousands for normal audio
                    # Use int16 directly
                    audio_int16 = audio_int16_direct
                    max_amplitude = max_int16 / 32767.0
                    if frame_count <= 3:
                        print(f"Frame {frame_count}: Using INT16 format, max amplitude: {max_amplitude:.6f}")
                        
                elif max_float32 > 0.001:  # Float32 should be in range 0-1
                    # Use float32, convert to int16
                    audio_float = np.clip(audio_float32_test, -1.0, 1.0)
                    audio_int16 = (audio_float * 32767).astype(np.int16)
                    max_amplitude = max_float32
                    if frame_count <= 3:
                        print(f"Frame {frame_count}: Using FLOAT32 format, max amplitude: {max_amplitude:.6f}")
                        
                else:
                    # Both formats give very small values, might be silence or wrong format
                    audio_int16 = audio_int16_direct  # Default to int16
                    max_amplitude = max_int16 / 32767.0
                    if frame_count <= 3:
                        print(f"Frame {frame_count}: Both formats give small values, defaulting to INT16")
                
                if frame_count == 1:
                    audio_float_for_stats = audio_int16.astype(np.float32) / 32767.0
                    print(f"Audio range: min={audio_float_for_stats.min():.6f}, max={audio_float_for_stats.max():.6f}")
                    print(f"Audio stats: mean={audio_float_for_stats.mean():.6f}, std={audio_float_for_stats.std():.6f}")
                    print(f"Expected format: sample_rate={frame.sample_rate}, channels={frame.num_channels}")
                    
                # Check for actual audio content
                if max_amplitude < 0.001 and frame_count > 10:
                    print("⚠️ WARNING: Audio amplitude very low - may be silence or format issue")
                    
            except Exception as e:
                print(f"Audio conversion error: {e}")
                # Ultimate fallback
                if len(audio_bytes) % 2 != 0:
                    audio_bytes += b'\x00'
                audio_int16 = np.frombuffer(audio_bytes, dtype=np.int16)
                max_amplitude = np.max(np.abs(audio_int16)) / 32767.0 if len(audio_int16) > 0 else 0
                print(f"Using fallback int16: max amplitude: {max_amplitude:.6f}")
            
            pcm_data = audio_int16.tobytes()
            audio_chunks.append(pcm_data)
            
            # Improved VAD with better silence detection
            if len(audio_int16) > 0:
                audio_float_vad = audio_int16.astype(np.float32) / 32767.0
                
                # Check for completely silent audio first
                max_sample = np.max(np.abs(audio_float_vad))
                if max_sample == 0.0:
                    voice_detected = False
                    if frame_count % 50 == 0:  # Less frequent logging for silence
                        print(f"🔇 Frame {frame_count}: Complete silence detected")
                else:
                    # Multiple VAD metrics for actual audio
                    rms = np.sqrt(np.mean(audio_float_vad ** 2))
                    
                    # Zero crossing rate (helps detect speech vs noise)
                    zcr = np.sum(np.diff(np.sign(audio_float_vad)) != 0) / len(audio_float_vad)
                    
                    # Spectral centroid approximation
                    if len(audio_float_vad) >= 4:
                        mid_point = len(audio_float_vad) // 2
                        low_energy = np.mean(audio_float_vad[:mid_point] ** 2)
                        high_energy = np.mean(audio_float_vad[mid_point:] ** 2)
                        spectral_balance = high_energy / (low_energy + 1e-10)
                    else:
                        spectral_balance = 1.0
                    
                    # Adjusted VAD thresholds for proper audio format
                    rms_threshold = 0.001       # Higher threshold for int16 format
                    zcr_min = 0.01              # More reasonable ZCR range
                    zcr_max = 0.4               # Upper limit for speech
                    spectral_min = 0.1          # Spectral balance limits
                    spectral_max = 10.0
                    
                    # VAD decision
                    voice_detected = (
                        rms > rms_threshold and 
                        zcr_min < zcr < zcr_max and 
                        spectral_min < spectral_balance < spectral_max
                    )
                    
                    if frame_count % 100 == 0 or (voice_detected and frame_count % 20 == 0):
                        print(f"🎧 Frame {frame_count}: RMS={rms:.6f}, ZCR={zcr:.3f}, Spectral={spectral_balance:.2f}, Voice={voice_detected}, MaxSample={max_sample:.6f}")
            else:
                voice_detected = False
                
            if voice_detected:
                last_voice_time = time.time()
                if frame_count % 50 == 0:  # Log every 50 frames to avoid spam
                    print(f"Voice detected, frame {frame_count}, chunks: {len(audio_chunks)}")
            
            # Check timeout
            if time.time() - start_time > timeout:
                print("Audio collection timeout")
                break
                
            # Check if we have speech and then silence
            if len(audio_chunks) > 0 and time.time() - last_voice_time > silence_threshold:
                print(f"End of speech detected, total chunks: {len(audio_chunks)}")
                break
                
    except Exception as e:
        print(f"Error during audio collection: {e}")
        return None
    finally:
        # Close the audio stream
        await audio_stream.aclose()

    if not audio_chunks:
        print("No audio chunks collected")
        return None

    # Check if we collected any actual audio data
    total_samples = 0
    non_zero_samples = 0
    for chunk in audio_chunks:
        chunk_array = np.frombuffer(chunk, dtype=np.int16)
        total_samples += len(chunk_array)
        non_zero_samples += np.count_nonzero(chunk_array)
    
    audio_ratio = non_zero_samples / total_samples if total_samples > 0 else 0
    print(f"Processing {len(audio_chunks)} audio chunks...")
    print(f"Audio quality check: {non_zero_samples}/{total_samples} non-zero samples ({audio_ratio:.1%})")
    
    if audio_ratio < 0.01:  # Less than 1% non-zero samples
        print("⚠️ WARNING: Audio appears to be mostly silence. Possible issues:")
        print("   • Microphone is muted or not working")
        print("   • Browser permissions not granted")
        print("   • Wrong audio input device selected")
        print("   • LiveKit audio configuration issue")
        return None
    # Run STT on collected audio chunks
    text = await transcribe_audio_to_text(audio_chunks)
    print(f"Transcribed text: '{text}'")
    return text if text.strip() else None

# -----------------------------
# Run Agent
# -----------------------------
async def run_agent_for_room(room_name: str):
    global tts_playing

    # Create access token for agent
    from livekit.api.access_token import AccessToken, VideoGrants
    at = AccessToken(s.LIVEKIT_API_KEY, s.LIVEKIT_API_SECRET)
    at.with_identity("Assistant")
    grants = VideoGrants(room_join=True, room=room_name)
    at.with_grants(grants)
    token = at.to_jwt()

    room = rtc.Room()
    
    # Create audio source for TTS output
    audio_source = rtc.AudioSource(sample_rate=16000, num_channels=1)
    tts_track = rtc.LocalAudioTrack.create_audio_track("assistant-voice", audio_source)
    
    await room.connect(s.LIVEKIT_URL, token)
    print(f"Assistant joined room: {room_name}")
    
    # Publish TTS audio track
    await room.local_participant.publish_track(tts_track, rtc.TrackPublishOptions())
    print("TTS audio track published")

    # Conversation context
    conversation = [
        {"role": "system", "content": s.SYSTEM_PROMPT}
    ]

    try:
        while True:
            # Wait for user speech
            user_text = await _wait_for_user_utterance(room)
            if not user_text:
                await asyncio.sleep(0.1)
                continue
            
            print(f"User said: '{user_text}'")
            
            # Add to transcript
            from app.main import add_transcript
            add_transcript(room_name, "user", user_text)
            
            # Add to conversation context
            conversation.append({"role": "user", "content": user_text})
            
            # Get AI response
            reply = await complete_with_llm(conversation)
            print(f"AI reply: '{reply}'")
            
            # Add to transcript
            add_transcript(room_name, "assistant", reply)
            
            # Add to conversation context
            conversation.append({"role": "assistant", "content": reply})
            
            # Keep conversation context manageable
            if len(conversation) > 10:
                conversation = conversation[:1] + conversation[-8:]
            
            # Synthesize and play TTS
            tts_playing = True
            try:
                async for audio_chunk in synthesize_tts_to_pcm(reply):
                    if audio_chunk:
                        # Convert bytes to AudioFrame
                        pcm_frame = np.frombuffer(audio_chunk, dtype=np.int16)
                        frame = rtc.AudioFrame(
                            data=pcm_frame,
                            sample_rate=16000,
                            num_channels=1,
                            samples_per_channel=len(pcm_frame)
                        )
                        await audio_source.capture_frame(frame)
            finally:
                tts_playing = False
                
    except Exception as e:
        print(f"Agent error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        await room.disconnect()
        print("Agent disconnected")
