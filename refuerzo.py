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
def match(rng,learn=False,eps=0,baseline=False):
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
            elif rng.random()<eps:role=rng.choice(list(opts))
            else:role=max(opts,key=lambda r:Q[s][r])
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
if __name__=='__main__':
    rng=Random(401)
    for k in range(18000):match(rng,True,.30-.26*k/18000)
    rng=Random(402)
    stats=Counter(match(rng,baseline=True) for _ in range(2000))
    print('18000 episodios de autojuego. 2000 evaluaciones contra reglas simples:',dict(stats),'(1 gana, 0 empate, -1 pierde).')
    vals=[Q[i][j] if N[i][j]>=30 else 0 for i in range(108) for j in range(4)]
    Path('Politica.cs').write_text('public static class Politica {public static readonly double[] Q={'+','.join(format(x,'.8f') for x in vals)+'};}\n')
