from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Literal, Optional
from .mc import (
    price_european_mc,
    price_american_put_lsm,
    price_asian_arith_mc,
    price_barrier_european_mc,
)

app = FastAPI(title="Pricing MC Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # for demo; restrict to ["http://127.0.0.1:8004"] in prod
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class EuropeanOptionReq(BaseModel):
    S0: float; K: float; r: float; sigma: float; T: float
    call_put: Literal["CALL","PUT"] = "CALL"
    n_paths: int = 100_000
    n_steps: int = 50
    antithetic: bool = True
    control_variate: bool = True

class AmericanOptionReq(BaseModel):
    S0: float; K: float; r: float; sigma: float; T: float
    call_put: Literal["CALL","PUT"] = "PUT"
    n_paths: int = 100_000
    n_steps: int = 50
    basis_degree: int = 3
    seed: Optional[int] = 42

class AsianOptionReq(BaseModel):
    S0: float; K: float; r: float; sigma: float; T: float
    call_put: Literal["CALL","PUT"] = "CALL"
    n_paths: int = 100_000
    n_steps: int = 50
    antithetic: bool = True
    control_variate: bool = True

class BarrierOptionReq(BaseModel):
    S0: float; K: float; r: float; sigma: float; T: float
    call_put: Literal["CALL","PUT"] = "CALL"
    barrier: float
    barrier_type: Literal["DO","DI","UO","UI"] = "DO"
    n_paths: int = 100_000
    n_steps: int = 50
    antithetic: bool = True

@app.post("/price/european")
def price_euro(req: EuropeanOptionReq):
    res = price_european_mc(
        S0=req.S0, K=req.K, r=req.r, sigma=req.sigma, T=req.T,
        n_paths=req.n_paths, n_steps=req.n_steps,
        call_put=req.call_put, antithetic=req.antithetic, control_variate=req.control_variate, seed=42
    )
    return {"price": res.price, "stderr": res.stderr, "ci95": res.ci95, "paths": res.paths, "steps": res.steps}

@app.post("/price/american")
def price_amer(req: AmericanOptionReq):
    if req.call_put != "PUT":
        return {"error": "LSM here is implemented for PUT. We can extend to CALL with dividends later."}
    res = price_american_put_lsm(
        S0=req.S0, K=req.K, r=req.r, sigma=req.sigma, T=req.T,
        n_paths=req.n_paths, n_steps=req.n_steps, basis_degree=req.basis_degree, seed=req.seed or 42
    )
    return {"price": res.price, "stderr": res.stderr, "ci95": res.ci95, "paths": res.paths, "steps": res.steps}

@app.post("/price/asian")
def price_asian(req: AsianOptionReq):
    res = price_asian_arith_mc(
        S0=req.S0, K=req.K, r=req.r, sigma=req.sigma, T=req.T,
        n_paths=req.n_paths, n_steps=req.n_steps, call_put=req.call_put,
        antithetic=req.antithetic, control_variate=req.control_variate, seed=42
    )
    return {"price": res.price, "stderr": res.stderr, "ci95": res.ci95, "paths": res.paths, "steps": res.steps}

@app.post("/price/barrier")
def price_barrier(req: BarrierOptionReq):
    res = price_barrier_european_mc(
        S0=req.S0, K=req.K, r=req.r, sigma=req.sigma, T=req.T,
        barrier=req.barrier, barrier_type=req.barrier_type,
        n_paths=req.n_paths, n_steps=req.n_steps, call_put=req.call_put,
        antithetic=req.antithetic, seed=42
    )
    return {"price": res.price, "stderr": res.stderr, "ci95": res.ci95, "paths": res.paths, "steps": res.steps}