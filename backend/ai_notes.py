import requests
import logging
from typing import List

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class NoteGenerator:
    def __init__(self):
        # Ollama runs locally
        self.ollama_url = "http://localhost:11434/api/chat"
        self.model_name = "llama3.1:8b"

        # Token Limits (Approximate: 1 token ~= 4 chars)
        self.MAX_CONTEXT_TOKENS = 2500   # Context from previous notes
        self.MAX_CHUNK_TOKENS = 1500     # Max size of new transcript chunk
        self.SYSTEM_TOKENS = 1200        # Reserve for system prompt
        self.OUTPUT_TOKENS = 800         # Reserve for output

    def estimate_tokens(self, text: str) -> int:
        return len(text) // 4

    def split_text(self, text: str, max_tokens: int) -> List[str]:
        """Splits text into chunks that fit within max_tokens."""
        max_chars = max_tokens * 4

        if len(text) <= max_chars:
            return [text]

        chunks = []
        remaining = text

        while remaining:
            if len(remaining) <= max_chars:
                chunks.append(remaining)
                break

            split_idx = remaining.rfind('\n', 0, max_chars)
            if split_idx == -1:
                split_idx = remaining.rfind(' ', 0, max_chars)
            if split_idx == -1:
                split_idx = max_chars

            chunks.append(remaining[:split_idx])
            remaining = remaining[split_idx:].strip()

        return chunks

    def get_last_context(self, notes: str, max_tokens: int) -> str:
        """Returns the last N tokens of the notes."""
        if not notes:
            return ""

        max_chars = max_tokens * 4
        if len(notes) <= max_chars:
            return notes

        return "...(truncated)...\n" + notes[-max_chars:]

    def generate_notes_incremental(self, new_text_chunk: str, current_notes: str) -> str:
        if not new_text_chunk or not new_text_chunk.strip():
            return current_notes or ""

        chunks = self.split_text(new_text_chunk, self.MAX_CHUNK_TOKENS)
        logger.info(f"Processing {len(chunks)} chunks (Total new len: {len(new_text_chunk)})")

        active_notes = current_notes or ""

        for i, chunk in enumerate(chunks):
            context_slice = self.get_last_context(active_notes, self.MAX_CONTEXT_TOKENS)

            logger.info(
                f"Chunk {i + 1}/{len(chunks)} | "
                f"Context chars={len(context_slice)} | Chunk chars={len(chunk)}"
            )

            system_prompt = """
You are an expert Technical Content Writer and DSA Mentor.
Your goal is to create Introductory -> Advanced revision notes.

RULES:
- NO DUPLICATION
- NO META COMMENTARY
- If nothing new: output EMPTY STRING
"""

            user_prompt = f"""
=== LAST NOTES CONTEXT ===
{context_slice}

=== NEW TRANSCRIPT ===
{chunk}

Output ONLY the new or refined notes. Do not repeat context.
"""

            payload = {
                "model": self.model_name,
                "messages": [
                    {"role": "system", "content": system_prompt.strip()},
                    {"role": "user", "content": user_prompt.strip()}
                ],
                "stream": False,
                "options": {
                    "temperature": 0.1,
                    "num_ctx": 8192
                }
            }

            try:
                response = requests.post(self.ollama_url, json=payload, timeout=120)
                response.raise_for_status()

                result = response.json()
                message = result.get("message", {})
                new_content = message.get("content", "").strip()

                if not new_content:
                    continue

                lower_content = new_content.lower()
                if len(lower_content) < 5 or "no new" in lower_content:
                    continue

                # Deduplication check against recent notes
                recent_notes_tail = active_notes[-2000:] if active_notes else ""

                if new_content in recent_notes_tail:
                    logger.info("Skipped duplicate content")
                    continue

                if active_notes:
                    active_notes += "\n\n" + new_content
                else:
                    active_notes = new_content

            except Exception as e:
                logger.error(f"Ollama call failed: {e}")

        return active_notes.strip()

    def generate_revision_summary(self, notes: str) -> str:
        if not notes or len(notes) < 500:
            return ""

        context_slice = self.get_last_context(notes, 4000)

        prompt = """
You are a Senior Technical Editor.
Organize and clean these notes into a concise 10-minute recap.
"""

        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": "You output clean, structured truth."},
                {"role": "user", "content": f"{prompt.strip()}\n\n{context_slice}"}
            ],
            "stream": False,
            "options": {"temperature": 0.2}
        }

        try:
            response = requests.post(self.ollama_url, json=payload, timeout=60)
            response.raise_for_status()
            return response.json().get("message", {}).get("content", "")
        except Exception:
            return ""
