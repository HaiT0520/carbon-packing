"""Prime Lite session-scoped CPU affinity. No ROS commands or actuator access."""
from contextlib import contextmanager
from pathlib import Path
import json
import os
import subprocess
import sys
import time

SKILL = Path.home()/'Projects/lite_hackthon_repo/lite_ws/.dsh/skills/lite-grasp'
STAGES = {'hardware':'control','move':'control','mcp':'motion','ready':'flow'}


def layout():
    tool=SKILL/'lite_grasp_agent/cpu_layout.py'
    data=json.loads(subprocess.check_output([sys.executable,str(tool)],timeout=5))
    if data['shield']=='real':
        raise RuntimeError('This session overlay supports the taskset layout on this workstation only')
    for role in ('control','motion','camera','flow'):
        if not cpus(data[role]) <= os.sched_getaffinity(0):
            raise ValueError('Unavailable CPU for '+role)
    return data


def cpus(value):
    # cpu_layout.detect emits comma-separated, expanded integer CPU IDs.
    return {int(c) for c in value.split(',')}


def prefix(data,stage):
    return ['/usr/bin/taskset','-c',data[STAGES[stage]]]


def verify(data):
    result={}
    for stage in STAGES:
        raw=subprocess.check_output(prefix(data,stage)+[sys.executable,'-c',
            'import os;print(sorted(os.sched_getaffinity(0)))'],timeout=4)
        result[stage]=json.loads(raw)
        if set(result[stage]) != cpus(data[STAGES[stage]]):
            raise RuntimeError(stage+' CPU assignment failed')
    return result


def thread_masks(pid):
    masks={}
    for entry in (Path('/proc')/str(pid)/'task').iterdir():
        try:
            masks[int(entry.name)]=sorted(os.sched_getaffinity(int(entry.name)))
        except ProcessLookupError:
            pass
    return masks


@contextmanager
def scoped_camera(pid, data, record):
    """Only the project's running camera service. Restore thread masks on exit."""
    root=Path('/proc')/str(pid)
    args=(root/'cmdline').read_bytes().decode().split('\0')
    monitor=Path(__file__).resolve().parents[1]/'camera_monitor.py'
    if args[1:5] != [str(monitor),'serve','--port','8770'] or root.stat().st_uid!=os.getuid():
        raise ValueError('Unexpected camera owner')
    birth=(root/'stat').read_text().split(') ')[-1].split()[19]
    before=thread_masks(pid)
    masks=cpus(data['camera'])
    if pid not in before:
        raise RuntimeError('Missing camera owner')
    summary=dict(pid=pid,before=before)
    try:
        for tid in before:
            if (root/'task'/str(tid)).exists():
                try: os.sched_setaffinity(tid,masks)
                except ProcessLookupError: pass
        summary['during']=thread_masks(pid)
        if any(set(v)!=masks for v in summary['during'].values()):
            raise RuntimeError('Camera CPU assignment failed')
        record.write_text(json.dumps(summary))
        yield
    finally:
        if root.exists() and (root/'stat').read_text().split(') ')[-1].split()[19]==birth:
            for tid,current in thread_masks(pid).items():
                if set(current)==masks:
                    try: os.sched_setaffinity(tid,before.get(tid,before[pid]))
                    except ProcessLookupError: pass
            summary['after']=thread_masks(pid)
        record.write_text(json.dumps(summary))


def processes(jobs):
    """Snapshot only descendants of this owned launch, no ROS graph calls."""
    result=[]
    for stage,job in jobs.items():
        stack=[job.pid]
        seen=set()
        while stack:
            pid=stack.pop()
            if pid in seen:continue
            seen.add(pid)
            path=Path('/proc')/str(pid)
            try:
                tasks=thread_masks(pid)
                result.append(dict(stage=stage,pid=pid,name=(path/'comm').read_text().strip(),
                                   masks=sorted(set(tuple(m) for m in tasks.values())),threads=len(tasks)))
                for tid in tasks:
                    try:stack.extend(map(int,(path/'task'/str(tid)/'children').read_text().split()))
                    except OSError:pass
            except OSError:pass
    return dict(time=time.time(),flow=sorted(os.sched_getaffinity(0)),jobs=result)
