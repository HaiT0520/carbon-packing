#!/usr/bin/env python3
"""Summarize recorded vendor MCP responses; never connect to hardware."""
import json
from pathlib import Path
import sys

folder = Path(sys.argv[1])
source = max(folder.glob('*.jsonl'), key=lambda p: p.stat().st_mtime)
rows = [json.loads(line) for line in source.read_text().splitlines()]
goals = [i for i, row in enumerate(rows) if row['tool'] == 'set_gripper']
segments = []
for index, begin in enumerate(goals):
    goal = rows[begin]
    side = goal['arguments']['arm']
    end = goals[index + 1] if index + 1 < len(goals) else len(rows)
    samples = [r for r in rows[begin+1:end] if r['tool'] == 'get_gripper_state']
    terminal = next((r for r in samples if r['result']['command'][side]['phase'] in
                     ('done', 'aborted', 'contact', 'no_feedback', 'stale_feedback')), None)
    last = terminal or (samples[-1] if samples else None)
    command = last['result']['command'][side] if last else {}
    gap = last['result']['gap_m'][side]*1000 if last else None
    target_gap = goal['arguments']['opening_m']*2000
    endpoint_ok = command.get('phase')=='aborted' and str(command.get('aborted','')).startswith('endpoint ') and gap is not None and abs(gap-target_gap)<=5.0
    segments.append(dict(side=side, target_gap_mm=target_gap,
        phase=command.get('phase'), reason=command.get('aborted'),
        within_user_endpoint_accuracy=endpoint_ok, measured_gap_mm=gap,
        duration_s=round(last['time']-goal['time'], 3) if last else None))
settings = json.loads((Path(__file__).resolve().parent.parent/'config/gripper/settings.json').read_text())
expected = [settings['default_gap_mm'], settings['max_gap_mm'], settings['default_gap_mm']]
cycles = {side: [s['target_gap_mm'] for s in segments if s['side']==side] == expected and
          all(s['phase']=='done' or s['within_user_endpoint_accuracy'] for s in segments if s['side']==side)
          for side in {s['side'] for s in segments}}
result = dict(source_log=str(source), completed=bool(cycles) and all(cycles.values()),
    cycles_completed_by_side=cycles, all_goals_done=all(s['phase']=='done' for s in segments), segments=segments,
    duration_s=round(rows[-1]['time']-rows[0]['time'], 3))
(folder/'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
print(json.dumps(result, ensure_ascii=False))
