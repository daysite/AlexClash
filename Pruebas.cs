using System;
using System.Linq;
class Pruebas {
    static void Main(){
        if(Vivo.Dispositivos(System.Text.Encoding.UTF8.GetBytes("List of devices attached\r\n127.0.0.1:16384\tdevice\r\nabc\toffline\n")).Single()!="127.0.0.1:16384")throw new Exception("ADB MuMu");
        var rival=new LecturaRival();
        var mano=Enumerable.Range(1,4).Select(i=>new Ejemplo("Carta",210,840,new byte[]{1}){nombre=i.ToString(),coste=2,rol="Ciclo"}).ToArray();
        var roja=new Amenaza{x=200,y=800,fuerza=1};
        var nada=new Amenaza();
        for(int i=0;i<5;i++){
            byte color=(byte)(i%2*120);
            rival.Observar(i*5,mano,roja,nada,(x,y)=>new byte[]{color});
            rival.Observar(i*5+1,mano,roja,nada,(x,y)=>new byte[]{color});
            rival.Observar(i*5+2,mano,nada,nada,(x,y)=>new byte[]{color});
        }
        if(rival.Mazo!=0||rival.Entradas!=5||rival.Siguiente!=1||rival.Estilo!="Presión izquierda"||rival.Elixir<0||rival.Elixir>10)throw new Exception("Memoria");
        if(Politica.Q.Length!=432||Politica.Q.Any(v=>double.IsNaN(v)||double.IsInfinity(v)))throw new Exception("Política");
        for(int e=1;e<=10;e++){
            double valor=rival.Ajuste(mano[0],e,e%4,0,e%2==0);
            if(double.IsNaN(valor)||Math.Abs(valor)>2)throw new Exception("Ajuste");
        }
        var registro=new Partidas();
        for(int w=1;w<=4;w++){
            registro.Arena();
            if(registro.Final(1)!=null||registro.Final(1)!="Victoria"||registro.Repetir!=(w!=4)||registro.Final(1)!=null)throw new Exception("Contador");
        }
        registro.Arena();registro.Final(1);
        if(registro.Final(-1)!="Dudosa"||registro.Repetir)throw new Exception("Lecturas distintas");
        registro.Arena();registro.Final(-1);
        if(registro.Final(-1)!="Derrota"||!registro.Repetir)throw new Exception("Derrota");
        var zona=Amenaza.Buscar((x,y)=>x>=600&&x<650&&y>880&&y<891,470);
        var hechizo=new Ejemplo("Carta",213,340,new byte[]{10}){area=true,coste=3,rol="Defensa"};
        zona.Apuntar(hechizo);
        if(hechizo.x<600||hechizo.x>650||hechizo.y<930)throw new Exception("Zona defensiva");
        var lector=new Torres();
        var digito=new bool[7,11];
        for(int y=1;y<10;y++)for(int x=1;x<6;x++)
            digito[x,y]=x==1||x==5||y==1||y==9||y==5;
        lector.Agregar(8,digito);
        var doble=new bool[14,11];
        for(int x=0;x<14;x++)for(int y=0;y<11;y++)doble[x,y]=digito[x%7,y];
        if(lector.Leer(doble)!=88||lector.Leer(new bool[8,8])!=-1)throw new Exception("OCR");
        doble[0,1]=true;
        if(lector.Leer(doble)!=-1||Torres.Consenso(40,41,-1)!=-1||Torres.Consenso(40,-1,40)!=40)throw new Exception("Lectura ambigua");
        int[] hp={40,0,3000};
        if(Torres.Lado(hp,hp)!=-1||Torres.Lado(hp,new int[3])!=0||Torres.Lado(new[]{-1,0,3000},hp)!=0)throw new Exception("Objetivo");
        var sample=new byte[]{100,150,200};
        var cases=new[]{new Ejemplo("Carta",410,850,sample)};
        int slot;
        for(int i=0;i<=10;i++){
            var barra=Enumerable.Range(0,100).Select(x=>x<i*10).ToArray();
            if(Estrategia.Reserva(barra)!=i)throw new Exception("barra");
        }
        if(Estrategia.Presion((x,y)=>x>100&&x<150&&y>=970&&y<980,60)!=2)throw new Exception("presión");
        var mazo=new[]{
            new Ejemplo("Carta",200,800,new byte[]{12}){coste=4,rol="Ataque"},
            new Ejemplo("Carta",200,900,new byte[]{140}){coste=3,rol="Defensa"}
        };
        var cartas=new[]{new byte[]{12},new byte[]{140},new byte[]{240},new byte[]{230}};
        string motivo;
        if(Estrategia.Plan(mazo,cartas,5,0,0,out slot,out motivo)!=null)throw new Exception("reserva");
        if(Estrategia.Plan(mazo,cartas,6,0,0,out slot,out motivo).rol!="Ataque")throw new Exception("ataque");
        if(Estrategia.Plan(mazo,cartas,4,0,2,out slot,out motivo).x!=699||slot!=1)throw new Exception("defensa");
        if(Estrategia.Plan(mazo,cartas,4,0,0,out slot,out motivo,1).x!=699||slot!=0)throw new Exception("contra");
        if(Estrategia.Plan(mazo,cartas,2,1,0,out slot,out motivo)!=null)throw new Exception("coste");
        foreach(string line in System.IO.File.ReadLines("paridad.txt")){
            var d=line.Split(new[]{' '},System.StringSplitOptions.None).Select(v=>double.Parse(v,System.Globalization.CultureInfo.InvariantCulture)).ToArray();
            if(Math.Abs(Red.Inferir(d.Take(27).ToArray())-d[27])>1e-7)throw new Exception("Paridad");
        }
        var red=new Red();
        var ataque=Estrategia.Plan(mazo,cartas,10,0,0,out slot,out motivo,0,red,-1);
        if(ataque==null||ataque.rol!="Ataque")throw new Exception("IA ataque");
        var defensa=Estrategia.Plan(mazo,cartas,6,0,3,out slot,out motivo,0,red);
        if(defensa==null||defensa.rol!="Defensa"||defensa.x!=699)throw new Exception("IA defensa");
        if(Estrategia.Plan(mazo,cartas,2,1,0,out slot,out motivo,0,red)!=null)throw new Exception("IA coste");
        // Escenarios de estrategia en vivo con observaciones sintéticas.
        var fase=new LecturaRival();
        foreach(int t in new[]{0,119,120,179,180,239,240,280}){
            fase.Observar(t,mazo,nada,nada,(x,y)=>new byte[]{0});
            if(fase.Ritmo!=(t<120?1:t<240?2:3)||fase.Prorroga!=(t>=180))throw new Exception("Fase");
        }
        if(Math.Abs(LecturaRival.Produccion(241)-LecturaRival.Produccion(239)-5/2.8)>1e-6)throw new Exception("Cambio ritmo");
        if(rival.Carril!=-1||rival.Riesgo<=0)throw new Exception("Patrón");
        rival.Observar(55,mano,nada,nada,(x,y)=>new byte[]{0});
        if(rival.Carril!=0||rival.Riesgo!=0)throw new Exception("Predicción caducada");
        var alterno=new LecturaRival();
        for(int j=0;j<10;j++)alterno.Observar(5*j,mano,j%2==0?roja:nada,j%2==1?roja:nada,(x,y)=>new byte[]{(byte)(j%2*120)});
        if(alterno.Carril!=-1)throw new Exception("Alternancia");
        var inicial=new LecturaRival();
        var hp43=new[]{0,0,0,400,0,2000};
        inicial.TorresPropias(hp43,hp43);
        if(inicial.Vulnerable!=-1)throw new Exception("Torre débil");
        if(Estrategia.Plan(mazo,cartas,5,0,0,out slot,out motivo,0,new Red(),0,inicial)!=null)throw new Exception("Ahorro");
        var respuesta=Estrategia.Plan(mazo,cartas,8,0,0,out slot,out motivo,1,new Red(),0,inicial);
        if(respuesta==null||respuesta.x<450||respuesta.rol!="Ataque")throw new Exception("Contraataque");
        var foco43=new Amenaza{x=702,y=987,fuerza=3};
        var edificio=new Ejemplo("Carta",407,920,new byte[]{0}){esEdificio=true,rol="Defensa"};
        Estrategia.Colocar(edificio,nada,foco43,1);
        if(edificio.x!=493||edificio.y!=933)throw new Exception("Edificio");
        int casos43=0;
        foreach(var lectura in new[]{inicial,fase,alterno})
        for(int e43=-1;e43<=11;e43++)for(int i43=0;i43<=4;i43++)for(int d43=0;d43<=4;d43++)for(int c43=-1;c43<=1;c43++){
            var opcion=Estrategia.Plan(mazo,cartas,e43,i43,d43,out slot,out motivo,c43,new Red(),0,lectura);
            if(opcion!=null&&(opcion.coste>e43||e43>10||slot<0||opcion.coste!=mazo[slot].coste))throw new Exception("Presupuesto");
            if(i43+d43>0&&e43>=3&&e43<=10&&(opcion==null||opcion.rol!="Defensa"))throw new Exception("Defender primero");
            casos43++;
        }
        Console.WriteLine("Escenarios tácticos OK: "+casos43);
        red.Reiniciar();
        if(Decision.Elegir(cases,new byte[12],out slot)!=null)throw new Exception();
        for(int k=0;k<4;k++){
            var hand=new byte[12];sample.CopyTo(hand,3*k);hand[3*k]++;
            if(Decision.Elegir(cases,hand,out slot)!=cases[0]||slot!=k)throw new Exception();
        }
        var m=new Motor(new[]{4,4,3,1,2,1,4,2});
        if(!m.Jugar(0)||m.Jugar(1)||m.orden[0]!=4||m.elixir!=1)throw new Exception();
        for(int i=0;i<185;i++){
            m.Paso(true);
            if(m.elixir<0||m.elixir>10||m.orden.Distinct().Count()!=8)throw new Exception();
        }
        if(m.segundos!=180||m.historial.Count<2||Motor.Reconstruir(new[]{0,0})!=null)throw new Exception();
        string s;
        while((s=Console.ReadLine())!=null){
            var order=Motor.Reconstruir(s.Select(c=>c-'0').ToArray());
            Console.WriteLine(order==null?"-":string.Concat(order));
        }
    }
}
