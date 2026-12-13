"""Read one Prime Lite session's existing logs. Never talks to a device."""
import argparse
import csv
import json
import re
from pathlib import Path


def audit(directory, samples=None):
    text = (directory/'hardware.log').read_text(errors='replace')
    stopfile = directory/'stop.log'
    stop = stopfile.read_text(errors='replace') if stopfile.exists() else ''
    faults = []
    for hit in re.finditer(r"关节\s*'([^']+)'[^\n]*?can_id=(\d+)[^\n]*?fault_bits=(0x[\da-fA-F]+)\s*\[([^\]]*)\](?:，温度=([\d.]+)°C)?",text):
        if int(hit[3],16):
            faults.append(dict(joint=hit[1],motor=int(hit[2]),bits=hit[3],driver_labels=hit[4],
                               temperature_C=float(hit[5]) if hit[5] else None))
    axes={}
    if samples:
        with samples.open() as f:
            for row in csv.DictReader(f):
                key=int(row['id'])
                timestamp=float(row['time'])
                t=float(row['temp_C'])
                flags=int(row['fault_bits'],0)
                item=axes.setdefault(key,dict(frames=0,first_s=timestamp,last_s=timestamp,
                                              min_C=t,max_C=t,fault_frames=0,bits_or=0))
                item['frames']+=1
                item['last_s']=timestamp
                item['min_C']=min(t,item['min_C'])
                item['max_C']=max(t,item['max_C'])
                item['fault_frames']+=int(bool(flags))
                item['bits_or'] |= flags
        for item in axes.values():
            item['duration_s']=round(item['last_s']-item['first_s'],3)
    receipts=text.count('运行期已失能电机（8 台）')
    shutdown=all(f"Successful 'shutdown' of hardware 'Lite{s}Arm'" in text for s in ('Left','Right'))
    quiet=all(f'can{bus} 总线已静默' in stop for bus in [0,1])
    flag=bool(faults or '[MOTOR_FAULT]' in text or any(a['bits_or'] for a in axes.values()))
    return dict(source=str(directory),execution_allowed=False,driver_faults=faults,
                motor_fault_seen=flag,bridge_fault='[MOTOR_FAULT]' in text,
                move_log_present=(directory/'move.log').exists(),mcp_log_present=(directory/'mcp.log').exists(),
                disable_receipts_8=receipts,hardware_shutdown_both=shutdown,both_buses_quiet=quiet,
                shutdown_evidence_complete=receipts==2 and shutdown and quiet,
                passive=axes,all_16_sampled=set(axes)==set(range(11,19))|set(range(21,29)))
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    parser.add_argument('--passive',type=Path)
    args=parser.parse_args()
    print(json.dumps(audit(args.directory,args.passive),ensure_ascii=False,indent=2))
