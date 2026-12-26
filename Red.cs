using System;
using System.Linq;
using System.Collections.Generic;

// Misma disposición de pesos por filas que en entrenar.py.
public partial class Red {
    readonly Queue<double[]> historial=new Queue<double[]>();
    public void Reiniciar(){historial.Clear();}
    public void Observar(int izquierda,int derecha){
        var fila=new[]{Math.Min(4,izquierda)/4.0,Math.Min(4,derecha)/4.0};
        historial.Enqueue(fila);
        while(historial.Count<3)historial.Enqueue(fila);
        if(historial.Count>3)historial.Dequeue();
    }
    public double Valorar(Ejemplo carta,int energia,bool contra,bool objetivo){
        var x=historial.SelectMany(p=>new double[]{p[0],p[1],energia/10.0,
            contra?1:0,objetivo?1:0,carta.coste/10.0,carta.rol=="Ataque"?1:0,
            carta.rol=="Defensa"?1:0,carta.rol=="Ciclo"?1:0}).ToArray();
        return Inferir(x);
    }
    static double Sig(double v){return 1/(1+Math.Exp(-v));}
    public static double Inferir(double[] x){
        if(x.Length!=27)throw new ArgumentException("Se requieren tres observaciones.");
        var h=new double[16];var c=new double[16];
        for(int t=0;t<3;t++){
            var u=new double[32];
            for(int j=0;j<16;j++){
                double v=pesos[144+j];
                for(int i=0;i<9;i++)v+=x[t*9+i]*pesos[16*i+j];
                u[j]=Math.Tanh(v);u[j+16]=h[j];
            }
            var q=new double[64];
            for(int j=0;j<64;j++){
                q[j]=pesos[2208+j];
                for(int i=0;i<32;i++)q[j]+=u[i]*pesos[160+i*64+j];
            }
            for(int j=0;j<16;j++){
                c[j]=Sig(q[16+j])*c[j]+Sig(q[j])*Math.Tanh(q[48+j]);
                h[j]=Sig(q[32+j])*Math.Tanh(c[j]);
            }
        }
        double r=pesos[2288];
        for(int i=0;i<16;i++)r+=h[i]*pesos[2272+i];
        return 5*r;
    }
}
