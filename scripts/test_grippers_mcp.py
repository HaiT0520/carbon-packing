#!/usr/bin/env python3
"""Run the documented MCP gripper sequence. No motor-control implementation."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import time

PROVIDER = Path.home() / 'Projects/lite_hackthon_repo/lite_ws/src/lite_mcp_server'
SETTINGS = json.loads((Path(__file__).resolve().parent.parent/'config/gripper/settings.json').read_text())
spec = importlib.util.spec_from_file_location('vendor_gripper_probe', PROVIDER/'scripts/verify_gripper_on_robot.py')
vendor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vendor)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--motion', action='store_true')
    parser.add_argument('--arm', choices=('both', 'left', 'right'), default='both')
    target = parser.add_mutually_exclusive_group()
    target.add_argument('--default-only', action='store_true', help='Return selected grippers to the configured default gap')
    target.add_argument('--open-only', action='store_true', help='Open selected grippers to the configured maximum gap')
    parser.add_argument('--url', default='http://127.0.0.1:8765/mcp')
    parser.add_argument('--output', type=Path, default=Path('output/prime-lite/mcp-gripper'))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    log = args.output / (time.strftime('%Y%m%d-%H%M%S')+'.jsonl')
    api = vendor.McpHttp(args.url, token=os.getenv('MCP_AUTH_TOKEN'), timeout=15)
    def call(name, payload=None, required=True):
        result=api.call(name,payload or {})
        with log.open('a') as f:
            f.write(json.dumps(dict(time=time.time(),tool=name,arguments=payload,result=result),ensure_ascii=False)+'\n')
        if required and result.get('ok') is False: raise RuntimeError(f'{name}: {result.get("reason")}')
        return result
    api.initialize()
    caps=call('capabilities')
    status=call('get_status')
    state=call('get_gripper_state',required=args.motion)
    print(json.dumps(dict(capabilities=caps,status=status,grippers=state),ensure_ascii=False),flush=True)
    if not args.motion:return
    # Documented status check before accepting a motion session.
    downstream=status.get('status',{}).get('downstream') or {}
    if downstream.get('state') not in ('STANDBY','RUNNING','DWELL','TRACKING'):
        raise RuntimeError('原厂运控未就绪，未发送动作')
    for side in ('left','right'):
        if state.get('grippers',{}).get(side,{}).get('opening_m') is None:
            raise RuntimeError('缺少真机夹爪反馈，未发送动作')
    try:
        call('arm',{'confirm':True})
        sides = ('left', 'right') if args.arm == 'both' else (args.arm,)
        gaps = (SETTINGS['max_gap_mm'],) if args.open_only else (SETTINGS['default_gap_mm'],) if args.default_only else (
            SETTINGS['default_gap_mm'], SETTINGS['max_gap_mm'], SETTINGS['default_gap_mm'])
        for side in sides:
            for gap_mm in gaps:
                opening = gap_mm / 2000.0
                call('set_gripper',{'arm':side,'opening_m':opening})
                deadline=time.monotonic()+120
                while True:
                    downstream=call('get_status')['status'].get('downstream') or {}
                    if downstream.get('state') in ('FAULT','ERROR','SUSPENDED'):
                        raise RuntimeError(f'原厂运控停止: {downstream}')
                    state=call('get_gripper_state')
                    command=(state.get('command') or {}).get(side) or {}
                    phase=command.get('phase')
                    if phase=='done':
                        measured=state['grippers'][side].get('opening_m')
                        print(side,'target gap mm',opening*2000,'measured gap mm',None if measured is None else measured*2000,flush=True)
                        break
                    # The user accepts about 5 mm total-gap accuracy. A vendor
                    # endpoint stop has already withdrawn the unfinished goal;
                    # acknowledge it and allow the next, reverse leg. Never
                    # suppress no-follow, contact, effort, or feedback failures.
                    if phase == 'aborted' and str(command.get('aborted','')).startswith('endpoint '):
                        gap = state['gap_m'][side] * 1000
                        if abs(gap-gap_mm) <= 5.0:
                            call('stop')
                            print(side, 'target gap mm', gap_mm, 'measured gap mm', gap,
                                  'vendor endpoint stop; accepted at user 5 mm accuracy', flush=True)
                            call('arm', {'confirm':True})
                            break
                    if phase in ('aborted','contact','stale_feedback','no_feedback'):
                        raise RuntimeError(f'{side}: {command}')
                    if time.monotonic()>deadline:
                        raise RuntimeError('原厂接口未报告完成')
                    time.sleep(.2)
    finally:
        call('stop')

if __name__=='__main__':
    main()
