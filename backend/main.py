from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
import asyncio
import json
import os
import time
from captions import CaptionCapturer
from ai_notes import NoteGenerator

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception:
                pass

manager = ConnectionManager()
note_generator = NoteGenerator()

# Global state
current_notes = ""
current_outline = ""
main_loop = None
segment_buffer: list[dict] = []  # buffered segments with timestamps
recent_segments: list[dict] = []  # sliding window for speech rate

NOTES_PATH = "generated_notes.md"
STATE_PATH = "state.json"

adaptive_interval_seconds = 4.0
last_flush_monotonic = 0.0

async def broadcast_transcription(text: str):
    await manager.broadcast({"type": "transcription", "content": text})

def _strip_todo_lines(notes: str) -> str:
    """Remove TODO lines from notes for UI display only."""
    if not notes:
        return ""
    cleaned = []
    for line in notes.splitlines():
        lower_line = line.lower().strip()
        if lower_line.startswith("todo:") or "todo:" in lower_line:
            continue
        cleaned.append(line)
    # Collapse extra blank lines after removals
    compact = []
    prev_blank = False
    for line in cleaned:
        is_blank = not line.strip()
        if is_blank and prev_blank:
            continue
        compact.append(line)
        prev_blank = is_blank
    return "\n".join(compact).strip()

async def broadcast_notes(notes: str):
    ui_notes = _strip_todo_lines(notes)
    await manager.broadcast({"type": "notes", "content": ui_notes})

async def broadcast_status(state: str):
    await manager.broadcast({"type": "status", "content": state})

def _persist_state(notes: str, outline: str):
    """Persist notes (markdown) and outline (json) to disk."""
    try:
        with open(NOTES_PATH, "w", encoding="utf-8") as f:
            f.write(notes or "")
    except Exception as err:
        print(f"Failed to persist notes: {err}")

    try:
        with open(STATE_PATH, "w", encoding="utf-8") as f:
            json.dump({"outline": outline or ""}, f)
    except Exception as err:
        print(f"Failed to persist state: {err}")


def _load_state():
    notes, outline = "", ""
    if os.path.exists(NOTES_PATH):
        try:
            with open(NOTES_PATH, "r", encoding="utf-8") as f:
                notes = f.read()
        except Exception as err:
            print(f"Error loading notes: {err}")

    if os.path.exists(STATE_PATH):
        try:
            with open(STATE_PATH, "r", encoding="utf-8") as f:
                state = json.load(f)
                outline = state.get("outline", "")
        except Exception as err:
            print(f"Error loading state: {err}")
    return notes, outline


def _compute_speech_rate(chars_with_ts: list[dict], window_seconds: float = 15.0) -> float:
    """Characters per second over a sliding window."""
    if not chars_with_ts:
        return 0.0
    now = time.time()
    cutoff = now - window_seconds
    recent = [seg for seg in chars_with_ts if seg["ts"] >= cutoff]
    if not recent:
        return 0.0
    duration = max(0.5, now - min(seg["ts"] for seg in recent))
    total_chars = sum(len(seg["text"]) for seg in recent)
    return total_chars / duration


def _choose_interval(cps: float) -> float:
    """Fixed flush interval of 2 minutes as requested."""
    return 120.0


def _drain_segments(buffer: list[dict]) -> str:
    """Combine buffered segments into a paragraph-like batch."""
    texts = [seg["text"].strip() for seg in buffer if seg.get("text")]
    return " ".join(texts).strip()


def _dedup_notes(notes: str) -> str:
    """Remove duplicate paragraphs/sections (case/space-insensitive)."""
    if not notes:
        return ""

    paragraphs = [p.strip() for p in notes.split("\n\n") if p.strip()]
    seen = set()
    unique = []
    for para in paragraphs:
        norm = " ".join(para.lower().split())
        if norm in seen:
            continue
        seen.add(norm)
        unique.append(para)
    return "\n\n".join(unique)


# Queue for handling new text chunks for AI processing
ai_queue = asyncio.Queue()


async def ai_processor():
    global current_notes, current_outline, adaptive_interval_seconds, last_flush_monotonic
    await broadcast_status("processing")

    while True:
        drained = False
        while not ai_queue.empty():
            segment = await ai_queue.get()
            segment_buffer.append(segment)
            recent_segments.append(segment)
            drained = True

        # prune old recent_segments
        cutoff = time.time() - 20
        while recent_segments and recent_segments[0]["ts"] < cutoff:
            recent_segments.pop(0)

        now = time.monotonic()
        cps = _compute_speech_rate(recent_segments)
        adaptive_interval_seconds = _choose_interval(cps)

        # Force flush if buffer is getting too large to prevent death spiral
        current_buffer_len = sum(len(s.get("text", "")) for s in segment_buffer)
        MAX_BATCH_CHARS = 4000
        force_flush = current_buffer_len >= MAX_BATCH_CHARS

        if segment_buffer and (force_flush or now - last_flush_monotonic >= adaptive_interval_seconds):
            # Take only up to MAX_BATCH_CHARS
            batch_segments = []
            acc_len = 0
            take_count = 0
            
            for seg in segment_buffer:
                batch_segments.append(seg)
                acc_len += len(seg.get("text", ""))
                take_count += 1
                if acc_len >= MAX_BATCH_CHARS:
                    print(f"[AI] Batch limit reached ({acc_len} chars). Flushing partial buffer.")
                    break
            
            # Remove taken items from global buffer
            del segment_buffer[:take_count]

            batch_text = _drain_segments(batch_segments)

            if batch_text:
                await broadcast_status("processing")
                print(f"[AI] Flush batch len={len(batch_text)} cps={cps:.2f} interval={adaptive_interval_seconds:.1f}s")
                new_notes, new_outline = await asyncio.to_thread(
                    note_generator.generate_notes_batch,
                    batch_text,
                    current_notes,
                    current_outline,
                )

                if new_notes != current_notes or new_outline != current_outline:
                    current_notes = _dedup_notes(new_notes)
                    current_outline = new_outline
                    _persist_state(current_notes, current_outline)
                    await broadcast_notes(current_notes)

            last_flush_monotonic = now
            await broadcast_status("idle")

        # If nothing to do, still sleep briefly
        await asyncio.sleep(0.25)

def caption_callback(text: str):
    # This runs in a separate thread from uiautomation
    # We need to bridge to asyncio loop
    global main_loop
    try:
        if main_loop and main_loop.is_running():
            now = time.time()
            asyncio.run_coroutine_threadsafe(broadcast_transcription(text), main_loop)
            asyncio.run_coroutine_threadsafe(ai_queue.put({"text": text, "ts": now}), main_loop)
    except Exception as e:
        print(f"Callback error: {e}")

# Startup event to start capturer
capturer = CaptionCapturer(caption_callback)

@app.on_event("startup")
async def startup_event():
    global main_loop, current_notes, current_outline, last_flush_monotonic
    main_loop = asyncio.get_running_loop()

    # Load existing notes and outline if available (Persistence)
    current_notes, current_outline = _load_state()
    if current_notes:
        print(f"Loaded {len(current_notes)} bytes of existing notes.")
    if current_outline:
        print("Loaded outline memory.")

    capturer.start()
    asyncio.create_task(ai_processor())

@app.on_event("shutdown")
def shutdown_event():
    capturer.stop()

@app.get("/download-notes")
async def download_notes():
    file_path = NOTES_PATH
    if os.path.exists(file_path):
        return FileResponse(file_path, media_type="text/markdown", filename="interview_notes.md")
    return {"error": "No notes generated yet"}

@app.post("/clear-notes")
async def clear_notes():
    global current_notes, current_outline
    current_notes = ""
    current_outline = ""
    _persist_state(current_notes, current_outline)
    await broadcast_notes(current_notes)
    return {"status": "cleared"}


@app.get("/status")
async def status():
    return {
        "notes_bytes": len(current_notes or ""),
        "outline_bytes": len(current_outline or ""),
        "model": note_generator.model_name,
        "adaptive_interval_seconds": adaptive_interval_seconds,
    }

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        # Send current state on connect
        await websocket.send_json({"type": "notes", "content": current_notes})
        while True:
             # Keep connection alive, listen for client messages if any (e.g. commands)
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
