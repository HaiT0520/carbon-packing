"""Offline timing correlation. Only reads records from one completed session."""
import argparse
import csv
import json
from pathlib import Path
import re


def timing(rows, key, unit=1e6):
    gaps=[(b[key]-a[key])/unit for a,b in zip(rows,rows[1:])]
    return dict(samples=len(rows),max_gap_ms=round(max(gaps),3) if gaps else None,
                backwards=sum(g<0 for g in gaps))


def joint_window(rows):
    positive=[r for r in rows if r['stamp_ns']>0]
    result=dict(arrival=timing(rows,'monotonic_ns'),source=timing(positive,'stamp_ns'),
                inconsistent_arrays=sum(r['positions']!=r['names'] for r in rows),
                zero_stamps=len(rows)-len(positive))
    for k in ('dds_send_ns','dds_receive_ns'):
        valid=[r for r in rows if r.get(k,0)>0]
        if valid:
            result[k]=timing(valid,k)
    return result


def delivery_breakdown(row):
    """Same-host timestamps only. Missing or reversed clocks cannot locate delays."""
    keys=('stamp_ns','dds_send_ns','dds_receive_ns','host_ns')
    times=[row.get(k,0) for k in keys]
    if min(times)<=0 or times!=sorted(times):
        return None
    return dict(zip(('header_to_dds_ms','dds_to_reader_ms','reader_to_callback_ms'),
                    [round((b-a)/1e6,3) for a,b in zip(times,times[1:])]))


def stalls(rows,timeout_ms):
    """Describe gaps exceeding the recorded Move state timeout. No control effects."""
    events=[]
    for i in range(1,len(rows)):
        a,b=rows[i-1:i+1]
        gap=(b['monotonic_ns']-a['monotonic_ns'])/1e6
        if gap<=timeout_ms:
            continue
        event=dict(host_ns=b['host_ns'],gap_ms=round(gap,3),samples=[])
        for j in range(i,min(len(rows),i+2)):
            p,q=rows[j-1:j+1]
            valid=min(p['stamp_ns'],q['stamp_ns'])>0
            seq=min(q.get('sequence',0),p.get('sequence',0))>0
            event['samples'].append(dict(
                age_ms=round((q['host_ns']-q['stamp_ns'])/1e6,3) if valid else None,
                stamp_delta_ms=round((q['stamp_ns']-p['stamp_ns'])/1e6,3) if valid else None,
                sequence_delta=q['sequence']-p['sequence'] if seq else None,
                delivery=delivery_breakdown(q)))
        events.append(event)
    return events


def publisher_review(path):
    if not path.exists():
        return None
    rows=[json.loads(line) for line in path.read_text().splitlines()]
    valid=[r for r in rows if 'publishers' in r]
    changes=[]
    previous=None
    for row in valid:
        ids=sorted(p['gid'] for p in row['publishers'])
        if ids!=previous:
            changes.append(row)
            previous=ids
    return dict(snapshots=len(valid),errors=len(rows)-len(valid),changes=changes,
                peak_discovered=max((len(r['publishers']) for r in valid),default=None))


def gap_context(rows,reference_ns):
    """Show the largest delivery gap and its next sample, including recovery.

    After a delayed old message the stamp jump can fall just after first FAULT.
    Compare stamps to host times only for nodes on the same wall clock.
    """
    eligible=[i for i in range(1,len(rows)) if rows[i]['host_ns']<=reference_ns]
    if not eligible:
        return None
    i=max(eligible,key=lambda i:rows[i]['monotonic_ns']-rows[i-1]['monotonic_ns'])
    def ms(ns):
        return round(ns/1e6,3)
    result=[]
    for j in range(i,min(i+2,len(rows))):
        a,b=rows[j-1],rows[j]
        valid=min(a['stamp_ns'],b['stamp_ns'])>0
        result.append(dict(relative_ms=ms(b['host_ns']-reference_ns),
                           arrival_gap_ms=ms(b['monotonic_ns']-a['monotonic_ns']),
                           stamp_gap_ms=ms(b['stamp_ns']-a['stamp_ns']) if valid else None,
                           stamp_age_ms=ms(b['host_ns']-b['stamp_ns']) if valid else None))
    return result


def inspect(folder, configured_timeout_ms=None):
    status=[json.loads(l) for l in (folder/'move-status.jsonl').read_text().splitlines()]
    first=next((i for i,row in enumerate(status) if row['state']=='FAULT'),None)
    out=dict(execution_allowed=False,first_fault=None,joint_times=None,can={},move_log={})
    out['joint_publishers']=publisher_review(folder/'joint-publishers.jsonl')
    if first is not None:
        row=status[first]
        out['first_fault']=dict(detail=row['detail'],host_ns=row['host_ns'],
                                prior_state=status[first-1]['state'] if first else None)
        status=status[:first+1]
    if not status:
        return out
    out['move_status']=timing(status,'monotonic_ns')
    out['states']=list(dict.fromkeys(v['state'] for v in status))
    out['stamp_gap']=timing(status,'stamp_ns')
    start,end=status[0]['host_ns'],status[-1]['host_ns']
    log=folder/'joint-times.csv'
    if log.exists():
        with log.open() as f:
            all_rows=[{k:int(v) for k,v in r.items()} for r in csv.DictReader(f)]
        samples=[r for r in all_rows if start<=r['host_ns']<=end]
        out['joint_times']=joint_window(samples)
        out['joint_full_trace']=joint_window(all_rows)
        config=folder/'move.log'
        match=re.search(r'/joint_states 年龄 .*?阈值 ([\d.]+) ms',
                        config.read_text(errors='replace')) if config.exists() else None
        if match or configured_timeout_ms is not None:
            out['state_timeout_ms']=float(match.group(1)) if match else configured_timeout_ms
            out['timeout_source']='move.log' if match else 'supplied_config'
            out['joint_stalls']=stalls(all_rows,out['state_timeout_ms'])
        if first is not None:
            following=[r for r in all_rows if r['host_ns']>end]
            out['joint_gap_around_fault']=gap_context(samples+following[:1],end)
            out['joint_after_fault']=joint_window(following)
    can=folder/'passive.csv'
    if can.exists():
        groups={k:[] for k in [*range(11,19),*range(21,29)]}
        with can.open() as fp:
            for row in csv.DictReader(fp):
                host=float(row['time'])
                axis=int(row['id'])
                if start/1e9<=host<=end/1e9 and axis in groups:
                    groups[axis].append(dict(time=host,bits=int(row['fault_bits'])))
        out['can']={k:timing(r,'time',.001)|dict(flagged=sum(bool(j['bits']) for j in r))
                    for k,r in groups.items()}
    log=folder/'move.log'
    if log.exists():
        s=log.read_text(errors='replace')
        for key,pattern in [
            ('joint_max_age_ms',r'/joint_states 年龄 当前 [\d.]+ ms、最大 ([\d.]+) ms'),
            ('tick_max_ms',r'状态 tick 诊断[^\n；]*最大 ([\d.]+) ms'),
            ('bridge_warning_age_ms',r'桥状态回读单次失活（age=([\d.]+) ms')]:
            out['move_log'][key]=max(map(float,re.findall(pattern,s)),default=None)
    return out


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--configured-timeout-ms',type=float,
                        help='Only for log review when Move did not print the configured timeout')
    args=parser.parse_args()
    print(json.dumps(inspect(args.folder,args.configured_timeout_ms),indent=2,ensure_ascii=False))
