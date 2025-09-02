from math import log, sqrt, exp, erf

def _phi(x: float) -> float:
    # Standard normal CDF via error function
    return 0.5 * (1.0 + erf(x / sqrt(2.0)))

def black_scholes_call(S0, K, r, sigma, T):
    if T <= 0 or sigma <= 0:
        return max(0.0, S0 - K)
    d1 = (log(S0 / K) + (r + 0.5 * sigma * sigma) * T) / (sigma * sqrt(T))
    d2 = d1 - sigma * sqrt(T)
    return S0 * _phi(d1) - K * exp(-r * T) * _phi(d2)

def black_scholes_put(S0, K, r, sigma, T):
    if T <= 0 or sigma <= 0:
        return max(0.0, K - S0)
    d1 = (log(S0 / K) + (r + 0.5 * sigma * sigma) * T) / (sigma * sqrt(T))
    d2 = d1 - sigma * sqrt(T)
    return K * exp(-r * T) * _phi(-d2) - S0 * _phi(-d1)