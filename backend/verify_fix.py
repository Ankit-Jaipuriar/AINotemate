import asyncio
import websockets
import json

async def simulate_stream():
    uri = "ws://127.0.0.1:8000/ws"
    async with websockets.connect(uri) as websocket:
        # Simulate partial chunks that would cause issues before
        messages = [
            "This",
            " ",
            "is",
            " ",
            "a",
            " ",
            "tes",
            "t", # Split word
            " ",
            "of",
            " ",
            "spacing."
        ]
        
        for msg in messages:
            await websocket.send(json.dumps({
                "type": "transcription",
                "content": msg
            }))
            print(f"Sent: '{msg}'")
            await asyncio.sleep(0.5)

if __name__ == "__main__":
    asyncio.run(simulate_stream())
