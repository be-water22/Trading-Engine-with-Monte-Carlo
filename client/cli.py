import asyncio, httpx

def print_json_or_text(label, r: httpx.Response):
    ctype = r.headers.get("content-type","")
    print(f"{label} status={r.status_code}")
    if "application/json" in ctype.lower():
        print(r.json())
    else:
        print(r.text[:500])

async def main():
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.get("http://127.0.0.1:8000/prices")
        print_json_or_text("Prices", r)

        req = {
            "S0": 100, "K": 100, "r": 0.01, "sigma": 0.2, "T": 1.0,
            "call_put":"CALL", "n_paths": 50000, "n_steps": 50,
            "antithetic": True, "control_variate": True
        }
        r = await client.post("http://127.0.0.1:8001/price/european", json=req)
        print_json_or_text("European MC", r)

        req2 = {
            "S0": 100, "K": 100, "r": 0.01, "sigma": 0.2, "T": 1.0,
            "call_put":"PUT", "n_paths": 50000, "n_steps": 50, "basis_degree": 3
        }
        r = await client.post("http://127.0.0.1:8001/price/american", json=req2)
        print_json_or_text("American LSM", r)

        order = {"symbol":"AAPL","side":"BUY","qty":10,"type":"MARKET"}
        r = await client.post("http://127.0.0.1:8002/orders", json=order)
        print_json_or_text("Order", r)

        r = await client.get("http://127.0.0.1:8002/positions")
        print_json_or_text("Positions", r)

if __name__ == "__main__":
    asyncio.run(main())