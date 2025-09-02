import asyncio, httpx, json

async def test_backtester():
    async with httpx.AsyncClient(timeout=30.0) as c:
        print("=== Running Backtest ===")
        req = {
            "symbol":"AAPL","S0":100,"mu":0.05,"sigma":0.2,"n_bars":500,
            "short_window":20,"long_window":50,"slippage_bps":1.0,"fee_per_trade":0.0,
            "initial_capital":100000,"units":10
        }
        r = await c.post("http://127.0.0.1:8003/backtest/run", json=req)
        print("Run:", r.status_code, r.json())
        
        if r.status_code == 200:
            bt_id = r.json()["id"]
            
            print("\n=== Backtest Summary ===")
            r = await c.get(f"http://127.0.0.1:8003/backtest/{bt_id}")
            summary = r.json()
            print("Summary keys:", list(summary.keys()))
            print("Metrics:", summary.get("metrics", {}))
            
            print("\n=== Trades ===")
            r = await c.get(f"http://127.0.0.1:8003/backtest/{bt_id}/trades")
            trades = r.json()
            print("Trades count:", len(trades))
            if trades:
                print("First trade:", trades[0])
                print("Last trade:", trades[-1])
            
            print("\n=== List All Backtests ===")
            r = await c.get("http://127.0.0.1:8003/backtests")
            backtests = r.json()
            print("Total backtests:", len(backtests))

if __name__ == "__main__":
    asyncio.run(test_backtester())