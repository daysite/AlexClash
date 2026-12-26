using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Collections.Generic;

public partial class Vivo {
    readonly Vision vision=new Vision();
    readonly System.Windows.Forms.CheckBox automatico=new System.Windows.Forms.CheckBox();
    string BuscarAdb(){
        string local=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        string home=AppDomain.CurrentDomain.BaseDirectory;
        var dirs=new[]{Path.Combine(local,@"Android\Sdk\platform-tools"),Path.Combine(home,"platform-tools"),
            @"C:\Program Files\Netease\MuMuPlayerGlobal-12.0\shell",@"C:\Program Files\Netease\MuMuPlayer-12.0\shell",
            @"C:\Program Files\Netease\MuMuPlayer-12.0\nx_main", @"C:\Program Files\Netease\MuMuPlayerGlobal-12.0\nx_main", @"C:\Program Files\Netease\MuMuPlayer\nx_main", @"C:\LDPlayer\LDPlayer9",@"C:\Program Files\BlueStacks_nxt",home};
        return dirs.Concat((Environment.GetEnvironmentVariable("PATH")??"").Split(new[]{';'},System.StringSplitOptions.None))
            .Where(d=>Path.IsPathRooted(d)).SelectMany(d=>new[]{"adb.exe","adb_server.exe","HD-Adb.exe"}.Select(f=>Path.Combine(d,f))).FirstOrDefault(File.Exists);
    }
    int Reconocer(int x){
        var votos=new List<int>();
        foreach(int y in new[]{1415,1424,1433}){
            var v=new double[300];int k=0;
            for(int j=0;j<10;j++)for(int i=0;i<10;i++){
                var c=Pixel(x-45+10*i,y-50+11*j);
                v[k++]=c.R;v[k++]=c.G;v[k++]=c.B;
            }
            int id=vision.Clase(Vision.Normalizar(v));
            if(id>=0)votos.Add(id);
        }
        foreach(int id in votos)if(votos.Count(i=>vision.datos[i][0]==vision.datos[id][0])>=2)return id;
        return -1;
    }
    List<Ejemplo> ManoAuto(out string texto){
        var mano=new List<Ejemplo>();var names=new List<string>();
        for(int i=0;i<4;i++){
            int id=Reconocer(xs[i]);
            if(id<0)continue;
            var d=vision.datos[id];
            if(names.Contains(d[0]))continue;
            names.Add(d[0]);
            int x=213,y=d[2]=="Ataque"?834:1000;
            if(d[3]=="building"){x=407;y=920;}
            if(d[3]=="spell"){y=340;if(d[0]=="the-log"||d[0]=="barbarian-barrel")y=815;}
            bool area=(" arrows fireball zap giant-snowball poison lightning rocket void freeze tornado earthquake ").Contains(" "+d[0]+" ");
            mano.Add(new Ejemplo("Carta",x,y,Card(i)){nombre=d[0],esEdificio=d[3]=="building",area=area,rol=area?"Defensa":d[2],coste=int.Parse(d[1])});
        }
        texto=String.Join(", ",names);return mano;
    }
    int Barra(){
        int fila=-1,ancho=0,ini=0;
        for(int y=1500;y<1594;y+=2){
            int n=0,l=-1;
            for(int x=185;x<883;x+=4){
                var c=Pixel(x,y);
                if(Estrategia.Morado(c.R,c.G,c.B)){if(l<0)l=x;n++;}
            }
            if(n>ancho&&l<=315){ancho=n;fila=y;ini=l;}
        }
        if(fila<0||ancho<12)return -1;
        int[] niveles=new[]{-2,0,2}.Select(d=>Energy(new Ejemplo("",ini,fila+d,null),new Ejemplo("",882,fila+d,null))).ToArray();
        return niveles.Min()<0||niveles.Max()-niveles.Min()>1?-1:niveles.Min();
    }
    bool Boton(int indice,int x,int y,int w,int h){
        var t=vision.botones[indice];
        int error=0,k=0;
        for(int j=0;j<10;j++)for(int i=0;i<24;i++){
            var c=Pixel(x+(2*i+1)*w/48,y+(2*j+1)*h/20);
            error+=Math.Abs(c.R-t[k++])+Math.Abs(c.G-t[k++])+Math.Abs(c.B-t[k++]);
            if(error>720*24)return false;
        }
        return true;
    }
    bool Aviso(int indice,int x,int y,int w,int h){
        for(int dy=-12;dy<=12;dy+=4)for(int dx=-12;dx<=12;dx+=4)
            if(Boton(indice,x+dx,y+dy,w,h))return true;
        return false;
    }
    void ComprobarAvisos(){
        if(Aviso(5,145,757,465,38))throw new Exception("Pausa: posible sesión en otro dispositivo.");
        if(Aviso(6,145,702,223,46))throw new Exception("Pausa: comprueba la conexión.");
        if(Aviso(9,92,706,222,44))throw new Exception("Pausa: actualización de contenido.");
        if(Aviso(7,500,1243,56,69)||Aviso(8,405,1245,155,65))throw new Exception("Pausa: posible coste en gemas.");
    }
    Ejemplo MenuAuto(){
        for(int d=-24;d<=24;d+=4)for(int a=-12;a<=12;a+=4){
            if(Boton(2,478+a,1408+d,227,92)&&Boton(3,195+a,1408+d,230,92))
                return new Ejemplo("Volver",590+a,1454+d,null);
            if(Boton(0,345+a,1180+d,230,78)||Bilingual&&Boton(1,345+a,1180+d,230,78))
                return new Ejemplo("Batalla",460+a,1219+d,null);
        }
        return null;
    }
    // Busca filas de cifras claras en cada zona de torre y exige acuerdo entre umbrales.
    int VidaAuto(int i){
        int cx=new[]{192,450,708}[i%3];
        int cy=new[]{265,130,265,985,1120,985}[i];
        int w=140,h=208;
        var mask=new bool[w,h];var rows=new int[h];
        for(int y=0;y<h;y++)for(int x=0;x<w;x++){
            var c=Pixel(cx-w/2+x,cy-h/2+y);
            if(Math.Min(c.R,Math.Min(c.G,c.B))>=185){mask[x,y]=true;rows[y]++;}
        }
        var values=new List<int>();
        for(int y=2;y<h-2;){
            if(rows[y]<3){y++;continue;}
            int t=y,l=w,r=0;
            while(y<h-2&&rows[y]>=3){
                for(int x=0;x<w;x++)if(mask[x,y]){l=Math.Min(l,x);r=Math.Max(r,x);}
                y++;
            }
            if(y-t<10||y-t>32||r-l>100||Math.Abs(l+r-w)>60||l<3||r>=w-3)continue;
            var rect=Rectangle.FromLTRB((cx-w/2+l-3)*frame.Width/900,(cy-h/2+t-2)*frame.Height/1600,
                (cx-w/2+r+3)*frame.Width/900,(cy-h/2+y+2)*frame.Height/1600);
            int v=Torres.Consenso(new[]{155,185,215}.Select(c=>lector.Leer(Mascara(frame,rect,c))).ToArray());
            if(v>0)values.Add(v);
        }
        return values.Count==1?values[0]:-1;
    }
}
