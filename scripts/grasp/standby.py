"""Check initial MCP joint feedback before the vendor Move enable. Reads only."""
import math
import time

FIRST_FRAME = 'No joint state received yet; check the joint_states topic and QoS.'


def wait_feedback(api, check, names, max_age, *, clock=time.monotonic, sleep=time.sleep):
    names = set(names)
    if len(names) != 16 or not math.isfinite(max_age) or max_age <= 0:
        raise ValueError('Invalid feedback profile')
    previous = api.timeout
    end = clock() + 2.
    stamp = None
    try:
        while True:
            check()
            remaining = end - clock()
            if remaining <= 0:
                raise TimeoutError('MCP joint feedback did not start in standby')
            api.timeout = min(previous, remaining)
            result = api.call('get_joint_state', {})
            check()
            if clock() >= end:
                raise TimeoutError('MCP joint feedback timeout')
            if result.get('ok') is False and result.get('reason') == FIRST_FRAME and stamp is None:
                sleep(.05)
                continue
            if result.get('ok') is not True:
                raise ValueError('MCP joint feedback rejected: ' + str(result.get('reason')))
            q = result['joints']
            t = result['stamp_s']
            age = result['age_s']
            if (not math.isfinite(t) or t <= 0 or not 0 <= age <= max_age
                    or set(q) != names or not all(math.isfinite(q[n]['position']) for n in names)):
                raise ValueError('Invalid, missing or stale joint feedback')
            if stamp is not None:
                if t < stamp:
                    raise ValueError('Joint clock went backwards')
                if t > stamp:
                    return t
            stamp = t
            sleep(.035)
    finally:
        api.timeout = previous
