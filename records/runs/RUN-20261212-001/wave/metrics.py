import numpy as np,sys,glob
for folder in sys.argv[1:]:
 a=np.loadtxt(folder+'/trace.csv',delimiter=',')
 b=np.loadtxt(folder+'/can.csv',delimiter=',')
 print(folder,len(a),'frame interval max',np.diff(a[:,0]).max().round(3))
 for i in range(16):
  id=11+i//8*10+i%8
  rows=b[b[:,1]==id]
  coeff=1000 if id in (18,28) else 180/np.pi
  q=a[:,17+i]
  print(id, np.round(np.array([(q-q[0]).min()*coeff,(q-q[0]).max()*coeff,abs(q-a[:,1+i]).max()*coeff,(q[-1]-q[0])*coeff,abs(rows[:,3]).max(),rows[:,4].max(),rows[:,6].max()]),3))
