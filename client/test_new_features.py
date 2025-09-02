import asyncio, httpx

def print_json_or_text(label, r: httpx.Response):
    ctype = r.headers.get("content-type","")
    print(f"{label} status={r.status_code}")
    if "application/json" in ctype.lower():
        print(r.json())
    else:
        print(r.text[:500])

async def test_new_features():
    async with httpx.AsyncClient(timeout=10.0) as client:
        # Test Asian option pricing
        print("=== Testing Asian Option ===")
        asian_req = {
            "S0": 100, "K": 100, "r": 0.01, "sigma": 0.2, "T": 1.0,
            "call_put": "CALL", "n_paths": 50000, "n_steps": 50,
            "antithetic": True, "control_variate": True
        }
        r = await client.post("http://127.0.0.1:8001/price/asian", json=asian_req)
        print_json_or_text("Asian Call", r)

        # Test Barrier option pricing
        print("\n=== Testing Barrier Option ===")
        barrier_req = {
            "S0": 100, "K": 100, "r": 0.01, "sigma": 0.2, "T": 1.0,
            "call_put":"CALL", "barrier": 90, "barrier_type": "DO", 
            "n_paths": 50000, "n_steps": 100
        }
        r = await client.post("http://127.0.0.1:8001/price/barrier", json=barrier_req)
        print_json_or_text("Barrier Down-Out Call", r)

        # Test risk rejection
        print("\n=== Testing Risk Management ===")
        big_order = {"symbol":"AAPL","side":"BUY","qty":999999,"type":"MARKET"}
        r = await client.post("http://127.0.0.1:8002/orders", json=big_order)
        print_json_or_text("Large Order (should be rejected)", r)

        # Test normal order
        normal_order = {"symbol":"AAPL","side":"BUY","qty":100,"type":"MARKET"}
        r = await client.post("http://127.0.0.1:8002/orders", json=normal_order)
        print_json_or_text("Normal Order", r)

if __name__ == "__main__":
    asyncio.run(test_new_features())