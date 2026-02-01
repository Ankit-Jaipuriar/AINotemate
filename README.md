# AINoteMate: Real-Time AI Audio Intelligence Engine

**AINoteMate** is a local-first, real-time intelligence system that transforms live system audio into structured, technical notes using purely local LLMs (Llama 3 via Ollama). 

Unlike standard transcription tools, this project bypasses browser sandbox limitations by interfacing directly with the Windows OS Accessibility API to capture "Live Captions" from *any* source—Zoom, Teams, YouTube, or System Audio—and processes them through a custom noise-filtering and context-aware AI pipeline.

![Status](https://img.shields.io/badge/Status-Active_Prototype-brightgreen)
![Tech](https://img.shields.io/badge/Stack-FastAPI_Unknown--React_19--Ollama-blue)

## 🎥 Demo

*[Insert your Loom/YouTube video link here. Suggested caption: "Watch AINoteMate autonomously correcting ASR glitches and preventing hallucinations in real-time."]*

## 🚀 Key Innovations

### 1. Hybrid Desktop/Web Architecture
- **Problem**: Browsers cannot access system audio or other apps' output due to security sandboxing.
- **Solution**: A Python backend uses `uiautomation` to inspect the Windows OS UI tree, scraping text from the native "Live Captions" window in real-time. This text is streamed via **WebSockets** (sub-millisecond latency) to a React frontend.

### 2. Context-Aware "Silent" AI
- **Problem**: Raw transcripts are full of stuttering (`"um, ah"`), ASR errors (`"Do cker"` vs `"Docker"`), and redundancy.
- **Solution**: 
  - **Rolling Context Window**: Maintains a token-limited memory of recent notes to prevent duplicates.
  - **Silent Correction**: A custom prompting strategy forces the LLM to fix technical terms without "meta-commentary" (e.g., stopping the AI from writing *"I corrected 'Java Script' to 'JavaScript'"*).
  - **Drift Stabilization**: Aligning high-speed transcription streams with slower LLM token generation.

### 3. Privacy-First Engineering
- Zero data leaves the machine. 
- Uses **Ollama** to run Llama 3 8B/70B locally.
- No cloud API costs; no privacy risks.

## 🛠️ Tech Stack

| Component | Technology | Role |
|-----------|------------|------|
| **Core Intelligence** | Python, Ollama (Llama 3) | Context management, prompt engineering, inference. |
| **Backend** | FastAPI, Uvicorn | Async WebSocket server, state management. |
| **OS Interface** | `uiautomation` (Win32 API) | Direct memory reading of Windows UI elements. |
| **Frontend** | React 19, Tailwind CSS | High-performance, dark-mode specialized rendering. |
| **Protocol** | WebSockets (Native) | Full-duplex communication for live streaming. |

## 📐 Architecture

```mermaid
graph TD
    A[Windows OS] -->|UI Automation API| B(Caption Engine / Python)
    B -->|Raw Text Stream| C{AI Processor Queue}
    C -->|Batching & Filtering| D[Local LLM / Ollama]
    D -->|Structured Markdown| E[FastAPI Engine]
    E -->|WebSocket Broadcast| F[React Frontend Client]
    F -->|User Interaction| E
```

## ⚡ How It Works (Internals)

### The "Silent Correction" Protocol
One of the hardest challenges was preventing the LLM from "chatting" back. I engineered a strict system prompt mechanism that penalizes meta-commentary:

```python
# snippet from backend/ai_notes.py
self.META_PATTERNS = [
    "no changes noted",
    "corrected spelling",
    "transcript batch",
    ...
]
# If the model tries to say "I fixed this", we aggressively filter it out 
# before it reaches the UI.
```

### Thread-Safe State Management
The application runs three concurrent loops:
1. **OS Listener Thread**: Polls Windows UI at 10Hz.
2. **AsyncIO Event Loop**: Handles WebSocket connections and HTTP requests.
3. **AI Worker**: Processes the blocking LLM inference queue without freezing the UI.

## 📦 Installation & Setup

### Prerequisites
- Windows 10/11 (Required for Live Captions API)
- [Ollama](https://ollama.com/) installed and running (`ollama serve`).
- Python 3.10+ & Node.js 18+.

### 1. Backend
```bash
cd backend
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

### 2. Frontend
```bash
cd frontend
npm install
npm run dev
```

## 🔮 Future Roadmap
- [ ] **Cross-Platform**: Replace `uiautomation` with browser-based `desktopCapture` for Mac/Linux support.
- [ ] **Vector Database**: Implement RAG (Retrieval-Augmented Generation) to link current notes with past lectures.
- [ ] **Automated Flashcards**: Generate Anki cards from the note summaries.
