from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import math, random, asyncio, time, json
from typing import Dict, List, Optional

app = FastAPI(title="Market Data Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # for demo; restrict to ["http://127.0.0.1:8004"] in prod
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class Price(BaseModel):
    symbol: str
    price: float
    ts: float

SYMBOLS = ["AAPL", "MSFT", "SPY"]
state: Dict[str, float] = {s: 100.0 + 10*random.random() for s in SYMBOLS}
vols: Dict[str, float] = {s: 0.2 for s in SYMBOLS}
r = 0.01
dt = 0.1  # seconds per tick

class WSClient:
    def __init__(self, ws: WebSocket):
        self.ws = ws
        self.symbols: Optional[List[str]] = None  # None => all symbols

clients: List[WSClient] = []

async def gbm_loop():
    while True:
        now = time.time()
        for s in SYMBOLS:
            S = state[s]
            sigma = vols[s]
            Z = random.gauss(0.0, 1.0)
            incr = math.exp((r - 0.5*sigma*sigma)*dt + sigma*math.sqrt(dt)*Z)
            state[s] = max(0.01, S * incr)

        if clients:
            # prebuild a full snapshot
            full_snapshot = [{"symbol": s, "price": state[s], "ts": now} for s in SYMBOLS]
            dead: List[WSClient] = []
            for c in clients:
                try:
                    if c.symbols is None:
                        data = {"type": "prices", "data": full_snapshot}
                    else:
                        filt = [{"symbol": s, "price": state[s], "ts": now}
                                for s in c.symbols if s in state]
                        data = {"type": "prices", "data": filt}
                    await c.ws.send_text(json.dumps(data))
                except Exception:
                    dead.append(c)
            # drop dead clients
            for d in dead:
                if d in clients:
                    clients.remove(d)

        await asyncio.sleep(dt)

@app.on_event("startup")
async def start_bg():
    asyncio.create_task(gbm_loop())

@app.get("/price/{symbol}", response_model=Price)
async def get_price(symbol: str):
    if symbol not in state:
        return Price(symbol=symbol, price=float("nan"), ts=time.time())
    return Price(symbol=symbol, price=state[symbol], ts=time.time())

@app.get("/prices", response_model=List[Price])
async def get_all():
    ts = time.time()
    return [Price(symbol=s, price=state[s], ts=ts) for s in SYMBOLS]

@app.websocket("/ws")
async def ws_prices(websocket: WebSocket):
    await websocket.accept()
    client = WSClient(websocket)
    clients.append(client)
    # optional: send a greeting with available symbols
    await websocket.send_text(json.dumps({"type":"hello","symbols":SYMBOLS}))
    try:
        while True:
            # Accept subscribe/update messages any time
            msg = await websocket.receive_text()
            try:
                payload = json.loads(msg)
            except Exception:
                continue
            if not isinstance(payload, dict):
                continue
            mtype = payload.get("type")
            if mtype == "subscribe":
                syms = payload.get("symbols")
                if isinstance(syms, list) and all(isinstance(x, str) for x in syms):
                    client.symbols = syms
                    await websocket.send_text(json.dumps({"type":"subscribed","symbols":client.symbols}))
            elif mtype == "unsubscribe":
                client.symbols = None
                await websocket.send_text(json.dumps({"type":"subscribed","symbols":"ALL"}))
            elif mtype == "ping":
                await websocket.send_text(json.dumps({"type":"pong"}))
            else:
                # ignore unknown
                pass
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        if client in clients:
            clients.remove(client)