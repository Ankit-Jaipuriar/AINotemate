
import logging
from ai_notes import NoteGenerator

# Mute requests logging
logging.getLogger("urllib3").setLevel(logging.WARNING)

def test_prompt_refinement():
    generator = NoteGenerator()

    # Scenario: ASR glitch + potential for meta-commentary
    # "Do cker" should be silently fixed to "Docker" without reporting it.
    # "No changes" should not appear.
    transcript = """
    So basically, we are using Do cker for containerization.
    Wait, let me correct that, yes Docker.
    And we added a new endpoint for user login.
    No changes noted in the last batch.
    """

    print("--- Input Transcript ---")
    print(transcript.strip())
    print("\n--- Generating Notes ---")

    notes, outline = generator.generate_notes_batch(transcript, "", "")

    print("\n--- Output Notes ---")
    print(notes)
    print("--------------------")

    # Assertions
    lower_notes = notes.lower()
    
    if "replac" in lower_notes or "correct" in lower_notes or "glitch" in lower_notes:
        print("[FAIL] Meta-commentary detected (correction/replaced).")
    else:
        print("[PASS] No correction meta-commentary.")

    if "no changes" in lower_notes:
        print("[FAIL] 'No changes' detected.")
    else:
        print("[PASS] 'No changes' suppressed.")

    if "Docker" in notes and "Do cker" not in notes:
        print("[PASS] Silent correction likely worked (or model handled it).")
    else:
        print(f"[WARN] Check docker spelling manually: {notes}")

if __name__ == "__main__":
    test_prompt_refinement()
