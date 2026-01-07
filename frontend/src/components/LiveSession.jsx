import React, { useState, useEffect, useRef } from 'react';
import ReactMarkdown from 'react-markdown';

const LIVE_WS_URL = "ws://127.0.0.1:8000/ws";
const STATUS_URL = "http://127.0.0.1:8000/status";
const PROFILES = [
    { id: "local-strong", label: "Local · llama3.1:70b (preferred)", note: "Highest quality, slower" },
    { id: "local-fast", label: "Local · llama3.1:8b (fallback)", note: "Faster, lower quality" },
];

export default function LiveSession() {
    const [status, setStatus] = useState("disconnected"); // disconnected, connecting, connected, error
    const [transcript, setTranscript] = useState([]);
    const [notes, setNotes] = useState("");
    const [aiStatus, setAiStatus] = useState("idle");
    const [statusInfo, setStatusInfo] = useState({ model: "llama3.1:70b", adaptive_interval_seconds: 0 });
    const [profile, setProfile] = useState(PROFILES[0].id);
    const wsRef = useRef(null);
    const transcriptEndRef = useRef(null);
    const notesEndRef = useRef(null);

    useEffect(() => {
        // Auto-scroll logic unchanged
        transcriptEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }, [transcript]);

    useEffect(() => {
        notesEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }, [notes]);

    const startListening = () => {
        if (status === "connected") return;

        setStatus("connecting");
        try {
            const ws = new WebSocket(LIVE_WS_URL);
            wsRef.current = ws;

            ws.onopen = () => {
                setStatus("connected");
                console.log("Connected to AI-Notemate Backend");
                fetchStatus();
            };

            ws.onmessage = (event) => {
                try {
                    const data = JSON.parse(event.data);
                    if (data.type === "transcription") {
                        setTranscript(prev => [...prev, data.content]);
                    } else if (data.type === "notes") {
                        // Full replacement from backend flush
                        setNotes(data.content || "");
                        setAiStatus("idle");
                    } else if (data.type === "notes_delta") {
                        // Optional delta stream; append neatly
                        setNotes(prev => {
                            const merged = `${prev}\n\n${data.content || ""}`.trim();
                            return merged;
                        });
                        setAiStatus("idle");
                    } else if (data.type === "status") {
                        setAiStatus(data.content); // 'processing' or 'idle'
                    }
                } catch (e) {
                    console.error("Error parsing message", e);
                }
            };
            // ... (rest of startListening) ...

            ws.onclose = () => {
                setStatus("disconnected");
                console.log("Disconnected");
            };

            ws.onerror = (e) => {
                setStatus("error");
                console.error("WebSocket Error", e);
            };

        } catch (e) {
            console.error("Connection failed", e);
            setStatus("error");
        }
    };

    const stopListening = () => {
        if (wsRef.current) {
            wsRef.current.close();
            setStatus("disconnected");
        }
    };

    const downloadNotes = async () => {
        try {
            const response = await fetch('http://127.0.0.1:8000/download-notes');
            if (response.ok) {
                const blob = await response.blob();
                const url = window.URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = "interview_notes.md";
                document.body.appendChild(a);
                a.click();
                document.body.removeChild(a);
                window.URL.revokeObjectURL(url);
            } else {
                console.error("Download failed");
            }
        } catch (e) {
            console.error("Download error", e);
        }
    };

    const clearSession = async () => {
        if (confirm("Are you sure? This will delete all notes for a fresh start.")) {
            try {
                await fetch('http://127.0.0.1:8000/clear-notes', { method: 'POST' });
                setNotes("");
                setTranscript([]);
            } catch (e) {
                console.error("Error clearing session", e);
            }
        }
    };

    const fetchStatus = async () => {
        try {
            const res = await fetch(STATUS_URL);
            if (res.ok) {
                const data = await res.json();
                setStatusInfo(data);
            }
        } catch (e) {
            console.error("Status fetch failed", e);
        }
    };

    const handleProfileChange = (e) => {
        setProfile(e.target.value);
        // Backend currently auto-uses local model; this is UI-only until server supports switching.
    };

    const deduplicateNotes = (rawNotes) => {
        if (!rawNotes) return "";

        // Split by single newline to handle line-by-line duplicates (e.g. list items)
        const lines = rawNotes.split('\n');
        const uniqueLines = [];
        const seenSignatures = new Set();

        for (const line of lines) {
            const trimmed = line.trim();

            // Preserve empty lines for structure, but don't track them as signatures
            if (!trimmed) {
                uniqueLines.push(line);
                continue;
            }

            // Normalized signature: lowercase, remove non-alphanumeric (except spaces)
            // This catches "Topic: Foo" vs "**Topic**: Foo" vs "Topic: foo"
            const signature = trimmed.toLowerCase().replace(/[^\w\s]/g, '').replace(/\s+/g, ' ');

            if (!seenSignatures.has(signature)) {
                seenSignatures.add(signature);
                uniqueLines.push(line);
            }
        }

        // Rejoin and clean up excessive vertical whitespace
        return uniqueLines.join('\n').replace(/\n{3,}/g, '\n\n').trim();
    };

    return (
        <div className="flex flex-col h-full gap-4">
            {/* Controls */}
            <div className="flex items-center justify-between bg-gray-800 p-4 rounded-xl border border-gray-700 shadow-lg">
                <div>
                    <h2 className="text-lg font-medium text-white">Session Control</h2>
                    <p className="text-sm text-gray-400">Status:
                        <span className={`ml-2 px-2 py-0.5 rounded text-xs font-bold uppercase tracking-wider ${status === 'connected' ? 'bg-green-500/20 text-green-400' :
                            status === 'error' ? 'bg-red-500/20 text-red-400' :
                                status === 'connecting' ? 'bg-yellow-500/20 text-yellow-400' : 'bg-gray-700 text-gray-400'
                            }`}>
                            {status}
                        </span>
                    </p>
                    <p className="text-xs text-gray-500 mt-1">
                        Model: {statusInfo.model || 'llama3.1:70b'} · Flush: ~{statusInfo.adaptive_interval_seconds?.toFixed?.(1) || '—'}s
                    </p>
                </div>
                <div className="flex gap-3">
                    <div className="hidden md:flex flex-col text-xs text-gray-400 mr-2">
                        <label className="mb-1 font-semibold text-gray-300">Model profile</label>
                        <select
                            value={profile}
                            onChange={handleProfileChange}
                            className="bg-gray-900 border border-gray-700 rounded-lg px-2 py-2 text-gray-200 focus:outline-none focus:border-indigo-500"
                        >
                            {PROFILES.map(p => (
                                <option key={p.id} value={p.id}>{p.label}</option>
                            ))}
                        </select>
                        <span className="mt-1 text-gray-500">{PROFILES.find(p => p.id === profile)?.note}</span>
                    </div>
                    <button
                        onClick={clearSession}
                        className="px-4 py-2 bg-gray-700 hover:bg-gray-600 text-white rounded-lg font-medium transition-all shadow-lg active:scale-95 flex items-center gap-2 border border-gray-600"
                        title="Clear all notes and start fresh"
                    >
                        <span>🗑️</span> New Session
                    </button>

                    {status !== 'connected' ? (
                        <button
                            onClick={startListening}
                            className="px-6 py-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-lg font-medium transition-all shadow-lg shadow-indigo-500/20 active:scale-95 flex items-center gap-2"
                        >
                            <span>▶</span> Start Session
                        </button>
                    ) : (
                        <button
                            onClick={stopListening}
                            className="px-6 py-2 bg-red-600 hover:bg-red-500 text-white rounded-lg font-medium transition-all shadow-lg shadow-red-500/20 active:scale-95 flex items-center gap-2"
                        >
                            <span>⏹</span> End Session
                        </button>
                    )}
                    <button
                        onClick={downloadNotes}
                        className="px-4 py-2 bg-green-600 hover:bg-green-500 text-white rounded-lg font-medium transition-all shadow-lg shadow-green-500/20 active:scale-95 flex items-center gap-2"
                    >
                        <span>⬇</span> Download
                    </button>
                </div>
            </div>

            {/* Main Grid */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 flex-1 min-h-0 bg-gray-900/50 p-1">

                {/* Left: Transcript */}
                <div className="flex flex-col bg-gray-800 rounded-xl border border-gray-700 shadow-lg overflow-hidden">
                    <div className="p-3 border-b border-gray-700 bg-gray-800/50 backdrop-blur">
                        <h3 className="text-sm font-semibold text-gray-400 uppercase tracking-widest flex items-center gap-2">
                            <span className="w-2 h-2 rounded-full bg-blue-400 animate-pulse"></span>
                            Live Transcript
                        </h3>
                    </div>
                    <div className="flex-1 overflow-y-auto p-4 space-y-2 font-mono text-sm leading-relaxed text-gray-300">
                        {transcript.length === 0 && <p className="text-gray-600 italic">Audio text will appear here...</p>}
                        {transcript.map((t, i) => (
                            <span key={i} className="animate-in fade-in duration-500">{t}</span>
                        ))}
                        <div ref={transcriptEndRef} />
                    </div>
                </div>

                {/* Right: Notes */}
                <div className="flex flex-col bg-gray-800 rounded-xl border border-gray-700 shadow-lg overflow-hidden relative">
                    <div className="absolute top-0 right-0 p-4 opacity-10 pointer-events-none">
                        <svg width="100" height="100" viewBox="0 0 24 24" fill="currentColor"><path d="M14 2H6c-1.1 0-1.99.9-1.99 2L4 20c0 1.1.89 2 1.99 2H18c1.1 0 2-.9 2-2V8l-6-6zm2 16H8v-2h8v2zm0-4H8v-2h8v2zm-3-5V3.5L18.5 9H13z" /></svg>
                    </div>
                    <div className="p-3 border-b border-gray-700 bg-gray-800/50 backdrop-blur flex justify-between items-center">
                        <h3 className="text-sm font-semibold text-indigo-400 uppercase tracking-widest flex items-center gap-2">
                            <span className="text-lg">✨</span>
                            AI Interview Notes
                        </h3>
                        {aiStatus === 'processing' ? (
                            <div className="flex items-center gap-2 px-2 py-1 bg-indigo-500/10 rounded-md border border-indigo-500/20">
                                <span className="animate-spin text-lg">⚙️</span>
                                <span className="text-xs font-medium text-indigo-300 animate-pulse">Analyzing...</span>
                            </div>
                        ) : (
                            <div className="flex items-center gap-2 px-2 py-1 bg-green-500/10 rounded-md border border-green-500/20 opacity-60">
                                <span className="text-lg">⚡</span>
                                <span className="text-xs font-medium text-green-300">AI Ready</span>
                            </div>
                        )}
                    </div>
                    <div className="flex-1 overflow-y-auto p-4 space-y-4">
                        {!notes && (
                            <div className="flex flex-col items-center justify-center h-full text-gray-600 opacity-50">
                                <p>Notes will generate automatically...</p>
                            </div>
                        )}
                        {notes && (
                            <div className="bg-gray-900/50 p-4 rounded-lg border border-gray-700/50 animate-in slide-in-from-bottom-2 duration-700">
                                <ReactMarkdown
                                    components={{
                                        h1: ({ node, ...props }) => <h3 className="text-xl font-bold text-indigo-300 mb-3 mt-4 border-b border-indigo-500/30 pb-2" {...props} />,
                                        h2: ({ node, ...props }) => <h4 className="text-lg font-semibold text-indigo-400 mb-2 mt-3" {...props} />,
                                        strong: ({ node, ...props }) => {
                                            const text = props.children[0];
                                            if (typeof text === 'string' && text.includes('Expected Question')) {
                                                return <span className="text-yellow-400 font-bold text-xs uppercase tracking-wider block mb-1 mt-4">Expected Question</span>;
                                            }
                                            if (typeof text === 'string' && text.includes('Answer')) {
                                                return <span className="text-green-400 font-bold text-xs uppercase tracking-wider block mb-1">Your Elite Answer</span>;
                                            }
                                            return <strong className="text-white font-semibold" {...props} />;
                                        },
                                        blockquote: ({ node, ...props }) => (
                                            <div className="mb-4 pl-4 border-l-4 border-green-500/50 bg-green-900/10 p-3 rounded-r-lg shadow-sm">
                                                <div className="text-gray-300 leading-relaxed italic" {...props} />
                                            </div>
                                        ),
                                        p: ({ node, ...props }) => <p className="text-gray-300 mb-2 leading-relaxed" {...props} />,
                                        ul: ({ node, ...props }) => <ul className="list-disc pl-5 my-2 space-y-1 text-gray-400" {...props} />,
                                        li: ({ node, ...props }) => <li className="pl-1" {...props} />
                                    }}
                                >
                                    {deduplicateNotes(notes)}
                                </ReactMarkdown>
                            </div>
                        )}
                        <div ref={notesEndRef} />
                    </div>
                </div>
            </div>
        </div>
    );
}