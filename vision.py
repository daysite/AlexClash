"""python vision.py directorio_app (catálogo, iconos y plantillas del paquete aportado)."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
from pathlib import Path
import re,sys,json,struct
from PIL import Image
import numpy as np

root=Path(sys.argv[1])
rng=np.random.default_rng(3591)
clean=lambda s:re.sub('[^a-z0-9]','',s.lower())
names=json.loads((root/'icebow/data/cr_cards.json').read_text())
cards=json.loads(next(root.rglob('live_card_catalog.json')).read_text())['cards']
catalog={clean(names.get(str(c['card_id']),c['display_name'])):c for c in cards}
samples=[]
labels=[]
def normalize(a):
    a=a-a.mean(axis=-1,keepdims=True)
    return a/np.maximum(1,np.linalg.norm(a,axis=-1,keepdims=True))
for path in sorted((root/'tools/assets/cards').glob('*.png')):
    slug=re.sub('-(ev1|hero)$','',path.stem)
    c=catalog.get(clean(slug))
    if not c or not c['elixir'] or not 1<=c['elixir']<=10 or slug=='mirror':continue
    im=np.asarray(Image.open(path).convert('RGB').resize((150,180)),float)
    role='Defensa'
    if slug in 'hog-rider royal-giant giant golem balloon ram-rider battle-ram skeleton-barrel wall-breakers lava-hound electro-giant elixir-golem goblin-giant royal-hogs goblin-barrel miner graveyard goblin-drill'.split():role='Ataque'
    elif c['elixir']<=2:role='Ciclo'
    target='spell' if c['type']=='spell' else c['type']
    labels.append((slug,str(c['elixir']),role,target))
    # Ventana central de 100 x 112 en el espacio 900 x 1600
    n=240
    sx=rng.uniform(.89,1.14,(n,1,1))
    x=(75+(np.arange(10)[None,None,:]-4.5)*10*sx+rng.uniform(-7,7,(n,1,1))).astype(int)
    y=(90+(np.arange(10)[None,:,None]-4.5)*11*sx+rng.uniform(-12,12,(n,1,1))).astype(int)
    a=im[y,x]*rng.uniform(.68,1.15,(n,1,1,1))+rng.normal(0,8,(n,10,10,3))
    samples.append(normalize(a.clip(0,255).reshape(n,-1)))
X=np.array(samples)
A=X[:,:200].reshape(-1,300)
B=np.repeat(np.eye(len(X)),200,axis=0)
W=np.linalg.solve(A.T@A+.15*np.eye(300),A.T@B).T
centers=normalize(X[:,:200].mean(axis=1))
# Cuatro prototipos por variante para cambios de escala y encuadre.
proto=X[:,:4].copy()
for _ in range(8):
    assigned=(X[:,:200]@proto.transpose(0,2,1)).argmax(2)
    proto=normalize(np.eye(4)[assigned].transpose(0,2,1)@X[:,:200])
def similarity(x):
    return (x@proto.reshape(-1,300).T).reshape(len(x),len(labels),4).max(2)
groups={m:[i for i,l in enumerate(labels) if l==m] for m in labels}
def evaluate(x):
    sim=similarity(x)
    score=x@W.T+.8*sim
    for row in score:
        best=row.argmax()
        for k in groups[labels[best]]:
            if k!=best: row[k]=-100
    idx=score.argmax(1)
    top=np.sort(score,axis=1)
    good=(top[:,-1]>.35)&(top[:,-1]-top[:,-2]>.052)&(sim[np.arange(len(x)),idx]>.48)
    return idx,good
idx,ok=evaluate(X[:,200:].reshape(-1,300))
truth=np.repeat(np.arange(len(X)),40)
print(len(labels),'variantes, entrenamiento',len(A),'prueba',len(idx),'aceptadas',ok.sum(),'aciertos aceptados',sum(bool(v) and labels[i]==labels[t] for i,t,v in zip(idx,truth,ok)))
print('Falsos positivos en ruido aleatorio:',evaluate(normalize(rng.normal(size=(2000,300))))[1].sum(),'/ 2000')
nav=next(root.glob('**/L70/ladder_nav/templates'))
with open('vision.bin','wb') as f:
    f.write(struct.pack('<i',len(labels)))
    for meta,w,center in zip(labels,W,centers):
        name='|'.join(meta).encode()
        f.write(bytes([len(name)])+name+w.astype('<f4').tobytes()+center.astype('<f4').tobytes())
    f.write(proto.astype('<f4').tobytes())
    for name in ['battle','battle_es','results_ok','play_again','winner','another_device','conn_lost','gem_price','gem_price_10','cu_title']:
        f.write(Image.open(nav/(name+'.png')).convert('RGB').resize((24,10)).tobytes())
with open('/tmp/vision-test','wb') as f:
    f.write(X[:,200:].astype('<f4').tobytes())
    f.write(np.where(ok,idx,-1).astype('<i4').tobytes())

# Comparación de las dos versiones en las mismas muestras reservadas.
import subprocess
old=subprocess.check_output(['git','show','14a49d8:vision.bin'])
import io
stream=io.BytesIO(old)
assert struct.unpack('<i',stream.read(4))[0]==len(labels)
weights=[]
for label in labels:
    assert stream.read(stream.read(1)[0]).decode()=='|'.join(label)
    weights.append(np.frombuffer(stream.read(2400),dtype='<f4').reshape(2,300))
w,c=np.array(weights).transpose(1,0,2)
test=X[:,200:].reshape(-1,300)
scores=test@w.T+.55*(test@c.T)
for row in scores:
    best=row.argmax()
    for k in groups[labels[best]]:
        if k!=best: row[k]=-100
ix=scores.argmax(1)
top=np.sort(scores,axis=1)
accepted=(top[:,-1]>.35)&(top[:,-1]-top[:,-2]>.052)&((test*c[ix]).sum(1)>.39)
print('3.4 mismas muestras:',accepted.sum(),'aceptadas,',sum(bool(v) and labels[i]==labels[t] for i,t,v in zip(ix,truth,accepted)),'correctas')
