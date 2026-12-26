from pathlib import Path
from refuerzo import compare,simple
def matrix(xs):
    assert len(xs)==432
    return [xs[i:i+4] for i in range(0,432,4)]
def old(v):
    return matrix(list(map(float,Path('politica'+v+'.txt').read_text().split('Q={')[1].split('}')[0].split(','))))
a,b=old('43'),old('44')
data=[list(map(float,line.split())) for line in Path('politicas45.tsv').read_text().splitlines()]
assert sum(row[0] for row in data)==95882304
def test(p,n,seed):
    return [compare(p,x,n,seed+i) for i,x in enumerate([a,b])]+[simple(p,n*2,seed+2)]
print('Victorias, empates, derrotas contra 4.3, 4.4 y reglas')
pool=[]
for alpha in (0,.25,.5,.75,1):
    p=matrix([round(m*(1-alpha)+q*alpha,8) if n>=30 else 0 for n,m,q in data])
    results=test(p,500,45100)
    print('Validación',alpha,results,flush=True)
    pool.append((min(v-d for v,e,d in results),sum(v-d for v,e,d in results),alpha,p))
_,_,alpha,p=max(pool)
print('Peso del último estado frente a la media',alpha,flush=True)
print('Prueba independiente',test(p,5000,45200),flush=True)
print('Control 4.4 contra reglas',simple(b,10000,45202))
Path('Politica.cs').write_text('public static class Politica {public static readonly double[] Q={'+','.join(format(x,'.8f') for row in p for x in row)+'};}\n')
