import entrenar as net
from pathlib import Path
import numpy as np
weights=net.W
raw=Path('pesos43.txt').read_text()
params=np.fromstring(raw.split('pesos={')[1].split('}')[0],sep=',')
for w in weights:
    w[:]=params[:w.size].reshape(w.shape)
    params=params[w.size:]
assert not params.size
def metric(seed,n):
    x,y,valid,_=net.escenas(n,seed)
    pred=np.concatenate([net.forward(a)[0] for a in np.array_split(x,80)]).reshape(y.shape)*5
    actions=np.column_stack((np.zeros(n),np.where(valid,pred,-100))).argmax(1)
    score=np.column_stack((np.zeros(n),y))[np.arange(n),actions]
    return score.mean(),np.mean((pred[valid]-y[valid])**2)
base=[a.copy() for a in weights]
print('Red 4.3, validación (utilidad, ECM)',*metric(8821,10000))
m=[np.zeros_like(w) for w in weights]
v=[a.copy() for a in m]
best=None
k=count=0
rng=np.random.default_rng(4409)
for chunk in range(30):
    x,y,valid,_=net.escenas(20000,5100+chunk)
    x=x[valid.ravel()]
    y=y[valid,None]/5
    count+=len(x)
    for ids in np.array_split(rng.permutation(len(x)),len(x)//256):
        k+=1
        for j,d in enumerate(net.grad(x[ids],y[ids])):
            m[j]=.9*m[j]+.1*d
            v[j]=.999*v[j]+.001*d*d
            weights[j]-=(.0012 if chunk<18 else .0004)*m[j]/(np.sqrt(v[j])+1e-8)
    if count>800000 and chunk%2==1:
        score,error=metric(8821,10000)
        print(count,'acciones válidas, validación',score,error)
        if best is None or score>best[0]:best=(score,count,[w.copy() for w in weights])
_,used,chosen=best
print('Acciones de entrenamiento seleccionadas',used)
net.W=base
a=metric(8822,40000)
net.W=chosen
b=metric(8822,40000)
print('Prueba 40000 manos sintéticas, utilidad y error cuadrático medio')
print('4.3',*a)
print('4.4',*b)
assert b[0]>=a[0] and b[1]<a[1]
values=','.join(format(float(a),'.12g') for w in chosen for a in w.ravel())
Path('Pesos.cs').write_text('public partial class Red {static readonly double[] pesos={'+values+'};}\n')
x=net.escenas(16,9000)[0]
Path('paridad.txt').write_text('\n'.join(' '.join(map(str,[*a.ravel(),b])) for a,b in zip(x,net.forward(x)[0].ravel()*5)))
