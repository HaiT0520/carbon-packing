from frames import Gate
from pathlib import Path
from csv import DictReader
M=10**6
g=Gate()
rows=list(DictReader(open('../ready16/joint-times.csv')))
for r in rows:
 n,t,s=[int(r[k]) for k in ['monotonic_ns','host_ns','stamp_ns']]
 g.receive(n,t,s)
 if int(r['sequence']) in (216,217):assert not g.ready(n,t)
assert g.rejected==1 and g.ready(n,t)
for mode in ['startup','active']:
 q=Gate()
 q.receive(1,1,1);q.receive(10*M,10*M,10*M)
 if mode=='active':assert q.ready(10*M,10*M)
 q.check((10+(3000 if mode=='startup' else 200))*M)
 try:q.check((11+(3000 if mode=='startup' else 200))*M)
 except ValueError:pass
 else:raise AssertionError(mode)
print('Validated startup 3000ms, fresh data 200ms, active 200ms. Replayed',len(rows),'samples, excluded',g.rejected,'stale frame.')
