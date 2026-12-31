"""How much does a jump change with frame rate? Compares common update orders with the exact answer.

Launch speed 9.4, gravity 25.5, exact peak 1.7325:
  position first  30 Hz 1.8900  60 Hz 1.8112  144 Hz 1.7652  spread 7.2%
  velocity first  30 Hz 1.5767  60 Hz 1.6546  144 Hz 1.7000  spread 7.1%
  average of old and new velocity: 1.7325 at all three rates
Scaling by elapsed time is not enough. Use the average, or step physics at a fixed interval.
"""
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
