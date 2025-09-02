from pydantic import BaseModel, Field
from typing import Optional, Literal, List, Dict
from datetime import datetime

class OrderIn(BaseModel):
    symbol: str
    side: Literal["BUY", "SELL"]
    qty: float
    type: Literal["MARKET"] = "MARKET"

class OrderOut(BaseModel):
    id: str
    status: Literal["NEW","FILLED","REJECTED"]
    symbol: str
    side: str
    qty: float
    price: float
    created_at: datetime

class Trade(BaseModel):
    id: str
    order_id: str
    symbol: str
    side: str
    qty: float
    price: float
    ts: datetime

class Position(BaseModel):
    symbol: str
    net_qty: float
    avg_price: float
    unrealized_pnl: Optional[float] = None

class EuropeanOptionReq(BaseModel):
    S0: float
    K: float
    r: float
    sigma: float
    T: float
    call_put: Literal["CALL","PUT"] = "CALL"
    n_paths: int = 100_000
    n_steps: int = 50
    antithetic: bool = True
    control_variate: bool = True

class AmericanOptionReq(BaseModel):
    S0: float
    K: float
    r: float
    sigma: float
    T: float
    call_put: Literal["CALL","PUT"] = "PUT"
    n_paths: int = 100_000
    n_steps: int = 50
    basis_degree: int = 3
    seed: Optional[int] = 42