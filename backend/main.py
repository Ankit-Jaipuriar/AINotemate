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
transcription_buffer = ""
current_notes = ""
last_note_update_time = 0
NOTE_UPDATE_INTERVAL = 10 
main_loop = None

async def broadcast_transcription(text: str):
    await manager.broadcast({"type": "transcription", "content": text})

async def broadcast_notes(notes: str):
    await manager.broadcast({"type": "notes", "content": notes})

# Queue for handling new text chunks for AI processing
ai_queue = asyncio.Queue()

async def ai_processor():
    global current_notes, transcription_buffer
    while True:
        # Process chunks periodically
        if not ai_queue.empty():
            # Gather all available text
            chunk_to_process = ""
            while not ai_queue.empty():
                chunk_to_process += " " + await ai_queue.get()
            
            if chunk_to_process.strip():
                # Append to full buffer
                transcription_buffer += chunk_to_process
                
                # Generate/Update notes
                print(f"Generating notes update... (Chunk size: {len(chunk_to_process)} chars)")
                new_notes = await asyncio.to_thread(
                    note_generator.generate_notes_incremental, 
                    chunk_to_process, 
                    current_notes
                )
                
                if new_notes and new_notes != current_notes:
                    current_notes = new_notes
                    await broadcast_notes(current_notes)
        
        await asyncio.sleep(15) # Throttle updates

def caption_callback(text: str):
    # This runs in a separate thread from uiautomation
    # We need to bridge to asyncio loop
    global main_loop
    try:
        if main_loop and main_loop.is_running():
            asyncio.run_coroutine_threadsafe(broadcast_transcription(text), main_loop)
            asyncio.run_coroutine_threadsafe(ai_queue.put(text), main_loop)
    except Exception as e:
        print(f"Callback error: {e}")

# Startup event to start capturer
capturer = CaptionCapturer(caption_callback)

@app.on_event("startup")
async def startup_event():
    global main_loop, current_notes
    main_loop = asyncio.get_running_loop()
    
    # Load existing notes if available (Persistence)
    if os.path.exists("generated_notes.md"):
        try:
            with open("generated_notes.md", "r") as f:
                current_notes = f.read()
            print(f"Loaded {len(current_notes)} bytes of existing notes.")
        except Exception as e:
            print(f"Error loading existing notes: {e}")

    capturer.start()
    asyncio.create_task(ai_processor())

@app.on_event("shutdown")
def shutdown_event():
    capturer.stop()

@app.get("/download-notes")
async def download_notes():
    file_path = "generated_notes.md"
    if os.path.exists(file_path):
        return FileResponse(file_path, media_type="text/markdown", filename="interview_notes.md")
    return {"error": "No notes generated yet"}

@app.post("/clear-notes")
async def clear_notes():
    global current_notes
    current_notes = ""
    # Clear file
    if os.path.exists("generated_notes.md"):
        with open("generated_notes.md", "w") as f:
            f.write("")
    # Broadcast clear
    await broadcast_notes(current_notes)
    return {"status": "cleared"}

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
