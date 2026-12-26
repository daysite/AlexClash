using System;
using System.Collections.Generic;
using System.Linq;

// Inferencia parcial a partir de entradas visibles en cada carril.
// Las firmas de color son grupos visuales, no identificadores del juego.
public class LecturaRival {
    readonly Dictionary<string,int> costes=new Dictionary<string,int>();
    readonly List<byte[]> firmas=new List<byte[]>();
    readonly List<int> eventos=new List<int>();
    readonly double[] ultima={-10,-10};
    readonly int[] altura=new int[2];
    readonly int[] ataques=new int[2];
    readonly List<int> carriles=new List<int>();
    readonly List<double> tiempos=new List<double>();
    public double Segundos{get{return Math.Max(0,previo-inicio);}}
    public bool Prorroga{get{return Segundos>=180;}}
    public int Ritmo{get{return Segundos>=240?3:Segundos>=120?2:1;}}
    public int Carril{get;private set;}
    public double Riesgo{get;private set;}
    public int Vulnerable{get;private set;}
    public void TorresPropias(int[] hp,int[] prev){
        Vulnerable=0;
        if(hp[3]>0&&hp[5]>0&&hp[3]==prev[3]&&hp[5]==prev[5])
            Vulnerable=hp[3].CompareTo(hp[5]);
    }
    // Integral para no aplicar el multiplicador nuevo a todo el intervalo.
    public static double Produccion(double t){
        return (Math.Max(0,t)+Math.Max(0,t-120)+Math.Max(0,t-240))/2.8;
    }
    void Predecir(double ahora){
        Carril=0;Riesgo=0;
        int n=carriles.Count;
        if(n<3||ahora-tiempos[n-1]>18)return;
        double votos=0,total=0;
        var lapsos=new List<double>();
        for(int i=Math.Max(1,n-12);i<n;i++){
            double dt=tiempos[i]-tiempos[i-1];
            if(dt<1)continue; // oleadas simultáneas
            lapsos.Add(dt);
            double peso=Math.Pow(.86,n-1-i);
            if(carriles[i-1]==carriles[n-1])peso*=3;
            if(Siguiente>=0&&eventos[i]==Siguiente)peso*=2;
            votos+=peso*carriles[i];total+=peso;
        }
        if(lapsos.Count<2||Math.Abs(votos)<total*.32)return;
        lapsos.Sort();
        double falta=lapsos[lapsos.Count/2]-(ahora-tiempos[n-1]);
        Carril=Math.Sign(votos);
        Riesgo=Math.Abs(votos)/total*Math.Min(1,lapsos.Count/4.0)*Math.Exp(-Math.Abs(falta)/6);
    }
    double inicio=-1,previo=-1;
    public double Elixir{get;private set;}=5;
    public int Siguiente{get;private set;}=-1;
    public int Entradas {get{return eventos.Count;}}
    public int Mazo {
        get{
            if(costes.Count<4)return 1;
            double media=costes.Values.Average();
            return media<=3.1?0:media>=4?1:2;
        }
    }
    public string Estilo{
        get{
            if(Entradas<3)return "Observando";
            if(ataques[0]>=ataques[1]*2+1)return "Presión izquierda";
            if(ataques[1]>=ataques[0]*2+1)return "Presión derecha";
            return "Alterna carriles";
        }
    }
    public string Resumen{
        get{
            string mazo=costes.Count<4?"por definir":new[]{"rápido","pesado","mixto"}[Mazo];
            return "Mazo "+mazo+" · "+Estilo+"\nElixir rival aprox. "+(Entradas==0?"?":Elixir.ToString("0.0"))+
                " · Próximo grupo "+(Siguiente<0?"?":"#"+(Siguiente+1));
        }
    }
    public void Observar(double reloj,IEnumerable<Ejemplo> mano,Amenaza a,Amenaza b,Func<int,int,byte[]> muestra){
        if(inicio<0)inicio=previo=reloj;
        foreach(var c in mano)if(!String.IsNullOrEmpty(c.nombre)&&costes.Count<8)costes[c.nombre]=c.coste;
        Elixir=Math.Min(10,Elixir+Produccion(reloj-inicio)-Produccion(previo-inicio));
        previo=reloj;
        var lados=new[]{a,b};
        for(int i=0;i<2;i++){
            var marca=lados[i];
            bool entrada=marca.fuerza>0&&(altura[i]==0||marca.y<altura[i]-100);
            altura[i]=marca.y;
            if(!entrada||reloj-ultima[i]<3)continue;
            ultima[i]=reloj;
            ataques[i]++;
            var firma=muestra(marca.x,marca.y+55);
            int id=firmas.FindIndex(f=>Decision.Error(f,firma)<24);
            if(id<0&&firmas.Count<8){id=firmas.Count;firmas.Add(firma);}
            // Coste aproximado por oleada, no lectura de cartas privadas.
            Elixir=Math.Max(0,Elixir-(marca.fuerza>=3?5:3));
            eventos.Add(id);carriles.Add(i==0?-1:1);tiempos.Add(reloj);
            Siguiente=-1;
            if(id<0)continue;
            var opciones=Enumerable.Range(0,eventos.Count-1)
                .Where(j=>eventos[j]==id&&eventos[j+1]>=0)
                .Select(j=>eventos[j+1]).GroupBy(v=>v).OrderByDescending(g=>g.Count()).ToArray();
            if(opciones.Length>0&&opciones[0].Count()>=2&&opciones[0].Count()*2>opciones.Sum(g=>g.Count()))
                Siguiente=opciones[0].Key;
        }
        Predecir(reloj);
    }
    public double Ajuste(Ejemplo carta,int energia,int izq,int der,bool contra){
        int p=izq+der;
        int state=(((Mazo*3+(energia<4?0:energia<8?1:2))*3+(p==0?0:p<5?1:2))*2+(Elixir>=5?1:0))*2+(contra?1:0);
        int accion=carta.rol=="Ataque"?1:carta.rol=="Defensa"?2:3;
        double dif=Politica.Q[state*4+accion]-Politica.Q[state*4];
        double valor=Math.Max(-.75,Math.Min(.75,dif*.45));
        if(Entradas>=3&&p==0&&accion==1){
            if(Elixir<3)valor+=.4;
            if(Elixir>6&&energia-carta.coste<3)valor-=.6;
        }
        if(accion==1&&p==0&&Math.Abs(ataques[0]-ataques[1])>=3&&energia-carta.coste<4)valor-=.4;
        if(accion==2&&p>0&&carta.area&&p>=3)valor+=.45;
        if(accion==3&&Mazo==0&&energia>=6)valor+=.2;
        if(accion==2&&!carta.area&&p==0&&Siguiente>=0&&energia<8)valor-=.35;
        return valor;
    }
}
