from dataclasses import dataclass

@dataclass
class RiskConfig:
    max_order_qty: float
    max_order_notional: float
    max_position_qty_per_symbol: float
    max_position_notional_per_symbol: float

class RiskManager:
    def __init__(self, cfg: RiskConfig):
        self.cfg = cfg

    def check_order(self, side: str, qty: float, price: float, current_net_qty: float):
        notional = qty * price
        if qty <= 0:
            return False, "Quantity must be positive"
        if qty > self.cfg.max_order_qty:
            return False, f"Order qty {qty} exceeds max {self.cfg.max_order_qty}"
        if notional > self.cfg.max_order_notional:
            return False, f"Order notional {notional:.2f} exceeds max {self.cfg.max_order_notional:.2f}"

        post_qty = current_net_qty + (qty if side == "BUY" else -qty)
        post_notional = abs(post_qty) * price
        if abs(post_qty) > self.cfg.max_position_qty_per_symbol:
            return False, f"Post-trade position {post_qty} exceeds limit {self.cfg.max_position_qty_per_symbol}"
        if post_notional > self.cfg.max_position_notional_per_symbol:
            return False, f"Post-trade notional {post_notional:.2f} exceeds limit {self.cfg.max_position_notional_per_symbol:.2f}"

        return True, "OK"