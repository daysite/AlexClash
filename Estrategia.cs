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
    // El coste de oportunidad compara las respuestas que seguirían en mano
    // tras gastar una carta con las disponibles si se espera.
    static double Cobertura(List<Ejemplo> mano,Ejemplo usada,double saldo,bool fuerte){
        double mejor=0;
        foreach(var e in mano){
            if(e==usada||e.rol=="Ataque"||e.coste>saldo)continue;
            double v=e.rol=="Defensa"?1:.35;
            if(fuerte&&e.coste>=3)v+=.45;
            mejor=Math.Max(mejor,v);
        }
        return mejor;
    }
    static double Tactica(Ejemplo c,List<Ejemplo> mano,int energia,int izq,int der,int contra,int objetivo,LecturaRival r){
        int saldo=energia-c.coste,p=Math.Max(izq,der);
        bool ataque=c.rol=="Ataque", defensa=c.rol=="Defensa";
        bool ventana=r.Entradas>=2&&r.Elixir<3;
        bool urgente=r.Prorroga&&objetivo!=0;
        double riesgo=r.Riesgo+(r.Carril!=0&&r.Carril==r.Vulnerable?.25:0);
        double futuro=r.Ritmo*1.25;
        double perdida=Cobertura(mano,null,energia+futuro,p>=3)-Cobertura(mano,c,saldo+futuro,p>=3);
        if(p>0){
            // Resolver la amenaza inmediata antes de reservar para otra línea.
            double v=defensa?2.4:.35;
            v+=c.area?(p>=3?2:-1):0;
            v-=.55*Math.Abs(c.coste-Math.Min(6,2+p));
            if(izq>0&&der>0)v-=1.3*perdida;
            if(p==1&&c.coste>=6&&energia<9)v-=2;
            return v;
        }
        if(defensa){
            // Con la barra llena, iniciar apoyo desde atrás solo si queda otra respuesta.
            return energia==10&&!c.esEdificio&&c.y>=790&&c.coste<=4&&perdida<.1&&riesgo<.4?-.9:double.NegativeInfinity;
        }
        int reserva=3+(riesgo>.48?1:0)-(r.Ritmo-1);
        if(ventana||contra!=0)reserva--;
        if(urgente&&ataque)reserva--;
        reserva=Math.Max(1,reserva);
        if(saldo<reserva&&energia<10)return double.NegativeInfinity;
        if(energia<5&&contra==0&&r.Ritmo==1&&!ventana)return double.NegativeInfinity;
        double valor=-(.6+riesgo*1.6)*perdida;
        if(ataque){
            valor+=(contra!=0?2.1:0)+(ventana?1.2:0)+(urgente?1.4:0);
            if(saldo<3&&r.Elixir>=6)valor-=1.4;
        }else valor+=c.coste<=2&&r.Ritmo>=2?.8:-.35;
        return valor+(energia>=9?1.3:0);
    }
    public static void Colocar(Ejemplo c,Amenaza a,Amenaza b,int lado){
        if(c==null||lado==0)return;
        var foco=lado<0?a:b;
        if(foco.fuerza==0)return;
        if(c.area){foco.Apuntar(c);return;}
        if(c.rol=="Ataque"||c.y<790)return;
        if(c.esEdificio){
            c.x=450+lado*43;c.y=933;
        }else{
            c.x=Math.Max(110,Math.Min(790,foco.x-lado*70));
            c.y=Math.Max(855,Math.Min(1185,foco.y+105));
        }
    }
    public static Ejemplo Plan(IEnumerable<Ejemplo> datos,byte[][] cartas,int energia,int izq,int der,out int slot,out string razon,int contra=0,Red red=null,int objetivo=0,LecturaRival rival=null){
        slot=-1;razon=energia<0?"Barra ambigua":"Esperando elixir o una carta conocida";
        if(red!=null)red.Observar(izq,der);
        if(energia<1||energia>10)return null;
        var candidatos=datos.Where(e=>e.tipo=="Carta"&&e.coste>0).ToList();
        double mejor=double.NegativeInfinity;Ejemplo jugada=null;
        bool peligro=izq+der>0;
        bool avanzada=red!=null&&rival!=null;
        var mano=avanzada?candidatos.Where(c=>cartas.Any(img=>Decision.Error(c.muestra,img)<22)).ToList():null;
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
                if(avanzada){
                    double ajuste=Tactica(c,mano,energia,izq,der,contra,objetivo,rival);
                    valor=Math.Max(-2,Math.Min(2,valor))+ajuste;
                    if(peligro&&c.rol=="Defensa")valor=Math.Max(.1,valor+2);
                    if(!peligro&&energia==10&&!double.IsNegativeInfinity(ajuste))
                        valor=c.rol=="Defensa"?.01:Math.Max(.05,valor);
                    if(!peligro&&contra!=0&&c.rol=="Ataque"&&ajuste>0)valor=Math.Max(.5,valor);
                }
                if(valor<=0){if(jugada==null)razon="IA · reservar elixir";continue;}
            }
            if(valor<=mejor)continue;
            mejor=valor;slot=i;
            int lado=peligro?(izq==der?0:izq>der?-1:1):(c.rol=="Ataque"?contra:0);
            if(avanzada&&!peligro&&lado==0&&c.rol=="Ataque")
                lado=objetivo!=0?objetivo:rival.Riesgo>.45?-rival.Carril:0;
            bool espejo=lado!=0&&c.rol!="Ciclo"&&((lado<0)!=(c.x<450));
            jugada=new Ejemplo("Carta",espejo?899-c.x:c.x,c.y,c.muestra);
            if(avanzada&&!peligro&&c.rol=="Defensa"){
                jugada.y=1190;jugada.x=rival.Vulnerable>0?634:265;
            }
            jugada.esEdificio=c.esEdificio;jugada.nombre=c.nombre;jugada.coste=c.coste;jugada.rol=c.rol;jugada.area=c.area;
            razon=(contra!=0&&!peligro&&c.rol=="Ataque"?"Contraataque":c.rol)+" · coste "+c.coste+" · "+(peligro?(izq==der?"ambos lados":izq>der?"presión izquierda":"presión derecha"):"sin presión");
        }
        if(avanzada)razon+=" · "+(rival.Prorroga?"prórroga ":"")+"x"+rival.Ritmo+
            (rival.Riesgo>.45?" · posible presión "+(rival.Carril<0?"izq.":"der."):"");
        return jugada;
    }
}
