"""Autojuego en un entorno abstracto de dos carriles. Python estándar."""
from random import Random
from pathlib import Path
from collections import Counter
from math import sqrt
import json
Q=[[0.]*4 for _ in range(108)]
N=[[0]*4 for _ in Q]
# rol 1 ataque, 2 defensa, 3 ciclo
decks=[[(1,4),(1,3),(2,3),(2,4),(3,1),(3,1),(3,2),(2,2)],
       [(1,7),(1,5),(2,5),(2,4),(2,3),(3,2),(3,3),(2,5)],
       [(1,5),(1,4),(2,3),(2,3),(2,5),(3,2),(3,3),(2,4)]]
def bucket(e):return 0 if e<4 else 1 if e<8 else 2
class Player:
    def __init__(self,rng):
        self.kind=rng.randrange(3)
        self.cards=rng.sample(decks[self.kind],8)
        self.hp=[30,30]
        self.e=5
        self.incoming=[0,0]
        self.counter=0
    def choices(self,other):
        p=sum(self.incoming)
        state=(((self.kind*3+bucket(self.e))*3+(0 if p==0 else 1 if p<5 else 2))*2+int(other.e>=5))*2+int(self.counter>0)
        actions={0:None}
        for i,(role,cost) in enumerate(self.cards[:4]):
            if cost>self.e or (p and role==1):continue
            if role not in actions or (cost-self.cards[actions[role]][1])*(-1 if role==3 else 1)>0:actions[role]=i
        return state,actions
    def step(self,role,slot,other):
        lane=int(other.hp[1]<other.hp[0])
        dmg=0
        if role:
            _,c=self.cards[slot]
            self.e-=c
            played=self.cards[slot]
            self.cards[slot]=self.cards.pop(4)
            self.cards.append(played)
            if role==1:dmg=c+1+self.counter
            elif role==2:
                side=int(self.incoming[1]>self.incoming[0])
                saved=min(self.incoming[side],int(c*1.6))
                self.incoming[side]-=saved
                dmg=max(0,c-saved)//2
            else:
                side=int(self.incoming[1]>self.incoming[0])
                self.incoming[side]=max(0,self.incoming[side]-c)
                dmg=1
        self.counter=int(role==2 and saved>0)
        return lane,dmg
plays=[0,0]
turns=[0,0]
def match(rng,learn=False,eps=0,baseline=False,opponent=None):
    ps=[Player(rng),Player(rng)]
    last=[None,None]
    for t in range(60):
        moves=[]
        for i,u in enumerate(ps):
            s,opts=u.choices(ps[1-i])
            if learn and last[i]:
                a,b,reward=last[i]
                update(a,b,reward+.94*max(Q[s][r] for r in opts))
            if baseline and i==1:
                role=next((r for r in ([2,3] if sum(u.incoming) else [1,3,2]) if r in opts),0)
            elif opponent is not None and i==1:role=max(opts,key=lambda r:opponent[s][r])
            elif learn and rng.random()<eps:role=rng.choice(list(opts))
            else:role=max(opts,key=lambda r:Q[s][r])
            if learn:
                turns[i]+=1
                plays[i]+=int(role!=0)
            moves.append((s,role,opts[role]))
        hits=[ps[i].step(moves[i][1],moves[i][2],ps[1-i]) for i in range(2)]
        loss=[sum(p.incoming) for p in ps]
        for i,u in enumerate(ps):
            u.hp=[h-d for h,d in zip(u.hp,u.incoming)]
            u.incoming=[0,0]
            lane,dmg=hits[1-i]
            u.incoming[lane]=dmg
            u.e=min(10,u.e+(1 if t<40 else 2))
        end=t==59 or min(min(p.hp) for p in ps)<=0
        diff=min(ps[0].hp)-min(ps[1].hp)
        result=(diff>0)-(diff<0)
        for i,(state,role,_) in enumerate(moves):
            r=(loss[1-i]-loss[i])*.24
            last[i]=(state,role,r)
            if end and learn:update(state,role,r+result*(1-2*i)*6)
        if end:return result
def update(s,a,target):
    N[s][a]+=1
    Q[s][a]+=max(.025,1/sqrt(N[s][a]))*(target-Q[s][a])
def snapshot():
    return [[round(v,8) if N[i][j]>=30 else 0 for j,v in enumerate(row)] for i,row in enumerate(Q)]

def compare(a,b,n,seed):
    global Q
    save=Q
    score=Counter()
    for first,second,sign in [(a,b,1),(b,a,-1)]:
        Q=first
        rng=Random(seed)
        for _ in range(n):score[sign*match(rng,opponent=second)]+=1
    Q=save
    return [score[x] for x in (1,0,-1)]

def simple(table,n,seed):
    global Q
    save=Q
    Q=table
    rng=Random(seed)
    score=Counter(match(rng,baseline=True) for _ in range(n))
    Q=save
    return [score[x] for x in (1,0,-1)]

if __name__=='__main__':
    flat=list(map(float,Path('politica43.txt').read_text().split('Q={')[1].split('}')[0].split(',')))
    old=[flat[i:i+4] for i in range(0,len(flat),4)]
    assert len(old)==108
    rng=Random(4401)
    choices=[]
    k=0
    for target in (810000,1000000,1200000):
        while min(plays)<target:
            match(rng,True,max(.02,.32-.30*min(plays)/800000))
            k+=1
            if k%5000==0:print('Partidas',k,'cartas por lado',plays,flush=True)
        candidate=snapshot()
        val=compare(candidate,old,600,4402)
        rule=simple(candidate,1200,4403)
        print('Validación V/E/D',val,rule,flush=True)
        choices.append((val[0]-val[2]+rule[0]-rule[2],candidate,k,plays.copy(),turns.copy()))
    _,best,k,used,total=max(choices,key=lambda v:v[0])
    print('Modelo seleccionado:',k,'partidas, cartas por lado',used,'turnos por lado',total)
    print('Prueba independiente V/E/D (simulador de dos carriles)')
    print('Nueva tabla frente a 4.3, lados intercambiados:',compare(best,old,5000,4410))
    print('4.3 frente a reglas:',simple(old,5000,4411))
    print('Nueva frente a reglas:',simple(best,5000,4411))
    Path('Politica.cs').write_text('public static class Politica {public static readonly double[] Q={'+','.join(format(x,'.8f') for row in best for x in row)+'};}\n')
