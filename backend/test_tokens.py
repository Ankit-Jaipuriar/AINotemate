import logging
from ai_notes import NoteGenerator

# Setup logging
logging.basicConfig(level=logging.INFO)

def test_note_quality():
    ng = NoteGenerator()
    
    print("\n--- Test 1: Concept Synthesis ---")
    context = ""
    # A transcript that describes a concept poorly/verbosely
    transcript = "So, basically, if you look at binary search, it cuts the array in half every time. That's why the time complexity is log n base 2."
    
    res = ng.generate_notes_incremental(transcript, context)
    print(f"Result 1:\n{res}")
    
    print("\n--- Test 2: Refinement/Clarification ---")
    context = "**Binary Search** cuts array in half."
    transcript = "Actually, specifically, it's O(log n) because of this halving nature. It's much faster than O(n)."
    
    res = ng.generate_notes_incremental(transcript, context)
    print(f"Result 2:\n{res}")

    print("\n--- Test 3: Greedy Fail Example (From User) ---")
    context = ""
    transcript = "Greedy ideas may come to mind, like taking the longest one, but they are not always effective. It doesn't guarantee a correct answer because the leftover part might be bad."
    
    res = ng.generate_notes_incremental(transcript, context)
    print(f"Result 3:\n{res}")

if __name__ == "__main__":
    try:
        test_note_quality()
    except Exception as e:
        print(f"Test failed: {e}")
