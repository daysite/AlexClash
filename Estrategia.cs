using System;
using System.Linq;
using System.Collections.Generic;

public static class Estrategia {
    public static bool Morado(int r,int g,int b){
        return r>120 && b>125 && r-g>35 && b-g>35;
    }
    public static int Reserva(bool[] linea){
        if(linea.Length!=100)return -1;
        int llenos=0;
        for(int i=0;i<10;i++){
            int n=linea.Skip(i*10).Take(10).Count(x=>x);
            if(n<7){
                if(linea.Skip((i+1)*10).Count(x=>x)>6)return -1;
                break;
            }
            llenos++;
        }
        return llenos;
    }
    // Una franja horizontal roja es una señal aproximada, no una identificación de unidad.
    public static int Presion(Func<int,int,bool> rojo,int inicio){
        return Amenaza.Buscar(rojo,inicio).fuerza;
    }
    public static Ejemplo Plan(IEnumerable<Ejemplo> datos,byte[][] cartas,int energia,int izq,int der,out int slot,out string razon,int contra=0,Red red=null,int objetivo=0,LecturaRival rival=null){
        slot=-1;razon=energia<0?"Barra ambigua":"Esperando elixir o una carta conocida";
        if(red!=null)red.Observar(izq,der);
        if(energia<1||energia>10)return null;
        var candidatos=datos.Where(e=>e.tipo=="Carta"&&e.coste>0).ToList();
        double mejor=double.NegativeInfinity;Ejemplo jugada=null;
        bool peligro=izq+der>0;
        for(int i=0;i<cartas.Length;i++){
            var imagen=cartas[i];
            var orden=candidatos.Select(e=>new {e,d=Decision.Error(e.muestra,imagen)}).OrderBy(a=>a.d).ToList();
            if(orden.Count==0||orden[0].d>=22)continue;
            var a1=orden[0];var c=a1.e;
            if(c.coste>energia||orden.Any(a=>a.d<a1.d+3 && (a.e.coste!=c.coste||a.e.rol!=c.rol)))continue;
            if(red==null && !peligro && contra!=0 && c.rol!="Ataque")continue;
            if(red==null && !peligro && contra==0 && (energia<6||energia-c.coste<2&&energia<10))continue;
            if(c.area&&!peligro)continue;
            if(peligro&&c.rol=="Ataque")continue;
            int prioridad=peligro?(c.rol=="Defensa"?8:c.rol=="Ciclo"?4:0):(c.rol=="Ataque"?8:c.rol=="Ciclo"?5:0);
            double valor=prioridad-a1.d/12+(c.rol=="Ciclo"?-1:1)*c.coste*0.2;
            if(red!=null){
                valor=red.Valorar(c,energia,contra!=0,objetivo!=0)-a1.d/100;
                if(rival!=null)valor+=rival.Ajuste(c,energia,izq,der,contra!=0);
                if(valor<=0){if(jugada==null)razon="IA · reservar elixir";continue;}
            }
            if(valor<=mejor)continue;
            mejor=valor;slot=i;
            int lado=peligro?(izq==der?0:izq>der?-1:1):(c.rol=="Ataque"?contra:0);
            bool espejo=lado!=0&&c.rol!="Ciclo"&&((lado<0)!=(c.x<450));
            jugada=new Ejemplo("Carta",espejo?899-c.x:c.x,c.y,c.muestra);
            jugada.rol=c.rol;jugada.area=c.area;
            razon=(contra!=0&&!peligro&&c.rol=="Ataque"?"Contraataque":c.rol)+" · coste "+c.coste+" · "+(peligro?(izq==der?"ambos lados":izq>der?"presión izquierda":"presión derecha"):"sin presión");
        }
        return jugada;
    }
}
