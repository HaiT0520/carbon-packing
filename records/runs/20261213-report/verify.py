"""Offline validation. Only reads bundled files."""
import csv,json,hashlib
from pathlib import Path
root=Path(__file__).resolve().parent
def check(ok,description):
 if not ok:raise ValueError(description)
def load(f):return json.loads(f.read_text())
manifest=(root/'SHA256SUMS').read_text().splitlines()
for line in manifest:
 digest,name=line.split('  ',1)
 f=(root/name).resolve()
 check(root in f.parents and hashlib.sha256(f.read_bytes()).hexdigest()==digest,name)
print('Verified',len(manifest),'file hashes')
for k in ['ready16','supported','queue32']:
 d=root/k
 a=load(d/'analysis.json')
 m=load(d/'inspection.json')['axes']
 check(len(m)==16 and all(x['fault']==[0,0] for x in m.values()),'inspection')
 raw=list(csv.DictReader((d/'joint-times.csv').open()))
 gap=max(int(b['monotonic_ns'])-int(a['monotonic_ns']) for a,b in zip(raw,raw[1:]))
 check(round(gap/1e6,3)==a['joints']['arrival']['max_gap_ms'],'timing')
 end=load(d/'silent-after.json')
 events=(d/'events.txt').read_text()
 check(events.count('运行期已失能电机（8 台）')==2 and events.count("Successful 'shutdown' of hardware")==2,'shutdown')
 check(a['audit']['shutdown_evidence_complete'] and end[0]==end[1] and {'can1','can2'}<=set(end[0]),'bus')
 print(k,'frames',len(raw),'max gap ms',round(gap/1e6,3),'CAN write warnings',events.count('CAN write()'),'shutdown verified')
v=load(root/'demo/gripper.json')['segments']
check(len(v)==6 and sum(x['phase']=='aborted' for x in v)==5,'gripper')
print('Max gap error mm',round(max(abs(x['target_gap_mm']-x['measured_gap_mm']) for x in v),2))

before=load(root/'queue32/q-before.json')
after=load(root/'queue32/q-closed.json')
for name in ('can2','can1'):
 check(after[name]['drops']==before[name]['drops'] and after[name]['packets']-before[name]['packets']==29890,name)
check(after['can2']['txqlen']==32 and before['can2']['txqlen']==10,'left queue')
print('Queue check passed')

final=load(root/'queue32/q-applied.json')
check(final['can2']['txqlen']==32 and final['can1']['txqlen']==10 and all(final[b]['state']=='DOWN' for b in ('can2','can1')),'final snapshot')
