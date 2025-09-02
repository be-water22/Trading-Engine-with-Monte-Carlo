import numpy as np
from dataclasses import dataclass
from .bs import black_scholes_call, black_scholes_put

@dataclass
class MCResult:
    price: float
    stderr: float
    ci95: tuple[float, float]
    paths: int
    steps: int

def _simulate_gbm_paths(S0, r, sigma, T, n_paths, n_steps, antithetic=False, seed=None):
    rng = np.random.default_rng(seed)
    dt = T / max(1, n_steps)
    m = n_paths if not antithetic else (n_paths + 1)//2
    Z = rng.standard_normal(size=(m, n_steps))
    drift = (r - 0.5*sigma**2)*dt
    vol = sigma * np.sqrt(dt)
    S = np.empty((m, n_steps+1), dtype=np.float64)
    S[:,0] = S0
    for t in range(1, n_steps+1):
        S[:,t] = S[:,t-1] * np.exp(drift + vol * Z[:,t-1])
    if antithetic:
        S_anti = np.empty_like(S)
        S_anti[:,0] = S0
        for t in range(1, n_steps+1):
            S_anti[:,t] = S_anti[:,t-1] * np.exp(drift - vol * Z[:,t-1])
        S = np.vstack([S, S_anti])[:n_paths, :]
    return S

def price_european_mc(S0, K, r, sigma, T, n_paths=100_000, n_steps=50,
                      call_put="CALL", antithetic=True, control_variate=True, seed=42):
    S = _simulate_gbm_paths(S0, r, sigma, T, n_paths, n_steps, antithetic=antithetic, seed=seed)
    ST = S[:, -1]
    disc = np.exp(-r*T)
    if call_put == "CALL":
        payoff = np.maximum(ST - K, 0.0)
        cv_exact = black_scholes_call(S0, K, r, sigma, T)
    else:
        payoff = np.maximum(K - ST, 0.0)
        cv_exact = black_scholes_put(S0, K, r, sigma, T)

    if control_variate:
        # Use same payoff as a control with known mean (BS). This collapses variance strongly.
        cv = payoff
        # Estimate beta using a slice to avoid degenerate cases:
        n0 = min(5000, payoff.shape[0])
        cov = np.cov(payoff[:n0], cv[:n0], ddof=1)[0, 1]
        var_cv = np.var(cv[:n0], ddof=1)
        beta = -cov / var_cv if var_cv > 0 else 0.0
        adj = payoff + beta * (cv - cv_exact)
        x = adj
    else:
        x = payoff

    disc_payoffs = disc * x
    price = float(np.mean(disc_payoffs))
    stderr = float(np.std(disc_payoffs, ddof=1) / np.sqrt(len(disc_payoffs)))
    ci = (price - 1.96*stderr, price + 1.96*stderr)
    return MCResult(price, stderr, ci, paths=len(disc_payoffs), steps=n_steps)

def price_american_put_lsm(S0, K, r, sigma, T, n_paths=100_000, n_steps=50, basis_degree=3, seed=42):
    S = _simulate_gbm_paths(S0, r, sigma, T, n_paths, n_steps, antithetic=True, seed=seed)
    dt = T / max(1, n_steps)
    df = np.exp(-r * dt)

    payoff = np.maximum(K - S, 0.0)
    cf = payoff[:, -1].copy()

    for t in range(n_steps-1, 0, -1):
        itm = payoff[:, t] > 1e-12
        if not np.any(itm):
            cf *= df
            continue
        X = S[itm, t]
        Y = cf[itm] * df  # discount CF one step to t

        # polynomial basis: [1, S, S^2, ...]
        A = np.vander(X, N=basis_degree+1, increasing=True)
        coeff, *_ = np.linalg.lstsq(A, Y, rcond=None)
        cont = A @ coeff

        ex_now = payoff[itm, t] > cont
        idx_itm = np.where(itm)[0]

        # exercise now
        cf[idx_itm[ex_now]] = payoff[idx_itm[ex_now], t]
        # continue (already discounted)
        cf[idx_itm[~ex_now]] = Y[~ex_now]

        # out-of-the-money paths: just discount their CF one step
        cf[~itm] *= df

    # At t=0: decide between immediate exercise vs continuation
    cont0 = np.mean(cf) * df
    imm0 = max(0.0, K - S0)
    price = float(max(imm0, cont0))

    # Use discounted CF distribution for stderr (approx.)
    disc_cf0 = cf * df
    stderr = float(np.std(disc_cf0, ddof=1) / np.sqrt(S.shape[0]))
    ci = (price - 1.96*stderr, price + 1.96*stderr)
    return MCResult(price, stderr, ci, paths=S.shape[0], steps=n_steps)

from math import log, sqrt, exp
from .bs import _phi  # uses erf-based CDF from bs.py

def _geom_asian_closed_form(S0, K, r, sigma, T, m, call_put="CALL"):
    # Discrete, equally-spaced geometric Asian option (Kemna & Vorst)
    # t_k = k*T/m, k=1..m
    muG = log(S0) + (r - 0.5 * sigma**2) * (T * (m + 1) / (2 * m))
    varW = T * ((m + 1) * (2 * m + 1) / (6 * m * m))
    sigG = sigma * sqrt(varW)
    if sigG < 1e-12:
        # As m->inf and sigma->0 fallback
        ag = exp(muG)
        disc = exp(-r*T)
        intrinsic = max(0.0, (ag - K) if call_put == "CALL" else (K - ag))
        return disc * intrinsic
    d1 = (muG - log(K) + sigG * sigG) / sigG
    d2 = d1 - sigG
    disc = exp(-r * T)
    Eg = exp(muG + 0.5 * sigG * sigG)
    if call_put == "CALL":
        return disc * (Eg * _phi(d1) - K * _phi(d2))
    else:
        return disc * (K * _phi(-d2) - Eg * _phi(-d1))

def price_asian_arith_mc(S0, K, r, sigma, T, n_paths=100_000, n_steps=50,
                         call_put="CALL", antithetic=True, control_variate=True, seed=42):
    # Monte Carlo for arithmetic Asian, control variate = geometric Asian closed-form
    rng = np.random.default_rng(seed)
    dt = T / n_steps
    m = n_paths if not antithetic else (n_paths + 1)//2
    Z = rng.standard_normal(size=(m, n_steps))
    drift = (r - 0.5*sigma**2)*dt
    vol = sigma * np.sqrt(dt)
    S = np.empty((m, n_steps+1), dtype=np.float64)
    S[:,0] = S0
    for t in range(1, n_steps+1):
        S[:,t] = S[:,t-1] * np.exp(drift + vol * Z[:,t-1])
    if antithetic:
        S_anti = np.empty_like(S)
        S_anti[:,0] = S0
        for t in range(1, n_steps+1):
            S_anti[:,t] = S_anti[:,t-1] * np.exp(drift - vol * Z[:,t-1])
        S = np.vstack([S, S_anti])[:n_paths, :]

    arith_avg = np.mean(S[:, 1:], axis=1)  # exclude t=0
    geom_avg = np.exp(np.mean(np.log(S[:, 1:]), axis=1) )

    disc = np.exp(-r*T)
    if call_put == "CALL":
        payoff = np.maximum(arith_avg - K, 0.0)
        payoff_geom = np.maximum(geom_avg - K, 0.0)
    else:
        payoff = np.maximum(K - arith_avg, 0.0)
        payoff_geom = np.maximum(K - geom_avg, 0.0)

    if control_variate:
        cv_exact = _geom_asian_closed_form(S0, K, r, sigma, T, m=n_steps, call_put=call_put)
        # Estimate beta on a subset
        n0 = min(5000, payoff.shape[0])
        cov = np.cov(payoff[:n0], payoff_geom[:n0], ddof=1)[0, 1]
        var_cv = np.var(payoff_geom[:n0], ddof=1)
        beta = -cov / var_cv if var_cv > 0 else 0.0
        adj = payoff + beta * (payoff_geom - cv_exact)
        x = adj
    else:
        x = payoff

    disc_payoffs = disc * x
    price = float(np.mean(disc_payoffs))
    stderr = float(np.std(disc_payoffs, ddof=1) / np.sqrt(len(disc_payoffs)))
    ci = (price - 1.96*stderr, price + 1.96*stderr)
    return MCResult(price, stderr, ci, paths=len(disc_payoffs), steps=n_steps)

def price_barrier_european_mc(S0, K, r, sigma, T, barrier, barrier_type="DO",
                              n_paths=100_000, n_steps=50, call_put="CALL",
                              antithetic=True, seed=42):
    # Barrier types: DO, DI (down-out/in), UO, UI (up-out/in). Discrete monitoring at n_steps.
    S = _simulate_gbm_paths(S0, r, sigma, T, n_paths, n_steps, antithetic=antithetic, seed=seed)
    ST = S[:, -1]
    disc = np.exp(-r*T)
    if call_put == "CALL":
        eu = np.maximum(ST - K, 0.0)
    else:
        eu = np.maximum(K - ST, 0.0)

    # detect crossings
    path_min = S.min(axis=1)
    path_max = S.max(axis=1)
    if barrier_type == "DO":
        knocked = path_min <= barrier
        payoff = np.where(knocked, 0.0, eu)
    elif barrier_type == "DI":
        knocked = path_min <= barrier
        payoff = np.where(knocked, eu, 0.0)
    elif barrier_type == "UO":
        knocked = path_max >= barrier
        payoff = np.where(knocked, 0.0, eu)
    elif barrier_type == "UI":
        knocked = path_max >= barrier
        payoff = np.where(knocked, eu, 0.0)
    else:
        raise ValueError("barrier_type must be one of: DO, DI, UO, UI")

    disc_payoffs = disc * payoff
    price = float(np.mean(disc_payoffs))
    stderr = float(np.std(disc_payoffs, ddof=1) / np.sqrt(len(disc_payoffs)))
    ci = (price - 1.96*stderr, price + 1.96*stderr)
    return MCResult(price, stderr, ci, paths=S.shape[0], steps=n_steps)