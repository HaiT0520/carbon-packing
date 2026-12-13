"""All hardware substitutes live exclusively in tests. These numbers are NOT site settings."""


from types import SimpleNamespace as NS
import pytest
from console.model import NAMES, ARMS
from console.motion import simulated_start
from console.bridge import joint_values



def js(names=ARMS, t=1):
    return NS(
        header=NS(stamp=NS(sec=int(t), nanosec=round((t - int(t)) * 1e9))),
        name=list(names),
        position=[simulated_start()[n] for n in names],
        velocity=[0.0] * len(names),
        effort=[],
    )

@pytest.mark.parametrize("names", [ARMS, NAMES])
def test_name_order(names):
    m = js(names[::-1])
    m.velocity = []
    q, diag, _ = joint_values(m, 10**9, 0, 0.1)
    assert q == {n: simulated_start()[n] for n in names}
    assert all(not d for d in diag.values())


@pytest.mark.parametrize(
    "cause", ["duplicate", "missing", "length", "nan", "veclen", "stale", "future", "repeated"]
)
def test_bad_frames(cause):
    m = js()
    now, last = 10**9, 0
    if cause == "duplicate":
        m.name[2] = m.name[3]
    if cause == "missing":
        m.name[0] = "unknown"
    if cause == "length":
        m.position.pop()
    if cause == "nan":
        m.velocity[0] = float("nan")
    if cause == "veclen":
        m.effort = [3]
    if cause == "stale":
        now += 10**9
    if cause == "future":
        now -= 1
    if cause == "repeated":
        last = now
    with pytest.raises(ValueError):
        joint_values(m, now, last, 0.1)

