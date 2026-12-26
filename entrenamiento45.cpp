// g++ -std=c++17 -O3 entrenamiento45.cpp -o train && ./train > entrenamiento45.txt
#include <algorithm>
#include <array>
#include <random>
#include <cmath>
#include <iostream>
#include <fstream>
#include <iomanip>
using namespace std;
using Tabla=array<array<double,4>,108>;
Tabla q{},media{};
int visitas[108][4];
mt19937 rng(45001);
struct Carta {int rol,c;};
Carta mazos[3][8]={
{{1,4},{1,3},{2,3},{2,4},{3,1},{3,1},{3,2},{2,2}},
{{1,7},{1,5},{2,5},{2,4},{2,3},{3,2},{3,3},{2,5}},
{{1,5},{1,4},{2,3},{2,3},{2,5},{3,2},{3,3},{2,4}}};
long long cartas=0,turnos=0;
struct Jugador{
 int tipo=rng()%3,h[2]={30,30},p[2]={},e=5,contra=0;
 Carta d[8];
 int anterior=-1,accion=0,s,r,slot[4];
 double premio=0;
 Jugador(){copy_n(mazos[tipo],8,d);shuffle(d,d+8,rng);}
 void ajustar(double y){
    int n=++visitas[anterior][accion];
    auto &v=q[anterior][accion];
    v+=max(.008,1/sqrt(double(n)))*(y-v);
 }
 void decidir(Jugador &otro,double eps){
    int pres=p[0]+p[1];
    s=(((tipo*3+(e<4?0:e<8?1:2))*3+(pres==0?0:pres<5?1:2))*2+(otro.e>=5))*2+contra;
    fill_n(slot,4,-1);
    int op[4]={0},n=1;
    for(int i=0;i<4;i++){
       int a=d[i].rol;
       if(d[i].c>e||(pres&&a==1))continue;
       if(slot[a]<0)op[n++]=a;
       if(slot[a]<0||(d[i].c-d[slot[a]].c)*(a==3?-1:1)>0)slot[a]=i;
    }
    r=0;
    for(int j=1;j<n;j++)if(q[s][op[j]]>q[s][r])r=op[j];
    if(anterior>=0)ajustar(premio+.94*q[s][r]);
    if(rng()<eps*4294967296.)r=op[rng()%n];
    anterior=s;accion=r;
 }
 int jugar(){
    int bonus=contra;contra=0;
    if(!r)return 0;
    cartas++;
    int i=slot[r];Carta a=d[i];e-=a.c;d[i]=d[4];
    for(int j=4;j<7;j++)d[j]=d[j+1];
    d[7]=a;
    if(r==1)return a.c+1+bonus;
    int &v=p[p[1]>p[0]];
    int salva=min(v,r==2?int(a.c*1.6):a.c);v-=salva;
    if(r==3)return 1;
    contra=salva>0;
    return max(0,a.c-salva)/2;
 }
 int vida(){return min(h[0],h[1]);}
};
int main(){
 int finales=0,cortes=0;
 for(int k=1;k<=800000;k++){
    Jugador a,b;
    double eps=.025+.275*max(0.,1-k/650000.);
    for(int t=0;t<60;t++){
       turnos++;
       a.decidir(b,eps);b.decidir(a,eps);
       int x=a.jugar(),y=b.jugar();
       a.premio=.24*(b.p[0]+b.p[1]-a.p[0]-a.p[1]);b.premio=-a.premio;
       int la=a.h[1]<a.h[0],lb=b.h[1]<b.h[0];
       for(auto u:{&a,&b}){
          for(int j=0;j<2;j++){u->h[j]-=u->p[j];u->p[j]=0;}
          u->e=min(10,u->e+(t<40?1:2));
       }
       a.p[la]=y;b.p[lb]=x;
       if(t==59||min(a.vida(),b.vida())<=0){
          int z=(a.vida()>b.vida())-(a.vida()<b.vida());
          a.ajustar(a.premio+6*z);b.ajustar(b.premio-6*z);
          if(min(a.vida(),b.vida())<=0)finales++;
          else cortes++;
          break;
       }
    }
    if(k%1000==0)for(int i=0;i<108;i++)for(int j=0;j<4;j++)
       media[i][j]+=(q[i][j]-media[i][j])/(k/1000);
    if(k%100000==0)cout<<k<<" partidas, "<<cartas<<" cartas, "<<turnos<<" turnos"<<endl;
 }
 long long total=0;
 for(auto &fila:visitas)for(auto n:fila)total+=n;
 if(total!=2*turnos||finales+cortes!=800000)return 1;
 cout<<"Por torre: "<<finales<<", por límite de 60 turnos: "<<cortes<<", actualizaciones: "<<total<<endl;
 ofstream f("politicas45.tsv");f<<setprecision(12);
 for(int i=0;i<108;i++)for(int j=0;j<4;j++)f<<visitas[i][j]<<" "<<media[i][j]<<" "<<q[i][j]<<"\n";
}
