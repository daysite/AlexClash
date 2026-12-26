using System;
using System.Linq;
using System.IO;

public class Partidas {
    bool jugando;
    int victorias;
    public bool Repetir {get;private set;}
    int? primero;
    public void Arena(){jugando=true;primero=null;}
    public void Interrumpir(){primero=null;}
    // Solo registrar después de reconocer una arena y dos pantallas finales consecutivas.
    public string Final(int lectura){
        if(!jugando)return null;
        if(!primero.HasValue){primero=lectura;return null;}
        jugando=false;
        Repetir=false;
        if(primero.Value!=lectura||lectura==0)return "Dudosa";
        if(lectura>0)victorias++;
        Repetir=lectura<0||victorias%4!=0;
        return lectura>0?"Victoria":"Derrota";
    }
    public static string Resumen(string[] filas){
        int v=filas.Count(s=>s.EndsWith(",Victoria")),d=filas.Count(s=>s.EndsWith(",Derrota"));
        int n=v+d;
        return "V "+v+"   D "+d+"   Sin leer "+(filas.Length-n)+"   ·   "+(n==0?"—":(100.0*v/n).ToString("0.0")+" %");
    }
}

public class Amenaza {
    public int x,y,fuerza;
    public static Amenaza Buscar(Func<int,int,bool> rojo,int inicio){
        var a=new Amenaza();
        int ultimo=-100;
        for(int y=785;y<1120;y+=3){
            int largo=0;
            for(int x=inicio;x<inicio+370;x+=3){
                if(rojo(x,y)){largo++;continue;}
                if(largo>=7&&largo<=31&&y-ultimo>16){
                    a.fuerza+=y>965?2:1;
                    a.x=x-3*largo/2;a.y=y;ultimo=y;
                }
                largo=0;
            }
        }
        return a;
    }
    public void Apuntar(Ejemplo e){
        if(fuerza<=0||!e.area)return;
        e.x=x;e.y=Math.Min(1250,y+62);
    }
}
