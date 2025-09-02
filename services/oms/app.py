import os, time
from datetime import datetime
from typing import Any
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic_settings import BaseSettings, SettingsConfigDict
from motor.motor_asyncio import AsyncIOMotorClient
import httpx
from bson import ObjectId
from common.schemas import OrderIn, OrderOut
from .risk import RiskManager, RiskConfig

class Settings(BaseSettings):
    MONGODB_URI: str = "mongodb://localhost:27017"
    DB_NAME: str = "trading_engine"
    MARKET_DATA_URL: str = "http://127.0.0.1:8000"
    # Risk settings
    RISK_MAX_ORDER_QTY: float = 10000
    RISK_MAX_ORDER_NOTIONAL: float = 500000
    RISK_MAX_POSITION_QTY_PER_SYMBOL: float = 20000
    RISK_MAX_POSITION_NOTIONAL_PER_SYMBOL: float = 1000000
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
app = FastAPI(title="OMS Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # for demo; restrict to ["http://127.0.0.1:8004"] in prod
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

mongo_client: AsyncIOMotorClient | None = None
db = None
risk = RiskManager(RiskConfig(
    max_order_qty=settings.RISK_MAX_ORDER_QTY,
    max_order_notional=settings.RISK_MAX_ORDER_NOTIONAL,
    max_position_qty_per_symbol=settings.RISK_MAX_POSITION_QTY_PER_SYMBOL,
    max_position_notional_per_symbol=settings.RISK_MAX_POSITION_NOTIONAL_PER_SYMBOL,
))

def oid_str(o: Any) -> str:
    return str(o) if isinstance(o, ObjectId) else str(o)

@app.on_event("startup")
async def startup():
    global mongo_client, db
    mongo_client = AsyncIOMotorClient(settings.MONGODB_URI)
    db = mongo_client[settings.DB_NAME]
    # Indexes
    await db.orders.create_index("created_at")
    await db.trades.create_index("ts")
    await db.trades.create_index([("symbol", 1)])

@app.on_event("shutdown")
async def shutdown():
    mongo_client.close()

async def get_net_position_qty(symbol: str) -> float:
    pipeline = [
        {"$match": {"symbol": symbol}},
        {"$group": {
            "_id": "$symbol",
            "buy_qty": {"$sum": {"$cond": [{"$eq": ["$side", "BUY"]}, "$qty", 0]}},
            "sell_qty": {"$sum": {"$cond": [{"$eq": ["$side", "SELL"]}, "$qty", 0]}}
        }}
    ]
    cursor = db.trades.aggregate(pipeline)
    doc = await cursor.to_list(length=1)
    if not doc:
        return 0.0
    row = doc[0]
    return float(row["buy_qty"] - row["sell_qty"])

@app.post("/orders", response_model=OrderOut)
async def create_order(order: OrderIn):
    # 1. Get current price
    async with httpx.AsyncClient(timeout=3.0) as client:
        r = await client.get(f"{settings.MARKET_DATA_URL}/price/{order.symbol}")
        if r.status_code != 200:
            raise HTTPException(400, "Price unavailable")
        px = r.json().get("price")
        if px is None or not (px == px):
            raise HTTPException(400, "Symbol not found")

    # 2. Risk checks
    current_net_qty = await get_net_position_qty(order.symbol)
    ok, reason = risk.check_order(order.side, order.qty, float(px), current_net_qty)
    if not ok:
        raise HTTPException(status_code=400, detail=f"Order rejected: {reason}")

    # 3. Fill immediately (market order)
    created_at = datetime.utcnow()
    order_doc = {
        "symbol": order.symbol,
        "side": order.side,
        "qty": order.qty,
        "type": order.type,
        "status": "FILLED",
        "price": float(px),
        "created_at": created_at,
    }
    res = await db.orders.insert_one(order_doc)
    order_id = res.inserted_id

    trade_doc = {
        "order_id": order_id,
        "symbol": order.symbol,
        "side": order.side,
        "qty": order.qty,
        "price": float(px),
        "ts": created_at,
    }
    await db.trades.insert_one(trade_doc)

    return OrderOut(
        id=oid_str(order_id),
        status="FILLED",
        symbol=order.symbol,
        side=order.side,
        qty=order.qty,
        price=float(px),
        created_at=created_at,
    )

@app.get("/orders/{order_id}")
async def get_order(order_id: str):
    doc = await db.orders.find_one({"_id": ObjectId(order_id)})
    if not doc:
        raise HTTPException(404, "Not found")
    doc["id"] = oid_str(doc.pop("_id"))
    return doc

@app.get("/orders")
async def list_orders(limit: int = 50):
    cursor = db.orders.find().sort("created_at", -1).limit(limit)
    out = []
    async for d in cursor:
        d["id"] = oid_str(d.pop("_id"))
        out.append(d)
    return out

@app.get("/trades")
async def list_trades(limit: int = 100):
    cursor = db.trades.find().sort("ts", -1).limit(limit)
    out = []
    async for d in cursor:
        d["id"] = oid_str(d.pop("_id"))
        d["order_id"] = oid_str(d["order_id"])
        out.append(d)
    return out

@app.get("/positions")
async def positions():
    # Aggregate trades into positions: net qty and VWAP
    pipeline = [
        {"$group": {
            "_id": "$symbol",
            "buy_qty": {"$sum": {"$cond": [{"$eq": ["$side", "BUY"]}, "$qty", 0]}},
            "buy_amt": {"$sum": {"$cond": [{"$eq": ["$side", "BUY"]}, {"$multiply": ["$qty", "$price"]}, 0]}},
            "sell_qty": {"$sum": {"$cond": [{"$eq": ["$side", "SELL"]}, "$qty", 0]}},
            "sell_amt": {"$sum": {"$cond": [{"$eq": ["$side", "SELL"]}, {"$multiply": ["$qty", "$price"]}, 0]}}
        }}
    ]
    cursor = db.trades.aggregate(pipeline)
    pos = []
    async for row in cursor:
        sym = row["_id"]
        net_qty = float(row["buy_qty"] - row["sell_qty"])
        gross_amt = float(row["buy_amt"] - row["sell_amt"])
        avg_price = float(gross_amt / net_qty) if abs(net_qty) > 1e-12 else 0.0
        pos.append({"symbol": sym, "net_qty": net_qty, "avg_price": avg_price})
    return pos