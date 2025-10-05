import React, { useRef, useState } from 'react';
import { Room, RoomEvent, createLocalAudioTrack, LocalAudioTrack } from 'livekit-client';

const BACKEND_URL = 'http://localhost:8000';

function App() {
  const [connected, setConnected] = useState(false);
  const [transcripts, setTranscripts] = useState<Array<{role: string, text: string, timestamp: number}>>([]);
  const [lastPollTime, setLastPollTime] = useState<string>('Never');
  const [microphoneStatus, setMicrophoneStatus] = useState<'idle' | 'requesting' | 'granted' | 'denied' | 'error'>('idle');
  const [audioLevel, setAudioLevel] = useState(0);
  const [frequencyData, setFrequencyData] = useState<Uint8Array>(new Uint8Array(32));
  const [sessionStarted, setSessionStarted] = useState(false);
  const [systemPrompt, setSystemPrompt] = useState('Hi, I am an AI Voice Assistant how may I help you 🤖');
  const [voiceOnlyMode, setVoiceOnlyMode] = useState(false);
  const roomRef = useRef<Room | null>(null);
  const transcriptEndRef = useRef<HTMLDivElement>(null);
  const audioAnalyserRef = useRef<AnalyserNode | null>(null);
  const animationFrameRef = useRef<number | null>(null);
  
  // Fixed values for room and user
  const roomName = 'demo';
  const identity = 'user-' + Math.floor(Math.random() * 1000);

  // This useEffect is now handled in connect() function

  const connect = async () => {
    try {
      setMicrophoneStatus('requesting');
      
      // 1️⃣ fetch token from backend
      const tokenRes = await fetch(`${BACKEND_URL}/token`, {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify({ room_name: roomName, identity }),
      }).then(r => r.json());

      const url: string = tokenRes.url;
      const token: string = tokenRes.token;

      // 2️⃣ create Room and connect
      const room = new Room();
      await room.connect(url, token);
      roomRef.current = room;
      console.log('✅ Connected to room:', roomName);
      console.log('Local participant:', room.localParticipant.identity);

      // Auto-subscribe to remote tracks
      room.on(RoomEvent.TrackSubscribed, (track, pub, participant) => {
        console.log('🎵 Track subscribed:', track.kind, 'from', participant.identity);
        if (track.kind === 'audio') {
          const el = track.attach() as HTMLAudioElement;
          el.autoplay = true;
          document.getElementById('audio-container')?.appendChild(el);
        }
      });

      // Listen for participant events
      room.on(RoomEvent.ParticipantConnected, (participant) => {
        console.log('👤 Participant joined:', participant.identity);
      });

      // 3️⃣ create and publish mic track with enhanced settings
      console.log('🎤 Creating microphone track...');
      
      try {
        // Create audio track with specific constraints
        const micTrack = await createLocalAudioTrack({
          echoCancellation: true,
          noiseSuppression: false,
          autoGainControl: true,
          sampleRate: 48000,
          channelCount: 1,
        });
        
        console.log('🎧 Microphone track settings:', {
          deviceId: micTrack.mediaStreamTrack.getSettings().deviceId,
          sampleRate: micTrack.mediaStreamTrack.getSettings().sampleRate,
          autoGainControl: micTrack.mediaStreamTrack.getSettings().autoGainControl,
          echoCancellation: micTrack.mediaStreamTrack.getSettings().echoCancellation,
          noiseSuppression: micTrack.mediaStreamTrack.getSettings().noiseSuppression,
        });
        
        await room.localParticipant.publishTrack(micTrack as LocalAudioTrack, {
          name: 'microphone',
        });
        console.log('✅ Microphone track published');
        setMicrophoneStatus('granted');
        
        // Setup audio analysis for frequency visualization
        setupAudioAnalysis(micTrack.mediaStreamTrack);
        
      } catch (micError) {
        console.error('❌ Microphone access failed:', micError);
        setMicrophoneStatus('denied');
        throw micError;
      }

      // 4️⃣ call backend to start AI agent with system prompt
      const sessionPayload: any = { room_name: roomName };
      if (systemPrompt.trim()) {
        sessionPayload.system_prompt = systemPrompt.trim();
      }
      
      await fetch(`${BACKEND_URL}/session`, {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify(sessionPayload),
      });

      setConnected(true);
      setSessionStarted(true);
      setVoiceOnlyMode(true);
      
      // Start polling for transcripts immediately
      startTranscriptPolling();
    } catch (err) {
      console.error('Failed to connect:', err);
      setMicrophoneStatus('error');
      alert('Failed to connect. Please check microphone permissions and try again.');
    }
  };

  const startTranscriptPolling = () => {
    console.log('🔄 Starting transcript polling...');
    
    // Clear any existing interval first
    if ((window as any).transcriptInterval) {
      console.log('🛑 Clearing existing polling interval');
      clearInterval((window as any).transcriptInterval);
    }
    
    const pollTranscripts = async () => {
      try {
        console.log(`🔍 Polling transcripts for room: ${roomName}`);
        const response = await fetch(`${BACKEND_URL}/transcript?room=${roomName}`);
        
        if (!response.ok) {
          console.error('❌ Transcript fetch failed:', response.status, response.statusText);
          setLastPollTime('Error: ' + new Date().toLocaleTimeString());
          return;
        }
        
        const newTranscripts = await response.json();
        console.log('✅ Received transcripts:', newTranscripts.length, 'items');
        console.log('📄 Transcript data:', newTranscripts);
        
        // Force update transcripts state
        setTranscripts([...newTranscripts]);
        setLastPollTime(new Date().toLocaleTimeString());
        
        // Auto-scroll to bottom when new transcripts arrive
        if (newTranscripts.length > 0) {
          setTimeout(() => {
            transcriptEndRef.current?.scrollIntoView({ behavior: 'smooth' });
          }, 100);
        }
      } catch (error) {
        console.error('❌ Failed to fetch transcripts:', error);
        setLastPollTime('Error: ' + new Date().toLocaleTimeString());
      }
    };

    // Initial fetch immediately
    pollTranscripts();
    
    // Poll every 2 seconds for better stability
    const interval = setInterval(pollTranscripts, 2000);
    console.log('⏰ Polling interval started with ID:', interval);
    
    // Store interval to clear later
    (window as any).transcriptInterval = interval;
  };

  // Setup audio analysis for frequency visualization
  const setupAudioAnalysis = (mediaStreamTrack: MediaStreamTrack) => {
    try {
      const audioContext = new (window.AudioContext || (window as any).webkitAudioContext)();
      const source = audioContext.createMediaStreamSource(new MediaStream([mediaStreamTrack]));
      const analyser = audioContext.createAnalyser();
      
      analyser.fftSize = 256;
      analyser.smoothingTimeConstant = 0.8;
      source.connect(analyser);
      
      audioAnalyserRef.current = analyser;
      
      // Start the audio level monitoring
      const updateAudioLevel = () => {
        if (audioAnalyserRef.current) {
          const dataArray = new Uint8Array(audioAnalyserRef.current.frequencyBinCount);
          audioAnalyserRef.current.getByteFrequencyData(dataArray);
          
          // Calculate average volume
          const average = dataArray.reduce((a, b) => a + b) / dataArray.length;
          const normalizedLevel = Math.min(average / 128, 1); // Normalize to 0-1
          
          setAudioLevel(normalizedLevel);
          
          // Create frequency data for circular visualization
          const frequencyBins = 32;
          const frequencyData = new Uint8Array(frequencyBins);
          const binSize = Math.floor(dataArray.length / frequencyBins);
          
          for (let i = 0; i < frequencyBins; i++) {
            let sum = 0;
            for (let j = 0; j < binSize; j++) {
              sum += dataArray[i * binSize + j];
            }
            frequencyData[i] = sum / binSize;
          }
          
          setFrequencyData(frequencyData);
          animationFrameRef.current = requestAnimationFrame(updateAudioLevel);
        }
      };
      
      updateAudioLevel();
      console.log('🎵 Audio analysis setup complete');
    } catch (error) {
      console.error('❌ Failed to setup audio analysis:', error);
    }
  };

  const disconnect = async () => {
    const room = roomRef.current;
    if (room) {
      room.disconnect();
      roomRef.current = null;
    }
    setConnected(false);
    setMicrophoneStatus('idle');
    setAudioLevel(0);
    setFrequencyData(new Uint8Array(32));
    setSessionStarted(false);
    setVoiceOnlyMode(false);
    setSystemPrompt('');
    setTranscripts([]);

    // Stop audio analysis
    if (animationFrameRef.current) {
      cancelAnimationFrame(animationFrameRef.current);
      animationFrameRef.current = null;
    }
    audioAnalyserRef.current = null;

    // Stop transcript polling
    if ((window as any).transcriptInterval) {
      console.log('🛑 Stopping transcript polling...');
      clearInterval((window as any).transcriptInterval);
      (window as any).transcriptInterval = null;
    }

    // clean up remote audio
    const container = document.getElementById('audio-container');
    if (container) container.innerHTML = '';
  };

  const clearTranscripts = () => {
    setTranscripts([]);
  };

  // Microphone status display helper
  const getMicrophoneStatusDisplay = () => {
    switch (microphoneStatus) {
      case 'idle':
        return { text: 'Ready to start', color: '#6c757d', icon: '🎤' };
      case 'requesting':
        return { text: 'Requesting microphone access...', color: '#ffc107', icon: '⏳' };
      case 'granted':
        return { text: 'Microphone connected', color: '#28a745', icon: '✅' };
      case 'denied':
        return { text: 'Microphone access denied', color: '#dc3545', icon: '❌' };
      case 'error':
        return { text: 'Connection error', color: '#dc3545', icon: '⚠️' };
      default:
        return { text: 'Unknown status', color: '#6c757d', icon: '❓' };
    }
  };

  const micStatus = getMicrophoneStatusDisplay();

  const handleStartSession = () => {
    // Always use the default system prompt when starting without custom prompt
    connect();
  };


  return (
    <>
      {/* CSS Animations */}
      <style>{`
        @keyframes pulse {
          0% {
            opacity: 0.4;
            transform: scale(1);
          }
          50% {
            opacity: 0.8;
            transform: scale(1.05);
          }
          100% {
            opacity: 0.4;
            transform: scale(1);
          }
        }
        
        @keyframes ripple {
          0% {
            transform: scale(0.8);
            opacity: 1;
          }
          100% {
            transform: scale(2);
            opacity: 0;
          }
        }
      `}</style>
      
      <div style={{
        minHeight: '100vh',
        background: 'linear-gradient(135deg, #1a0e3a 0%, #0d0520 100%)',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        padding: '20px',
        fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif'
      }}>
      {/* Header */}
      <div style={{
        textAlign: 'center',
        marginBottom: '40px',
        marginTop: '60px'
      }}>
        <h1 style={{
          fontSize: '3rem',
          fontWeight: '700',
          color: 'white',
          margin: '0',
          textShadow: '0 2px 10px rgba(0,0,0,0.3)'
        }}>
          🧠 BrainCx AI
        </h1>
        <p style={{
          fontSize: '1.2rem',
          color: 'rgba(255,255,255,0.9)',
          margin: '10px 0 0 0',
          fontWeight: '300'
        }}>
          {voiceOnlyMode ? 'Voice-Only Mode Active' : 'Voice AI Assistant'}
        </p>
      </div>

      {/* System Prompt Display */}
      <div style={{
        textAlign: 'center',
        marginBottom: '30px',
        maxWidth: '600px'
      }}>
        <p style={{
          fontSize: '1.2rem',
          color: 'white',
          margin: '0 0 20px 0',
          lineHeight: '1.6',
          textShadow: '0 2px 10px rgba(0,0,0,0.3)'
        }}>
          {systemPrompt}
        </p>
      </div>

      {/* Microphone Status Display */}
      {!sessionStarted && (
        <div style={{
          textAlign: 'center',
          marginBottom: '50px',
          maxWidth: '600px'
        }}>
          <div style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: '12px',
            padding: '15px 25px',
            backgroundColor: 'rgba(255,255,255,0.1)',
            backdropFilter: 'blur(10px)',
            borderRadius: '25px',
            border: '1px solid rgba(255,255,255,0.2)',
            maxWidth: '300px',
            margin: '0 auto'
          }}
          >
            <div style={{
              width: '12px',
              height: '12px',
              borderRadius: '50%',
              backgroundColor: micStatus.color,
              boxShadow: `0 0 10px ${micStatus.color}50`
            }} />
            <span style={{
              color: 'white',
              fontSize: '1rem',
              fontWeight: '500'
            }}>
              {micStatus.text}
            </span>
          </div>
        </div>
      )}


      {/* Microphone Status (during session) */}
      {sessionStarted && (
        <div style={{
          backgroundColor: 'rgba(255,255,255,0.1)',
          backdropFilter: 'blur(10px)',
          borderRadius: '15px',
          padding: '20px 30px',
          marginBottom: '40px',
          border: '1px solid rgba(255,255,255,0.2)',
          display: 'flex',
          alignItems: 'center',
          gap: '12px'
        }}>
          <span style={{ fontSize: '1.5rem' }}>{micStatus.icon}</span>
          <span style={{
            color: micStatus.color,
            fontSize: '1.1rem',
            fontWeight: '500'
          }}>
            {micStatus.text}
          </span>
          {voiceOnlyMode && (
            <div style={{
              marginLeft: 'auto',
              padding: '5px 12px',
              borderRadius: '15px',
              background: 'rgba(40, 167, 69, 0.2)',
              border: '1px solid rgba(40, 167, 69, 0.3)',
              color: '#28a745',
              fontSize: '0.9rem',
              fontWeight: '600'
            }}>
              🗣️ Voice Only
            </div>
          )}
        </div>
      )}

      {/* Circular Microphone Button with Frequency Visualizer */}
      <div style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        gap: '30px'
      }}>
        <div style={{
          position: 'relative',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center'
        }}>
          {/* Dynamic Audio Glow Effect - Shows when session is active */}
          {sessionStarted && (
            <>
              {/* Base glow ring - always visible when session active */}
              <div style={{
                position: 'absolute',
                width: '100px',
                height: '100px',
                borderRadius: '50%',
                background: `radial-gradient(circle, rgba(0, 255, 255, 0.3) 0%, rgba(0, 200, 255, 0.2) 50%, transparent 100%)`,
                filter: 'blur(8px)',
                transition: 'all 0.2s ease-out'
              }} />
              
              {/* Dynamic glow ring - responds to audio */}
              <div style={{
                position: 'absolute',
                width: `${90 + audioLevel * 50}px`,
                height: `${90 + audioLevel * 50}px`,
                borderRadius: '50%',
                background: `radial-gradient(circle, rgba(0, 255, 255, ${0.4 + audioLevel * 0.6}) 0%, rgba(0, 200, 255, ${0.3 + audioLevel * 0.4}) 40%, transparent 80%)`,
                filter: `blur(${6 + audioLevel * 15}px)`,
                transition: 'all 0.1s ease-out',
                animation: audioLevel > 0.05 ? 'pulse 0.8s infinite' : 'none'
              }} />
              
              {/* Inner bright glow */}
              <div style={{
                position: 'absolute',
                width: `${70 + audioLevel * 30}px`,
                height: `${70 + audioLevel * 30}px`,
                borderRadius: '50%',
                background: `radial-gradient(circle, rgba(255, 255, 255, ${0.2 + audioLevel * 0.8}) 0%, rgba(100, 255, 255, ${0.1 + audioLevel * 0.6}) 60%, transparent 100%)`,
                filter: `blur(${3 + audioLevel * 8}px)`,
                transition: 'all 0.1s ease-out'
              }} />
              
              {/* Pulsing wave effect when audio is detected */}
              {audioLevel > 0.02 && (
                <div style={{
                  position: 'absolute',
                  width: `${120 + audioLevel * 80}px`,
                  height: `${120 + audioLevel * 80}px`,
                  borderRadius: '50%',
                  border: `3px solid rgba(0, 255, 255, ${0.3 + audioLevel * 0.7})`,
                  filter: `blur(${1 + audioLevel * 6}px)`,
                  animation: 'ripple 1.2s infinite',
                  transition: 'all 0.1s ease-out'
                }} />
              )}
            </>
          )}
          
          {/* Main Microphone Button */}
          <button
            onClick={!connected ? handleStartSession : disconnect}
            disabled={microphoneStatus === 'requesting'}
            style={{
              width: '75px',
              height: '75px',
              borderRadius: '50%',
              border: 'none',
              background: connected 
                ? 'linear-gradient(45deg, #dc3545, #c82333)'
                : microphoneStatus === 'requesting'
                  ? 'linear-gradient(45deg, #ccc, #999)'
                  : 'linear-gradient(45deg,rgb(24, 219, 70), #c3e6cb)',
              color: connected ? 'white' : '#495057',
              cursor: microphoneStatus === 'requesting' ? 'not-allowed' : 'pointer',
              boxShadow: connected
                ? `0 10px 30px rgba(220, 53, 69, ${0.4 + audioLevel * 0.3})`
                : '0 10px 30px rgba(75, 221, 109, 0.3)',
              transition: 'all 0.3s ease',
              transform: connected ? `scale(${1 + audioLevel * 0.1})` : 'scale(1)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontSize: '2rem',
              zIndex: 10
            }}
            onMouseEnter={(e) => {
              if (microphoneStatus !== 'requesting' && !connected) {
                e.currentTarget.style.transform = 'scale(1.1)';
              }
            }}
            onMouseLeave={(e) => {
              if (!connected) {
                e.currentTarget.style.transform = 'scale(1)';
              }
            }}
          >
            {microphoneStatus === 'requesting' ? (
              <span style={{ fontSize: '1.5rem' }}>⏳</span>
            ) : connected ? (
              <span style={{ fontSize: '1.8rem' }}>🎙️</span>
            ) : (
              <span style={{ fontSize: '1.8rem' }}>🎙️</span>
            )}
          </button>
        </div>
        
        {/* Button Label */}
        <div style={{
            textAlign: 'center',
            color: 'white',
            fontSize: '1.2rem',
            fontWeight: '500',
            textShadow: '0 2px 10px rgba(0,0,0,0.3)'
          }}>
            {microphoneStatus === 'requesting' ? (
              'Starting...'
            ) : connected ? (
              'Tap to Stop Recording'
            ) : (
              'Tap to Start Recording'
            )}
          </div>
      </div>

      <div id="audio-container" style={{ display: 'none' }}></div> {/* hidden audio container */}
      
      {/* Voice-Only Guidelines */}
      {connected && voiceOnlyMode && (
        <div style={{
          marginTop: '40px',
          padding: '25px',
          backgroundColor: 'rgba(255,255,255,0.1)',
          backdropFilter: 'blur(10px)',
          borderRadius: '20px',
          border: '1px solid rgba(255,255,255,0.2)',
          maxWidth: '600px',
          width: '100%'
        }}>
          <h4 style={{
            margin: '0 0 15px 0', 
            color: 'white',
            fontSize: '1.3rem',
            fontWeight: '600',
            textAlign: 'center'
          }}>
            🗣️ Voice-Only Mode Active
          </h4>
          <div style={{fontSize: '0.95rem', color: 'rgba(255,255,255,0.9)', lineHeight: '1.6'}}>
            
            <div style={{marginBottom: '8px'}}>• <strong>Pace:</strong> Speak naturally at conversational speed</div>
            <div style={{marginBottom: '8px'}}>• <strong>Volume:</strong> Normal speaking voice (not whisper)</div>
            <div style={{marginBottom: '8px'}}>• <strong>Clarity:</strong> Pronounce words clearly</div>
            <div style={{marginBottom: '8px'}}>• <strong>Pauses:</strong> Brief pause after speaking to trigger AI response</div>
            <div style={{marginBottom: '8px'}}>• <strong>Environment:</strong> Minimize background noise</div>
            
          </div>
        </div>
      )}
      
      {/* Modern Transcript UI */}
      <div style={{
        marginTop: '40px',
        width: '100%',
        maxWidth: '800px'
      }}>
        <div style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          marginBottom: '20px'
        }}>
          <h3 style={{
            margin: '0', 
            color: 'white',
            fontSize: '1.8rem',
            fontWeight: '600',
            textAlign: 'center',
            textShadow: '0 2px 10px rgba(0,0,0,0.3)'
          }}>
            💬 Conversation
          </h3>
          {transcripts.length > 0 && (
            <button
              onClick={clearTranscripts}
              style={{
                padding: '8px 16px',
                backgroundColor: 'rgba(220, 53, 69, 0.2)',
                border: '1px solid rgba(220, 53, 69, 0.3)',
                borderRadius: '20px',
                color: '#dc3545',
                cursor: 'pointer',
                fontSize: '0.9rem',
                fontWeight: '500',
                transition: 'all 0.2s ease',
                backdropFilter: 'blur(10px)'
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.backgroundColor = 'rgba(220, 53, 69, 0.3)';
                e.currentTarget.style.transform = 'scale(1.05)';
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.backgroundColor = 'rgba(220, 53, 69, 0.2)';
                e.currentTarget.style.transform = 'scale(1)';
              }}
            >
              🗑️ Clear
            </button>
          )}
        </div>
        <div style={{
          backgroundColor: 'rgba(255,255,255,0.1)',
          backdropFilter: 'blur(10px)',
          borderRadius: '20px',
          padding: '25px',
          maxHeight: '500px',
          overflowY: 'auto',
          border: '1px solid rgba(255,255,255,0.2)',
          boxShadow: '0 8px 32px rgba(0,0,0,0.1)'
        }}>
          <div style={{
            fontSize: '0.85rem', 
            color: 'rgba(255,255,255,0.6)', 
            marginBottom: '15px',
            textAlign: 'center'
          }}>
            {transcripts.length} messages | Last updated: {lastPollTime}
          </div>
          {transcripts.length === 0 ? (
            <div style={{
              textAlign: 'center',
              color: 'rgba(255,255,255,0.7)',
              fontStyle: 'italic',
              padding: '40px 20px',
              fontSize: '1.1rem'
            }}>
              🎤 Start speaking to begin your conversation...
            </div>
          ) : (
            transcripts.map((transcript, index) => (
              <div key={index} style={{
                marginBottom: '15px',
                padding: '15px 20px',
                borderRadius: '15px',
                backgroundColor: transcript.role === 'user' 
                  ? 'rgba(33, 150, 243, 0.2)' 
                  : 'rgba(156, 39, 176, 0.2)',
                border: `1px solid ${transcript.role === 'user' 
                  ? 'rgba(33, 150, 243, 0.3)' 
                  : 'rgba(156, 39, 176, 0.3)'}`,
                backdropFilter: 'blur(5px)'
              }}>
                <div style={{
                  fontSize: '0.9rem',
                  fontWeight: '600',
                  color: transcript.role === 'user' ? '#64b5f6' : '#ba68c8',
                  marginBottom: '8px',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center'
                }}>
                  <span>{transcript.role === 'user' ? '👤 You' : '🤖 AI Assistant'}</span>
                  <span style={{
                    fontSize: '0.8rem',
                    fontWeight: '400',
                    color: 'rgba(255,255,255,0.6)'
                  }}>
                    {new Date(transcript.timestamp * 1000).toLocaleTimeString()}
                  </span>
                </div>
                <div style={{
                  fontSize: '1rem',
                  lineHeight: '1.5',
                  color: 'white'
                }}>
                  {transcript.text}
                </div>
              </div>
            ))
          )}
          <div ref={transcriptEndRef} />
        </div>
      </div>
      </div>
    </>
  );
}

export default App;
