import logging
import difflib
from typing import List, Tuple

import requests

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class NoteGenerator:
    """High-quality, incremental note generator with adaptive context."""

    def __init__(self, model_name: str = "llama3.1:8b"):
        # Ollama runs locally; model can be swapped if needed
        self.ollama_url = "http://localhost:11434/api/chat"
        self.model_name = model_name

        # Token Limits (Approximate: 1 token ~= 4 chars) tuned for 8B speed
        self.MAX_CONTEXT_TOKENS = 1800   # Context from previous notes
        self.MAX_CHUNK_TOKENS = 1200     # Max size of new transcript chunk
        self.SYSTEM_TOKENS = 1000        # Reserve for system prompt
        self.OUTPUT_TOKENS = 600         # Reserve for output

        # Simple filters to drop boilerplate / non-semantic text
        self.NOISE_PATTERNS = [
            "captions will be shown",
            "captions will appear",
            "captions are",
            "live captions",
            "english (india)",
            "turn on captions",
            "subtitle",
        ]

        # Common ASR glitches to auto-correct before prompting the model
        self.COMMON_FIXES = {
            "philtre": "filter",
            "filtre": "filter",
            "streem": "stream",
            "strems": "streams",
        }

        # Output guardrails to strip meta/self-congratulation
        self.META_PATTERNS = [
            "confirmation of successful implementation",
            "updated code is working",
            "successfully implemented",
            "working as expected",
            "as intended",
        ]

    def estimate_tokens(self, text: str) -> int:
        return len(text) // 4

    def split_text(self, text: str, max_tokens: int) -> List[str]:
        """Split text into chunks that fit within max_tokens."""
        max_chars = max_tokens * 4

        if len(text) <= max_chars:
            return [text]

        chunks = []
        remaining = text

        while remaining:
            if len(remaining) <= max_chars:
                chunks.append(remaining)
                break

            split_idx = remaining.rfind("\n", 0, max_chars)
            if split_idx == -1:
                split_idx = remaining.rfind(" ", 0, max_chars)
            if split_idx == -1:
                split_idx = max_chars

            chunks.append(remaining[:split_idx])
            remaining = remaining[split_idx:].strip()

        return chunks

    def get_last_context(self, notes: str, max_tokens: int) -> str:
        """Return the last N tokens of the notes."""
        if not notes:
            return ""

        max_chars = max_tokens * 4
        if len(notes) <= max_chars:
            return notes

        return "...(truncated)...\n" + notes[-max_chars:]

    def _is_duplicate(self, new_content: str, recent_tail: str) -> bool:
        """Detect near-duplicate content with fuzzy matching."""
        if not recent_tail:
            return False

        if new_content in recent_tail:
            return True

        matcher = difflib.SequenceMatcher(None, new_content, recent_tail)
        return matcher.quick_ratio() > 0.92

    def _filter_noise(self, text: str) -> str:
        """Remove boilerplate/low-signal lines before sending to the model."""
        cleaned_lines = []
        for line in text.splitlines():
            line_stripped = line.strip()
            if not line_stripped:
                continue
            lower_line = line_stripped.lower()
            if any(pat in lower_line for pat in self.NOISE_PATTERNS):
                continue
            # Drop lines with too few alpha chars (e.g., timestamps/empty fillers)
            alpha_count = sum(ch.isalpha() for ch in lower_line)
            if alpha_count < 4:
                continue
            cleaned_lines.append(line_stripped)
        return "\n".join(cleaned_lines).strip()

    def _normalize_terms(self, text: str) -> str:
        """Apply simple replacements for common ASR glitches."""
        normalized = text
        for wrong, right in self.COMMON_FIXES.items():
            normalized = normalized.replace(wrong, right)
            normalized = normalized.replace(wrong.capitalize(), right.capitalize())
        return normalized

    def _build_payload(self, context_slice: str, outline: str, chunk: str) -> dict:
        system_prompt = """
    You are a senior software engineer note-taker having strong knowledeg in software development and you do not trust the user fully instead you cross check if it is correct or not and provide the most correct note . Output dense, concrete markdown that tracks code/architecture decisions and teaches what changed and why.

    Style:
    - Bullets with short leads; include APIs, classes, data types, constraints.
    - Capture decisions, rationale, caveats, TODOs/owners when implied.
    - Prefer specific verbs ("replaced for-loop with stream filter"), avoid meta narration.
    - Add brief learning signal when new ideas appear (e.g., why streams help, pitfalls to avoid).
    - Ignore UI/system chatter like caption notices.

    Quality and correction:
    - Correct obvious ASR glitches (e.g., philtre -> filter, streem -> stream) before writing notes.
    - If a term is unclear, emit "TODO: verify <term>" rather than guessing.
    - If instructions conflict, keep the most recent and mark older as superseded.
    - Never self-congratulate or report implementation success; only capture facts/changes.

    Rules:
    - Do NOT repeat earlier notes or instructions.
    - If the new transcript adds nothing, return an EMPTY string.
    - No restating the transcript; merge and refine existing structure.
    """

        user_prompt = f"""
=== OUTLINE MEMORY ===
{outline.strip() or '(empty)'}

=== RECENT NOTES CONTEXT ===
{context_slice}

=== NEW TRANSCRIPT BATCH ===
{chunk}

Write ONLY the incremental note updates needed. If nothing new, return an empty string.
"""

        return {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system_prompt.strip()},
                {"role": "user", "content": user_prompt.strip()},
            ],
            "stream": False,
            "options": {
                "temperature": 0.1,
                "num_ctx": 4096,
                "top_p": 0.9,
                "repeat_penalty": 1.05,
            },
        }

    def generate_notes_batch(self, new_text_chunk: str, current_notes: str, outline: str) -> Tuple[str, str]:
        """
        Generate notes for a buffered transcript batch using rolling context and outline.
        Returns (updated_notes, updated_outline).
        """

        if not new_text_chunk or not new_text_chunk.strip():
            return current_notes or "", outline or ""

        # Remove boilerplate noise before chunking
        new_text_chunk = self._filter_noise(new_text_chunk)
        if not new_text_chunk:
            return current_notes or "", outline or ""

        # Normalize common ASR glitches
        new_text_chunk = self._normalize_terms(new_text_chunk)

        chunks = self.split_text(new_text_chunk, self.MAX_CHUNK_TOKENS)
        logger.info("Processing %s chunk(s) | batch chars=%s", len(chunks), len(new_text_chunk))

        active_notes = current_notes or ""
        active_outline = outline or ""

        for i, chunk in enumerate(chunks):
            context_slice = self.get_last_context(active_notes, self.MAX_CONTEXT_TOKENS)
            payload = self._build_payload(context_slice, active_outline, chunk)

            try:
                response = requests.post(self.ollama_url, json=payload, timeout=600)
                response.raise_for_status()

                result = response.json()
                message = result.get("message", {})
                new_content = message.get("content", "").strip()

                # Strip meta/self-congratulation lines if present
                if new_content:
                    filtered_lines = []
                    for line in new_content.splitlines():
                        lower_line = line.lower().strip()
                        if any(pat in lower_line for pat in self.META_PATTERNS):
                            continue
                        filtered_lines.append(line)
                    new_content = "\n".join(filtered_lines).strip()

                if not new_content:
                    logger.info("Chunk %s/%s: model returned empty", i + 1, len(chunks))
                    continue

                lower_content = new_content.lower()
                if len(lower_content) < 5 or "no new" in lower_content:
                    logger.info("Chunk %s/%s: model signaled no-op", i + 1, len(chunks))
                    continue

                recent_tail = active_notes[-3000:] if active_notes else ""
                if self._is_duplicate(new_content, recent_tail):
                    logger.info("Chunk %s/%s: skipped near-duplicate", i + 1, len(chunks))
                    continue

                if active_notes:
                    active_notes += "\n\n" + new_content
                else:
                    active_notes = new_content

                # Lightweight outline refresh: ask model to emit a 3-6 bullet outline based on tail
                outline_prompt = {
                    "model": self.model_name,
                    "messages": [
                        {"role": "system", "content": "Summarize the structure."},
                        {
                            "role": "user",
                            "content": f"Create a compact outline (max 6 bullets) of key topics from these notes:\n\n{self.get_last_context(active_notes, 1200)}",
                        },
                    ],
                    "stream": False,
                    "options": {"temperature": 0.1, "num_ctx": 4096},
                }

                try:
                    outline_response = requests.post(self.ollama_url, json=outline_prompt, timeout=300)
                    outline_response.raise_for_status()
                    outline_text = outline_response.json().get("message", {}).get("content", "").strip()
                    if outline_text:
                        active_outline = outline_text
                except Exception as outline_err:
                    logger.warning("Outline refresh failed: %s", outline_err)

            except Exception as e:
                logger.error("Ollama call failed: %s", e)

        return active_notes.strip(), active_outline.strip()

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
                {"role": "user", "content": f"{prompt.strip()}\n\n{context_slice}"},
            ],
            "stream": False,
            "options": {"temperature": 0.2},
        }

        try:
            response = requests.post(self.ollama_url, json=payload, timeout=400)
            response.raise_for_status()
            return response.json().get("message", {}).get("content", "")
        except Exception:
            return ""
