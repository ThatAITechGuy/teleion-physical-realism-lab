"""How much does a jump change with frame rate? Compares common update orders with the exact answer."""
def peak(hz, order, v0=9.4, g=25.5):
    dt, y, v, top = 1 / hz, 0.0, v0, 0.0
    while True:
        if order == "position first": y += v * dt; v -= g * dt
        elif order == "velocity first": v -= g * dt; y += v * dt
        else: y += (v - g * dt / 2) * dt; v -= g * dt      # average of old and new velocity
        top = max(top, y)
        if y < 0: return top

exact = 9.4 ** 2 / (2 * 25.5)
spread = {}
print(f"exact peak {exact:.4f}")
for order in ("position first", "velocity first", "average"):
    p = {hz: peak(hz, order) for hz in (30, 60, 144)}
    spread[order] = (max(p.values()) - min(p.values())) / exact
    print(f"{order:15}", *(f"{hz} Hz {v:.4f}" for hz, v in p.items()), f"spread {spread[order]:.1%}")
assert spread["position first"] > .05 and spread["average"] < .005
