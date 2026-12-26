using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Windows.Forms;

public partial class Vivo {
    readonly Torres lector=new Torres();
    readonly Label vida=new Label();
    readonly Rectangle[] zonas=new Rectangle[6];
    readonly string[] puestos={"Rival izquierda","Rival rey","Rival derecha","Propia izquierda","Propia rey","Propia derecha"};
    int[] anterior=new int[6];
    int objetivo;
    Point? inicio;
    string ArchivoTorres {get{return Path.Combine(folder,"torres.txt");}}
    bool[,] Mascara(Bitmap b,Rectangle r,int corte){
        var img=new bool[r.Width,r.Height];
        for(int x=0;x<r.Width;x++)for(int y=0;y<r.Height;y++){
            Color c=b.GetPixel(x+r.X,y+r.Y);
            img[x,y]=Math.Min(c.R,Math.Min(c.G,c.B))>=corte;
        }
        return img;
    }
    void PrepararTorres(){
        mode.Items.AddRange(puestos.Select(p=>"Vida · "+p).ToArray());
        mode.SelectedIndexChanged+=(s,e)=>{
            inicio=null;
            if(mode.SelectedIndex>=modes.Length)info.Text="Arrastra un rectángulo alrededor del número blanco de vida, dejando un pequeño margen. Clic derecho para quitarlo.";
            screen.Invalidate();
        };
        vida.SetBounds(12,604,330,120);vida.ForeColor=Color.White;
        vida.Text="Vida de torres\nEsperando captura.";
        Controls.Add(vida);
        using(var img=new Bitmap(90,90))
        using(var g=Graphics.FromImage(img)){
            foreach(string family in new[]{"Arial","Segoe UI","Arial Black","Verdana","Tahoma"})
            foreach(int size in new[]{18,25,38})
            using(var f=new Font(family,size,family=="Arial Black"?FontStyle.Regular:FontStyle.Bold,GraphicsUnit.Pixel)){
                g.TextRenderingHint=System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
                for(int i=0;i<10;i++){
                    g.Clear(Color.Black);g.DrawString(i.ToString(),f,Brushes.White,4,4);
                    foreach(int cut in new[]{110,190})lector.Agregar(i,Mascara(img,new Rectangle(0,0,60,60),cut));
                }
            }
        }
        try{
            if(File.Exists(ArchivoTorres)){
                int i=0;
                foreach(string line in File.ReadAllLines(ArchivoTorres).Take(6)){
                    var v=line.Split(new[]{','},System.StringSplitOptions.None).Select(int.Parse).ToArray();
                    if(v.Length==4&&v.All(z=>z>=0&&z<=600)&&v[0]+v[2]<=324&&v[1]+v[3]<=576&&v[2]<=95&&v[3]<=35&&v[2]>=5&&v[3]>=4)
                        zonas[i]=new Rectangle(v[0],v[1],v[2],v[3]);
                    i++;
                }
            }
        }catch{info.Text="Revisa la calibración de torres.";}
        screen.MouseDown+=(s,e)=>{if(!automatico.Checked&&!busy&&frame!=null&&mode.SelectedIndex>=modes.Length)inicio=e.Location;};
        screen.MouseUp+=(s,e)=>{
            int i=mode.SelectedIndex-modes.Length;
            if(!inicio.HasValue||busy||i<0)return;
            var p=inicio.Value;inicio=null;
            var r=Rectangle.FromLTRB(Math.Min(p.X,e.X),Math.Min(p.Y,e.Y),Math.Max(p.X,e.X),Math.Max(p.Y,e.Y));
            if(e.Button==MouseButtons.Right)r=Rectangle.Empty;
            else if(r.Width<5||r.Height<4||r.Width>95||r.Height>35||!screen.ClientRectangle.Contains(r)){
                info.Text="Marca solo el número con un margen de uno o dos píxeles.";return;
            }
            zonas[i]=r;
            try{
                Directory.CreateDirectory(folder);
                File.WriteAllLines(ArchivoTorres,zonas.Select(z=>string.Join(",",z.X,z.Y,z.Width,z.Height)));
                info.Text=puestos[i]+(r.IsEmpty?" borrada.":" guardada. Comprueba el valor bajo la imagen.");
            }catch(Exception ex){info.Text=ex.Message;}
            LeerTorres(false);screen.Invalidate();
        };
        screen.Paint+=(s,e)=>{if(!automatico.Checked)foreach(var r in zonas)if(!r.IsEmpty)e.Graphics.DrawRectangle(Pens.Cyan,r);};
    }
    void LeerTorres(bool batalla){
        var hp=Enumerable.Repeat(-1,6).ToArray();
        for(int i=0;i<6;i++){
            if(automatico.Checked){hp[i]=VidaAuto(i);continue;}
            var z=zonas[i];if(z.IsEmpty)continue;
            var r=Rectangle.FromLTRB(z.Left*frame.Width/324,z.Top*frame.Height/576,z.Right*frame.Width/324,z.Bottom*frame.Height/576);
            if(r.Width<3||r.Height<7)continue;
            hp[i]=Torres.Consenso(new[]{155,185,215}.Select(c=>lector.Leer(Mascara(frame,r,c))).ToArray());
        }
        objetivo=batalla?Torres.Lado(hp,anterior):0;
        anterior=batalla?hp:new int[6];
        var s=hp.Select(x=>x>0?x.ToString():"—").ToArray();
        vida.Text="VIDA     Izquierda  /  Rey  /  Derecha\nRival      "+string.Join("   /   ",s.Take(3))+"\nPropia   "+string.Join("   /   ",s.Skip(3))+
            (objetivo==0?"":"\nObjetivo: "+(objetivo<0?"izquierda":"derecha"));
    }
}
