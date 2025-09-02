from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
import numpy as np
from motor.motor_asyncio import AsyncIOMotorClient
from bson import ObjectId

class Settings(BaseSettings):
    MONGODB_URI: str = "mongodb://localhost:27017"
    DB_NAME: str = "trading_engine"
    # IMPORTANT: ignore extra env vars (e.g., RISK_* from OMS) so we don't error
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
app = FastAPI(title="Backtester Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # for demo; restrict to ["http://127.0.0.1:8004"] in prod
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

mongo_client: AsyncIOMotorClient | None = None
db = None

@app.on_event("startup")
async def startup():
    global mongo_client, db
    mongo_client = AsyncIOMotorClient(settings.MONGODB_URI)
    db = mongo_client[settings.DB_NAME]
    await db.backtests.create_index("created_at")
    await db.backtest_trades.create_index("backtest_id")

@app.on_event("shutdown")
async def shutdown():
    if mongo_client:
        mongo_client.close()

class BacktestReq(BaseModel):
    symbol: str = "AAPL"
    S0: float = 100.0
    mu: float = 0.05        # annual drift
    sigma: float = 0.2      # annual vol
    n_bars: int = 1000      # number of bars (daily)
    short_window: int = 20
    long_window: int = 50
    slippage_bps: float = 1.0   # per trade, both on entry and exit (bps)
    fee_per_trade: float = 0.0  # fixed cost
    seed: Optional[int] = 42
    initial_capital: float = 100000.0
    units: int = 1           # shares per trade (simple sizing)

class BacktestSummary(BaseModel):
    id: str
    symbol: str
    created_at: datetime
    metrics: Dict[str, Any]
    params: Dict[str, Any]

def _simulate_gbm_series(S0, mu, sigma, n, seed=None):
    rng = np.random.default_rng(seed)
    dt = 1.0 / 252.0
    Z = rng.standard_normal(size=n-1)
    ret = (mu - 0.5*sigma*sigma)*dt + sigma*np.sqrt(dt)*Z
    S = np.empty(n, dtype=np.float64)
    S[0] = S0
    S[1:] = S0 * np.exp(np.cumsum(ret))
    return S

def _rolling_mean(x, w):
    if w <= 1:
        return x.copy()
    # use convolution-based rolling mean
    kernel = np.ones(w) / w
    y = np.convolve(x, kernel, mode="full")
    y = y[w-1: w-1+len(x)]
    # prepend NaNs for first w-1
    out = np.empty_like(x)
    out[:w-1] = np.nan
    out[w-1:] = y[w-1:]
    return out

def _metrics_from_equity(eq, dt_days=1.0):
    eq = np.asarray(eq, dtype=np.float64)
    n = len(eq)
    if n < 2:
        return {"CAGR": 0.0, "Sharpe": 0.0, "MaxDrawdown": 0.0, "Return": 0.0}
    ret = eq[1:] / eq[:-1] - 1.0
    ann_factor = 252.0 * (dt_days)  # dt_days=1 -> 252 trading days/year
    mean_r = np.nanmean(ret)
    std_r = np.nanstd(ret, ddof=1)
    sharpe = float(np.sqrt(ann_factor) * mean_r / std_r) if std_r > 0 else 0.0
    total_return = float(eq[-1]/eq[0] - 1.0)
    years = (n * dt_days) / 252.0
    cagr = float((eq[-1]/eq[0])**(1.0 / max(years, 1e-9)) - 1.0) if eq[0] > 0 else 0.0
    # max drawdown
    peak = np.maximum.accumulate(eq)
    dd = 1.0 - eq / np.maximum(peak, 1e-12)
    mdd = float(np.nanmax(dd))
    return {"CAGR": cagr, "Sharpe": sharpe, "MaxDrawdown": mdd, "Return": total_return}

@app.post("/backtest/run")
async def run_backtest(req: BacktestReq):
    # 1) simulate prices
    S = _simulate_gbm_series(req.S0, req.mu, req.sigma, req.n_bars, seed=req.seed)
    t0 = datetime.utcnow() - timedelta(days=req.n_bars)
    times = [t0 + timedelta(days=i) for i in range(req.n_bars)]

    # 2) indicators
    sma_s = _rolling_mean(S, req.short_window)
    sma_l = _rolling_mean(S, req.long_window)

    # 3) signal: long-only when short > long, else flat; use 1-bar delay (no lookahead)
    signal_raw = (sma_s > sma_l).astype(np.int8)
    signal = np.zeros_like(signal_raw)
    signal[1:] = signal_raw[:-1]  # shift by 1
    # flatten NaNs => 0
    signal[~np.isfinite(sma_s)] = 0
    signal[~np.isfinite(sma_l)] = 0

    # 4) compute returns and trades
    eq = np.empty_like(S)
    eq[0] = req.initial_capital
    trades = []
    pos_prev = 0
    fee = req.fee_per_trade
    slip = req.slippage_bps / 1e4  # convert bps to fraction
    units = int(req.units)

    for i in range(1, len(S)):
        pos = int(signal[i])
        price = float(S[i])
        prev_price = float(S[i-1])

        # trade if position changed
        if pos != pos_prev:
            side = "BUY" if pos == 1 else "SELL"
            trade_cost = fee + slip * price * units
            trades.append({
                "symbol": req.symbol,
                "ts": times[i],
                "side": side,
                "qty": units,
                "price": price,
                "cost": trade_cost,
            })
            # subtract costs from equity immediately
            eq[i-1] -= trade_cost

        # PnL from holding
        hold_ret = pos_prev * units * (price - prev_price)
        eq[i] = eq[i-1] + hold_ret

        pos_prev = pos

    metrics = _metrics_from_equity(eq, dt_days=1.0)

    # 5) persist
    bt_doc = {
        "symbol": req.symbol,
        "created_at": datetime.utcnow(),
        "params": req.model_dump(),
        "metrics": metrics,
        "equity": [{"ts": times[i], "equity": float(eq[i])} for i in range(len(eq))],
    }
    res = await db.backtests.insert_one(bt_doc)
    bt_id = res.inserted_id

    for tr in trades:
        tr["backtest_id"] = bt_id
    if trades:
        await db.backtest_trades.insert_many(trades)

    return {
        "id": str(bt_id),
        "metrics": metrics,
        "n_trades": len(trades),
        "final_equity": float(eq[-1]),
    }

@app.get("/backtests", response_model=List[BacktestSummary])
async def list_backtests(limit: int = 25):
    cursor = db.backtests.find().sort("created_at", -1).limit(limit)
    out = []
    async for d in cursor:
        out.append(BacktestSummary(
            id=str(d["_id"]),
            symbol=d["symbol"],
            created_at=d["created_at"],
            metrics=d["metrics"],
            params=d["params"],
        ))
    return out

@app.get("/backtest/{bt_id}")
async def get_backtest(bt_id: str):
    try:
        oid = ObjectId(bt_id)
    except Exception:
        raise HTTPException(400, "Invalid id")
    doc = await db.backtests.find_one({"_id": oid})
    if not doc:
        raise HTTPException(404, "Not found")
    doc["id"] = str(doc.pop("_id"))
    return doc

@app.get("/backtest/{bt_id}/trades")
async def get_trades(bt_id: str):
    try:
        oid = ObjectId(bt_id)
    except Exception:
        raise HTTPException(400, "Invalid id")
    cursor = db.backtest_trades.find({"backtest_id": oid}).sort("ts", 1)
    out = []
    async for d in cursor:
        d["id"] = str(d.pop("_id"))
        d["backtest_id"] = str(d["backtest_id"])
        out.append(d)
    return out