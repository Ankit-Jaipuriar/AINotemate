import uiautomation as auto
import time
import threading
import queue
from typing import Callable

class CaptionCapturer:
    def __init__(self, callback: Callable[[str], None]):
        self.callback = callback
        self.running = False
        self.window = None
        self.last_text = ""
        # self.text_queue = queue.Queue() # Using callback directly instead of queue
        self.thread = None

    def find_window(self):
        # "Live Captions" is the standard name in Windows 11
        # It might be a TopLevel window or a child of "Accessibility"
        print("Searching for 'Live Captions' window...")
        # Search depth 2 should be enough if it's top level or just below root
        window = auto.WindowControl(searchDepth=2, Name="Live Captions")
        if window.Exists(maxSearchSeconds=1):
            print(f"✅ FOUND WINDOW: '{window.Name}' (Class: {window.ClassName})")
            return window
        return None

    def _listen_loop(self):
        print("Caption Listener started.")
        # Using the context manager as requested by user
        with auto.UIAutomationInitializerInThread():
            while self.running:
                try:
                    if not self.window or not self.window.Exists(maxSearchSeconds=0.1):
                        self.window = self.find_window()
                        if not self.window:
                            time.sleep(1)  # wait before retrying search
                            continue

                    # In Live Captions, the text is usually in a distinct control.
                    # We often need to iterate children to find the TextControl or DocumentControl.
                    # Let's grab all text from the window.

                    current_text_segments = []

                    # Try finding the first TextControl
                    text_ctl = self.window.TextControl()
                    if text_ctl.Exists(maxSearchSeconds=0.1):
                        current_text_segments.append(text_ctl.Name)

                    # If that fails, try looking for the Name of the window's children
                    if not current_text_segments:
                        for child in self.window.GetChildren():
                            if child.Name:
                                current_text_segments.append(child.Name)

                    full_text = " ".join(current_text_segments).strip()

                    # TEXT DEBUG:
                    # print(f"Raw Text Found: '{full_text}'") 

                    if full_text and full_text != self.last_text:
                        # print(f"🆕 [CAPTION CHANGED] New length: {len(full_text)} | Old: {len(self.last_text)}", flush=True)
                        
                        # Robust overlapping check using difflib
                        # We want to find where self.last_text ends in full_text
                        import difflib
                        
                        # Optimization: Only check the end of last_text against the start of full_text?
                        # No, usually full_text IS the superset.
                        
                        matcher = difflib.SequenceMatcher(None, self.last_text, full_text)
                        match = matcher.find_longest_match(0, len(self.last_text), 0, len(full_text))
                        
                        # We expect the match to occur at the START of full_text (index 0)
                        # and ideally match the majority of last_text.
                        
                        if match.size > 0:
                            # The matching block in full_text ends at match.b + match.size
                            # Everything after that is new.
                            overlap_end_index = match.b + match.size
                            new_part = full_text[overlap_end_index:]
                            
                            # Correction detection: If overlap match doesn't cover the whole last_text, 
                            # it means previous text was "corrected". 
                            # We can't unsend, but we should start tracking from the new state.
                        else:
                            # No significant overlap found, assume all new
                             new_part = full_text

                        if new_part:
                            print(f"📝 [NEW SEGMENT] (+{len(new_part)} chars): '{new_part[:50]}...'", flush=True)
                            self.callback(new_part)
                        
                        self.last_text = full_text

                except Exception as e:
                    print(f"Error in caption loop: {e}")
                    # If an error occurs (e.g. window closed or COM error), reset the window handle
                    # to force a fresh search in the next iteration.
                    self.window = None
                    time.sleep(1)

                time.sleep(0.1)  # Poll interval

    def start(self):
        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._listen_loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False
        if self.thread:
            # Adding timeout to join to prevent hanging
            self.thread.join(timeout=1)
