import asyncio, websockets, json

async def run():
    uri = "ws://127.0.0.1:8000/ws"
    async with websockets.connect(uri, ping_interval=20, ping_timeout=20) as ws:
        # Don't send subscription - receive all symbols
        print("Connected - receiving all symbols")
        async for msg in ws:
            print(msg)

if __name__ == "__main__":
    asyncio.run(run())