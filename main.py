"""RIDGE RUNNER — a cbBTC/USDC bot for make.fun's
"BTC scalp race on 1-minute bars: race a trading bot live for 4 hours"
(btc-race-4h-20261201-1000).

Strategy (see STUDY.md in the work dir for the full evidence):
- Core $400 buys the trend: close above its 60-bar EMA and 60-bar return
  positive, plus a 15-bar return above +0.30%.
- $100 dip slices/scalps buy 15-bar pullbacks below -0.20%. Slices only
  inside an uptrend; scalps any time. Each slice/scalp takes profit at
  +0.40% above its own entry; scalps stop out at -0.60%.
- Full exit when the close falls 3% below the 120-bar peak, or 4% below
  the core's entry; the core also exits when it is underwater and the
  30-bar return is below -0.30%.
- Everything is window-relative: every indicator is built from the bars
  this run has seen, starting cold at bar 0. No clock, no randomness, no
  files outside the repository, no end-of-window knowledge.

Speaks agent-fun/bars-replay/v1 through the kit's Python shim in vendor/
(copied byte for byte from the competition kit). Run: python3 -P -s main.py
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
CORE = 400_000_000          # $400 core buy, quote units (micro-USDC)
SLICE = 100_000_000         # $100 slice/scalp buy (the min notional)
MAXPOS = 950_000_000        # max position value $950
ENTRY_RET15 = 0.003         # core entry: 15-bar return > +0.30%
DIP = 0.002                 # dip-buy trigger: 15-bar return < -0.20%
TP = 0.004                  # slice/scalp take-profit +0.40%
SL = 0.006                  # scalp stop-loss -0.60%
TRAIL = 0.03                # full exit: close < 120-bar peak - 3%
HARD = 0.04                 # full exit: close < core entry - 4%
CORE_FADE = 0.003           # core exit: underwater + 30-bar return < -0.30%
WARM = 15                   # bars before any decision (need a 15-bar return)
MIN_NOTIONAL = 100_000_000  # $100: the protocol's minimum per order
MAX_SLIP = 100              # max_slippage_bps on every order


def value_of(qty, price):
    """What qty is worth at price, in quote units (micro-USDC)."""
    return qty * price // 10**7


class Bot:
    def __init__(self):
        self.closes = []
        self.ema60 = None
        self.lots = []          # {"qty","price","kind","id"}; oldest first
        self.next_lot = 1
        self.pending_buy = {}   # client_id -> kind ("core"/"slice"/"scalp")
        self.counter = 0

    def ret(self, n):
        if len(self.closes) <= n:
            return 0.0
        return self.closes[-1] / self.closes[-1 - n] - 1

    def _buy(self, notional, kind):
        self.counter += 1
        cid = "b%d-%s" % (self.counter, kind)
        self.pending_buy[cid] = kind
        return {"side": "buy", "client_id": cid, "symbol": SYMBOL,
                "notional_quote_units": notional, "max_slippage_bps": MAX_SLIP}

    def _sell(self, qty, lot_id):
        self.counter += 1
        cid = "s%d-%d" % (lot_id, self.counter)
        return {"side": "sell", "client_id": cid, "symbol": SYMBOL,
                "qty": qty, "max_slippage_bps": MAX_SLIP}

    def _sell_all(self, qty):
        self.counter += 1
        cid = "flat-%d" % self.counter
        return {"side": "sell", "client_id": cid, "symbol": SYMBOL,
                "qty": qty, "max_slippage_bps": MAX_SLIP}

    def on_batch(self, state, batch):
        # 1. Fold in the fills of the orders decided on the previous batch.
        for f in batch.get("fills", []):
            cid = f.get("client_id", "")
            if f.get("status") != "filled":
                self.pending_buy.pop(cid, None)
                continue
            if f.get("side") == "buy":
                kind = self.pending_buy.pop(cid, "slice")
                self.lots.append({"qty": int(f["qty"]), "price": int(f["price"]),
                                  "kind": kind, "id": self.next_lot})
                self.next_lot += 1
            else:
                q = int(f["qty"])
                lot_id = None
                if cid.startswith("s"):
                    try:
                        lot_id = int(cid[1:].split("-")[0])
                    except ValueError:
                        lot_id = None
                if lot_id is not None:
                    for lot in self.lots:
                        if lot["id"] == lot_id and q > 0:
                            take = min(q, lot["qty"])
                            lot["qty"] -= take
                            q -= take
                            break
                while q > 0 and self.lots:
                    lot = self.lots[0]
                    take = min(q, lot["qty"])
                    lot["qty"] -= take
                    q -= take
                self.lots = [lot for lot in self.lots if lot["qty"] > 0]

        # 2. Record this batch's bar.
        bar = None
        for b in batch.get("bars", []):
            if b.get("symbol") == SYMBOL:
                bar = b
        if bar is None or state.warming_up:
            return []
        c = int(bar["c"])
        self.closes.append(c)
        if self.ema60 is None:
            self.ema60 = c
        else:
            self.ema60 = c * (2.0 / 61.0) + self.ema60 * (1.0 - 2.0 / 61.0)
        n = len(self.closes) - 1
        if n < WARM:
            return []

        # 3. Decide.
        pos = state.positions.get(SYMBOL)
        qty = pos.qty if pos is not None else 0
        orders = []
        up = c > self.ema60 and self.ret(60) > 0
        if qty == 0:
            if up and self.ret(15) > ENTRY_RET15:
                notional = min(CORE, state.cash)
                if notional >= MIN_NOTIONAL:
                    orders.append(self._buy(notional, "core"))
            elif self.ret(15) < -DIP:
                notional = min(SLICE, state.cash)
                if notional >= MIN_NOTIONAL:
                    orders.append(self._buy(notional, "scalp"))
            return orders

        dip_hit = self.ret(15) < -DIP
        if dip_hit and state.cash >= SLICE and value_of(qty, c) < MAXPOS:
            orders.append(self._buy(SLICE, "slice" if up else "scalp"))

        for lot in list(self.lots):
            if lot["kind"] in ("slice", "scalp"):
                stop = SL if lot["kind"] == "scalp" else None
                if c >= lot["price"] * (1 + TP) or (
                        stop is not None and c <= lot["price"] * (1 - stop)):
                    if value_of(lot["qty"], c) >= MIN_NOTIONAL:
                        orders.append(self._sell(lot["qty"], lot["id"]))
                        break
                    # lot below min notional: no sell queued, keep scanning
                    # the other lots instead of stopping at this one.

        if self.lots and self.lots[0]["kind"] == "core":
            core_lot = self.lots[0]
            if c < core_lot["price"] and self.ret(30) < -CORE_FADE:
                if value_of(core_lot["qty"], c) >= MIN_NOTIONAL:
                    orders.append(self._sell(core_lot["qty"], core_lot["id"]))

        peak = max(self.closes[-120:])
        core_px = self.lots[0]["price"] if self.lots else 0
        if c < peak * (1 - TRAIL) or (core_px and c < core_px * (1 - HARD)):
            # Flatten everything; a full exit replaces any partial sells
            # queued above (they never coincide with it on the dev window).
            return [self._sell_all(qty)] if qty > 0 else []
        return orders


def main():
    makefun_bars.run(Bot().on_batch)


if __name__ == "__main__":
    main()
