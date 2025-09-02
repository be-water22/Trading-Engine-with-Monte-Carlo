import asyncio, websockets, json

async def run():
    uri = "ws://127.0.0.1:8000/ws"
    async with websockets.connect(uri, ping_interval=20, ping_timeout=20) as ws:
        # Subscribe to AAPL and SPY only
        sub = {"type":"subscribe","symbols":["AAPL","SPY"]}
        await ws.send(json.dumps(sub))
        async for msg in ws:
            print(msg)

if __name__ == "__main__":
    asyncio.run(run())