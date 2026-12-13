"""Read-only Linux inventory. Never starts ROS, opens CAN/cameras, or sends signals."""
import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import time

def counters():
    return {p.parent.parent.name: int(p.read_text()) for p in
            Path('/sys/class/net').glob('can[01]/statistics/tx_packets')}

def lines(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.splitlines()

def scan():
    tx = counters()
    names = re.compile(r'prime[_-]lite|lite_hackthon_repo|ros2[- /_]|/opt/ros/|gripper_node|ros2_control|'
                       r'lite_move_|lite_bridge|lite_bringup|lite_driver|camera_monitor|/grasp/|candump|'
                       r'prime.lite.vr|robot_eyes|move_group|robot_state_pub|rviz2|console\.grip_worker', re.I)
    processes, video = [], []
    parent = os.getppid()
    for p in Path('/proc').glob('[0-9]*'):
        if int(p.name) in (os.getpid(), parent):
            continue
        try:
            args = (p/'cmdline').read_bytes().replace(b'\0', b' ').decode(errors='replace')
            comm = (p/'comm').read_text().strip()
            if args and comm not in ('tee','cat','tail','head','less','grep','rg','ls') and names.search(args+' '+comm):
                processes.append(dict(pid=int(p.name),name=comm))
            if p.stat().st_uid == os.getuid():
                for fd in (p/'fd').iterdir():
                    try:
                        dev = os.readlink(fd)
                        if dev.startswith('/dev/video'):
                            video.append(dict(pid=int(p.name),device=dev))
                    except OSError:
                        pass
        except OSError:
            pass
    ports = [l.split()[3] for l in lines(['ss','-Hlnt'])
             if l.split()[3].endswith((':8765',':8770',':11529'))]
    locks = [l for l in lines(['lslocks','-rn','-o','PID,PATH'])
             if l.endswith(('/vendor.lock','/capture.lock','/prime-lite-console.lock'))]
    can = Path('/proc/net/can/stats')
    match = re.search(r'(\d+) current receive list entries', can.read_text()) if can.exists() else None
    time.sleep(1)
    out = counters()
    return dict(time=datetime.datetime.now().astimezone().isoformat(),processes=processes,
                camera_handles=video,listening=ports,locks=locks,
                can_rx_registrations=int(match[1]) if match else None,tx_before=tx,tx_after=out,
                both_tx_unchanged=set(tx)=={'can0','can1'} and tx==out,execution_allowed=False)

if __name__=='__main__':
    print(json.dumps(scan(),ensure_ascii=False,indent=2))
