using System;
using System.Collections.Generic;
using System.Linq;

// Las coordenadas de la máscara son [columna,fila].
public class Torres {
    readonly List<bool[]>[] banco=Enumerable.Range(0,10).Select(i=>new List<bool[]>()).ToArray();
    static bool[] Forma(bool[,] img,int a,int b,int alto,int bajo){
        var vector=new bool[192];
        for(int j=0;j<16;j++)for(int i=0;i<12;i++)
            vector[j*12+i]=img[a+(2*i+1)*(b-a)/24,alto+(2*j+1)*(bajo-alto)/32];
        return vector;
    }
    public void Agregar(int d,bool[,] img){
        int w=img.GetLength(0),h=img.GetLength(1),l=w,r=0,t=h,b=0;
        for(int x=0;x<w;x++)for(int y=0;y<h;y++)if(img[x,y]){
            l=Math.Min(l,x);r=Math.Max(r,x+1);t=Math.Min(t,y);b=Math.Max(b,y+1);
        }
        if(l<r)banco[d].Add(Forma(img,l,r,t,b));
    }
    static int Dist(bool[] a,bool[] b){
        int d=0;
        for(int i=0;i<a.Length;i++)if(a[i]!=b[i])d++;
        return d;
    }
    public int Leer(bool[,] img){
        int w=img.GetLength(0),h=img.GetLength(1),n=0,valor=0,minH=h,maxH=0;
        bool[] activa=new bool[w];
        for(int i=0;i<w;i++)for(int j=0;j<h;j++)if(img[i,j])activa[i]=true;
        for(int x=0;x<w;){
            if(!activa[x]){x++;continue;}
            int a=x,t=h,b=0;
            while(x<w&&activa[x]){
                for(int y=0;y<h;y++)if(img[x,y]){t=Math.Min(t,y);b=Math.Max(b,y+1);}
                x++;
            }
            if(b-t<3)continue;
            if(a==0||x==w||t==0||b==h||b-t<7||x-a<2||x-a>1.25*(b-t)||++n>5)return -1;
            minH=Math.Min(minH,b-t);maxH=Math.Max(maxH,b-t);
            var v=Forma(img,a,x,t,b);
            var best=Enumerable.Range(0,10).Select(k=>new {k,d=banco[k].Select(f=>Dist(f,v)).DefaultIfEmpty(192).Min()}).OrderBy(o=>o.d).Take(2).ToArray();
            if(best[0].d>40||best[1].d-best[0].d<5||(n==1&&best[0].k==0))return -1;
            valor=valor*10+best[0].k;
        }
        return n>0&&valor<=20000&&minH>=maxH*.72?valor:-1;
    }
    public static int Consenso(params int[] lecturas){
        var votos=lecturas.Where(v=>v>0).GroupBy(v=>v).Where(g=>g.Count()>=2).ToList();
        return votos.Count==1?votos[0].Key:-1;
    }
    public static int Lado(int[] actual,int[] previo){
        if(actual[0]<=0||actual[2]<=0||actual[0]!=previo[0]||actual[2]!=previo[2])return 0;
        return actual[0].CompareTo(actual[2]);
    }
}
