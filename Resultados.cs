using System;
using System.IO;
using System.Windows.Forms;

public partial class Vivo {
    readonly Partidas registro=new Partidas();
    readonly Label balance=new Label();
    string Historial { get {return Path.Combine(folder,"partidas-4.0.csv");} }
    void MostrarBalance(string nueva=null){
        try{
            if(nueva!=null){
                Directory.CreateDirectory(folder);
                File.AppendAllText(Historial,DateTime.UtcNow.ToString("o")+","+nueva+Environment.NewLine);
            }
            balance.Text="Resultados estimados · 4.0\n"+Partidas.Resumen(File.Exists(Historial)?File.ReadAllLines(Historial):new string[0]);
        }catch(IOException){balance.Text="No se pudo leer el registro.";}
        catch(UnauthorizedAccessException){balance.Text="Sin acceso al registro.";}
    }
    int LeerGanador(){
        bool arriba=false,abajo=false;
        if(Bilingual)foreach(var a in examples){if(a.tipo!="Ganador ES")continue;
            if(Decision.Error(a.muestra,Mark(a.x,a.y))<10)return a.y>540?1:-1;}
        // En resultados convencionales el rival aparece arriba y el jugador abajo.
        for(int y=60;y<955;y+=4)for(int x=300;x<=360;x+=6){
            if(!Boton(4,x,y,240,44))continue;
            if(y<420)arriba=true;
            else if(y>540)abajo=true;
        }
        return arriba==abajo?0:abajo?1:-1;
    }
}
