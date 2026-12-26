using System;
using System.Linq;
using System.Collections.Generic;

// Clasificador por vecino más cercano con rechazo de escenas desconocidas.
public class Ejemplo {
    public string tipo;
    public string nombre; public bool area,esEdificio; public int coste; public string rol="Ciclo";
    public int x,y;
    public byte[] muestra;
    public Ejemplo(string tipo,int x,int y,byte[] muestra){
        this.tipo=tipo;this.x=x;this.y=y;this.muestra=muestra;
    }
}
public static class Decision {
    public static double Error(byte[] a,byte[] b){
        if(a.Length!=b.Length||a.Length==0)return double.MaxValue;
        long suma=0;
        for(int i=0;i<a.Length;i++) suma+=Math.Abs(a[i]-b[i]);
        return suma/(double)a.Length;
    }
    public static Ejemplo Elegir(IEnumerable<Ejemplo> casos,byte[] mano,out int carta){
        double mejor=24;
        carta=-1;Ejemplo elegido=null;
        foreach(var e in casos.Where(a=>a.tipo=="Carta")){
            int n=e.muestra.Length;
            if(n==0||mano.Length!=4*n)continue;
            for(int j=0;j<4;j++){
                double d=Error(e.muestra,mano.Skip(n*j).Take(n).ToArray());
                if(d<mejor){mejor=d;carta=j;elegido=e;}
            }
        }
        return elegido;
    }
}
