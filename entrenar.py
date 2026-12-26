"""Entrenamiento reproducible de un estimador de utilidad táctica. Solo NumPy."""
import os
os.environ["OPENBLAS_NUM_THREADS"]="1"
os.environ["MKL_NUM_THREADS"]="1"
import numpy as np
from pathlib import Path

def escenas(n,seed):
    rng=np.random.default_rng(seed)
    # Cuatro cartas por mano. Cada fila temporal incluye información de una acción.
    e=rng.integers(1,11,(n,1))
    p=rng.integers(0,5,(n,3,2))*(rng.random((n,3,2))<.38)
    contra=rng.integers(0,2,(n,1))
    debil=rng.integers(0,2,(n,1))
    rol=rng.integers(0,3,(n,4))
    cost=rng.integers(1,11,(n,4))
    x=np.zeros((n,4,3,9))
    x[:,:,:,0:2]=p[:,None]/4
    for i,v in enumerate([e/10,contra,debil,cost/10,rol==0,rol==1,rol==2]):
        x[:,:,:,i+2]=v[:,:,None]
    # Modelo simplificado de intercambios, sin partidas observadas.
    prev=p.sum(2)
    threat=prev[:,2:3]
    rising=np.maximum(0,threat-prev[:,1:2])
    residual=(prev[:,0:1]+2*prev[:,1:2])/3
    risk=np.minimum(6,threat+.25*rising+.15*residual)
    attack,defense,cycle=[rol==i for i in range(3)]
    # Se recompensa daño útil, presión neutralizada y reserva de elixir.
    damage=attack*(1.25*cost+1.7*contra+debil)+defense*.27*cost+cycle*1.45
    cover=defense*cost*1.4+cycle*.65*cost
    saved=np.minimum(risk,cover)
    reserve=np.maximum(0,3-(e-cost))
    y=(damage/(1+risk)+2.5*saved-.68*cost-
       reserve*(.58+.15*residual)+.9*(e>=9)+.8*cycle-1.15)
    # Segundo turno: coste de no poder responder tras recuperar un punto.
    # Se compara la reserva tras jugar con la reserva de esperar.
    prob=np.clip(.23+.09*rising+.05*residual,.18,.85)
    for required in (3,4,5):
        lost=((e+1>=required)&(e-cost+1<required))
        y-=prob*lost*(required/3)*np.exp(-saved/2)
    # Descontar daño por presión residual que seguiría sin respuesta.
    y+=.55*(np.minimum(threat,cover)-np.maximum(0,threat-cover)*cycle)
    valid=(cost<=e)&~(attack&(threat>0))
    old=valid&np.where(threat>0,True,np.where(contra>0,attack,(e>=6)&((e-cost>=2)|(e==10))))
    priority=np.where(threat>0,8*defense+4*cycle,8*attack+5*cycle)+np.where(cycle,-.2,.2)*cost
    return x.reshape(-1,3,9),y,valid,np.where(old,priority,-100)

rng=np.random.default_rng(13)
def init(a,b):
    return rng.normal(0,1/np.sqrt(a),(a,b))
# Convolución temporal 1x1 compartida, LSTM y cabeza de valor.
W=[init(9,16),np.zeros(16),init(32,64),np.zeros(64),init(16,1),np.zeros(1)]
def forward(x):
    z=np.tanh(x@W[0]+W[1])
    h=c=np.zeros((len(x),16))
    cache=[]
    for t in range(3):
        u=np.hstack((z[:,t],h))
        q=u@W[2]+W[3]
        i,f,o=np.split(1/(1+np.exp(-q[:,:48])),3,axis=1)
        g=np.tanh(q[:,48:])
        cache.append((u,c,i,f,o,g))
        c=f*c+i*g
        h=o*np.tanh(c)
    return h@W[4]+W[5],(cache,h,z)
def grad(x,y):
    out,(cache,h,z)=forward(x)
    delta=(out-y)/len(y)
    d=[np.zeros_like(w) for w in W]
    d[4]=h.T@delta
    d[5]=delta.sum(0)
    dh=delta@W[4].T
    dc=0
    for t in reversed(range(3)):
        u,c,i,f,o,g=cache[t]
        a=np.tanh(c*f+i*g)
        dc=dc+dh*o*(1-a*a)
        dq=np.hstack((dc*g*i*(1-i),dc*c*f*(1-f),dh*a*o*(1-o),dc*i*(1-g*g)))
        dc=dc*f
        d[2]+=u.T@dq
        d[3]+=dq.sum(0)
        du=dq@W[2].T
        dh=du[:,16:]
        dz=du[:,:16]*(1-z[:,t]**2)
        d[0]+=x[:,t].T@dz
        d[1]+=dz.sum(0)
    return d

if __name__=="__main__":
    x,y,valid,_=escenas(140000,359)
    x=x[valid.ravel()]
    y=y[valid,None]/5
    m=[np.zeros_like(w) for w in W]
    v=[a.copy() for a in m]
    for k in range(1,8001):
        ids=rng.integers(len(x),size=256)
        for j,d in enumerate(grad(x[ids],y[ids])):
            m[j]=.9*m[j]+.1*d
            v[j]=.999*v[j]+.001*d*d
            W[j]-=(.005 if k<6000 else .001)*m[j]/(np.sqrt(v[j])+1e-8)
    X,Y,V,old=escenas(20000,3571)
    pred=np.concatenate([forward(a)[0] for a in np.array_split(X,40)]).reshape(Y.shape)*5
    import subprocess
    raw=subprocess.check_output(['git','show','14a49d8:Pesos.cs']).decode()
    params=np.fromstring(raw.split('pesos={')[1].split('}')[0],sep=',')
    new=W
    W=[]
    for w in new:
        W.append(params[:w.size].reshape(w.shape))
        params=params[w.size:]
    previo=np.concatenate([forward(a)[0] for a in np.array_split(X,40)]).reshape(Y.shape)*5
    W=new
    def evalua(scores):
        idx=np.column_stack((np.zeros(len(Y)),scores)).argmax(1)
        return np.column_stack((np.zeros(len(Y)),Y))[np.arange(len(Y)),idx]
    for name,score in [('Reglas 3.2 con reconocimiento perfecto',old),('Red 3.4',np.where(V,previo,-100)),('Red 3.5',np.where(V,pred,-100)),('Máximo teórico',np.where(V,Y,-100))]:
        print(name,round(evalua(score).mean(),4))
    print('Entrenamiento:',len(x),'acciones válidas. Prueba: 20000 manos sintéticas.')
    assert evalua(np.where(V,pred,-100)).mean()>evalua(np.where(V,previo,-100)).mean()
    params=','.join(format(float(a),'.12g') for w in W for a in w.ravel())
    Path('Pesos.cs').write_text('public partial class Red {static readonly double[] pesos={'+params+'};}\n')
    Path('paridad.txt').write_text('\n'.join(' '.join(map(str,[*a.ravel(),b])) for a,b in zip(X[:64],pred.ravel())))
