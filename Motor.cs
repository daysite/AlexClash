using System;
using System.Linq;
using System.Collections.Generic;

public class Motor {
    public int[] orden;
    public int[] costes;
    public double elixir=5;
    public int segundos;
    public List<int> historial=new List<int>();
    public Motor(int[] costes,int[] inicio=null){
        if(costes.Length!=8 || costes.Any(x=>x<1||x>10)) throw new ArgumentException("Revisa los costes.");
        this.costes=(int[])costes.Clone();
        orden=inicio==null?Enumerable.Range(0,8).ToArray():(int[])inicio.Clone();
        if(!orden.OrderBy(x=>x).SequenceEqual(Enumerable.Range(0,8))) throw new ArgumentException("Orden incorrecto.");
    }
    public static bool Rotar(int[] o,int carta){
        int i=Array.IndexOf(o,carta,0,4);
        if(i<0)return false;
        o[i]=o[4];
        Array.Copy(o,5,o,4,3);
        o[7]=carta;
        return true;
    }
    // Adaptación de deal_order, fuentes/app/pipeline/royale_env.py.
    public static int[] Reconstruir(int[] jugadas){
        return Buscar(new int[8],0,0,jugadas);
    }
    static int[] Buscar(int[] o,int n,int usados,int[] jugadas){
        if(n==8){
            int[] t=(int[])o.Clone();
            foreach(int c in jugadas) if(!Rotar(t,c))return null;
            return (int[])o.Clone();
        }
        for(int i=n>0&&n<4?o[n-1]+1:0;i<8;i++){
            if((usados&(1<<i))!=0)continue;
            o[n]=i;
            var r=Buscar(o,n+1,usados|(1<<i),jugadas);
            if(r!=null)return r;
        }
        return null;
    }
    public bool Jugar(int c){
        if(c<0||c>=8||costes[c]>elixir||!Rotar(orden,c))return false;
        elixir-=costes[c]; historial.Add(c);return true;
    }
    public void Paso(bool auto){
        if(segundos>=180)return;
        elixir=Math.Min(10,elixir+(segundos<120?1:2)/2.8);
        segundos++;
        if(!auto||segundos%3!=0)return;
        var opciones=orden.Take(4).Where(x=>costes[x]<=elixir);
        if(opciones.Any())Jugar(opciones.OrderBy(x=>elixir>=8?-costes[x]:costes[x]).First());
    }
}
