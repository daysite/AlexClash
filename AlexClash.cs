using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Windows.Forms;
using System.Reflection;
[assembly:AssemblyTitle("AlexClash")]
[assembly:AssemblyProduct("AlexClash")]
[assembly:AssemblyVersion("4.5.0.0")]

class AlexClash:Form {
    [STAThread] static void Main(){
        Application.EnableVisualStyles();
        Application.Run(new Dashboard());
    }
    readonly Color red=Color.FromArgb(212,27,61),panel=Color.FromArgb(34,39,52);
    Timer timer=new Timer{Interval=1000};
    Motor motor;
    string[] names;
    Button[] hand=new Button[4];
    Label stats,next,history,status;
    TextBox deck,sequence;
    CheckBox auto;
    Button run;
    T Add<T>(T c,int x,int y,int w,int h,string text,int size=10) where T:Control{
        c.SetBounds(x,y,w,h);c.Text=text;c.Font=new Font("Segoe UI",size,FontStyle.Regular);
        c.ForeColor=Color.White;
        if(c is Button){
            Button b=c as Button;b.FlatStyle=FlatStyle.Flat;b.FlatAppearance.BorderSize=0;
            b.BackColor=panel;b.Cursor=Cursors.Hand;
        }
        if(c is TextBox)c.BackColor=panel;
        Controls.Add(c);return c;
    }
    public AlexClash(string mazo):this(){deck.Text=mazo;ResetDeck();}
    public AlexClash(){
        Text="AlexClash";Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        BackColor=Color.FromArgb(14,17,25);ClientSize=new Size(820,650);
        StartPosition=FormStartPosition.CenterScreen;FormBorderStyle=FormBorderStyle.FixedSingle;MaximizeBox=false;
        Add(new PictureBox{Image=Icon.ToBitmap(),SizeMode=PictureBoxSizeMode.Zoom},30,24,44,44,"");
        Add(new Label(),86,25,340,44,"AlexClash",22);
        Add(new Button(),556,24,235,44,"Android  /  En vivo").Click+=(s,e)=>{timer.Stop();PaintState();using(var v=new Vivo())v.ShowDialog(this);};
        Add(new Label(),30,89,770,24,"Mazo   /   8 cartas separadas por comas. Escribe nombre:coste y pulsa Reiniciar.");
        deck=Add(new TextBox(),30,116,760,31,"Montapuercos:4, Mosquetera:4, Cañón:3, Espíritu:1, Gólem:2, Esqueletos:1, Bola:4, Tronco:2");
        stats=Add(new Label(),30,162,760,40,"",16);
        for(int i=0;i<4;i++){
            int slot=i;
            hand[i]=Add(new Button(),30+192*i,210,183,85,"",12);
            hand[i].Click+=(s,e)=>{
                if(!timer.Enabled){status.Text="Pulsa Iniciar para jugar.";return;}
                status.Text=motor.Jugar(motor.orden[slot])?"Carta jugada.":"Falta elixir.";PaintState();
            };
        }
        next=Add(new Label(),30,308,760,30,"");
        run=Add(new Button(),30,350,155,43,"Iniciar");run.BackColor=red;
        run.Click+=(s,e)=>{
            if(motor.segundos==180)ResetDeck();
            if(motor.segundos==180)return;
            timer.Enabled=!timer.Enabled;PaintState();
        };
        Add(new Button(),197,350,145,43,"Reiniciar").Click+=(s,e)=>ResetDeck();
        auto=Add(new CheckBox(),365,350,215,43,"Simulación automática");
        Add(new Button(),598,350,192,43,"Guardar sesión").Click+=(s,e)=>Save();
        history=Add(new Label(),30,414,760,49,"");
        Add(new Label(),30,475,760,26,"Analizar ciclo   /   Introduce números del 1 al 8 según el orden del mazo.");
        sequence=Add(new TextBox(),30,507,545,32,"1 2 3 4 5 1",12);
        Add(new Button(),590,503,200,38,"Reconstruir mano").Click+=(s,e)=>Analyze();
        status=Add(new Label(),30,557,760,78,"",11);status.ForeColor=Color.LightSkyBlue;
        timer.Tick+=(s,e)=>{motor.Paso(auto.Checked);if(motor.segundos==180){timer.Stop();status.Text="Sesión completa.";}PaintState();};
        ResetDeck();
    }
    void ResetDeck(){
        timer.Stop();
        try{
            var fields=deck.Text.Split(new[]{','},System.StringSplitOptions.None).Select(t=>t.Split(new[]{':'},System.StringSplitOptions.None)).ToArray();
            if(fields.Length!=8||fields.Any(f=>f.Length!=2||String.IsNullOrWhiteSpace(f[0])))throw new FormatException();
            var labels=fields.Select(f=>f[0].Trim()).ToArray();
            if(labels.Distinct(StringComparer.OrdinalIgnoreCase).Count()!=8)throw new FormatException();
            motor=new Motor(fields.Select(f=>int.Parse(f[1])).ToArray());
            names=labels;status.Text="Pulsa Iniciar y elige una carta. El modo automático juega en este simulador.";
        }catch(Exception){status.Text="Usa ocho nombres distintos y costes enteros entre 1 y 10. Se conserva el mazo anterior.";}
        PaintState();
    }
    void PaintState(){
        run.Text=timer.Enabled?"Pausar":motor.segundos==180?"Nueva sesión":"Iniciar";
        stats.Text=TimeSpan.FromSeconds(180-motor.segundos).ToString(@"mm\:ss")+"       Elixir   "+motor.elixir.ToString("0.0")+" / 10       Coste medio   "+motor.costes.Average().ToString("0.0");
        for(int i=0;i<4;i++){
            int c=motor.orden[i];hand[i].Text=(c+1)+"   "+names[c]+"\n"+motor.costes[c]+" elixir";
            hand[i].BackColor=motor.elixir>=motor.costes[c]?Color.FromArgb(115,30,56):panel;
        }
        next.Text="En cola    "+String.Join("   →   ",motor.orden.Skip(4).Select(x=>names[x]));
        history.Text="Jugadas ("+motor.historial.Count+")    "+String.Join(" · ",motor.historial.Skip(Math.Max(0,motor.historial.Count-32)).Select(x=>x+1));
    }
    void Analyze(){
        try{
            var seq=sequence.Text.Split(new[]{' ',',',';'},StringSplitOptions.RemoveEmptyEntries).Select(int.Parse).ToArray();
            if(seq.Length==0||seq.Length>500||seq.Any(x=>x<1||x>8))throw new FormatException();
            var r=Motor.Reconstruir(seq.Select(x=>x-1).ToArray());
            status.Text=r==null?"Secuencia imposible en el ciclo de ocho cartas.":"Una mano inicial posible: "+String.Join(", ",r.Take(4).Select(x=>names[x]))+"\nCola: "+String.Join(" → ",r.Skip(4).Select(x=>names[x]));
        }catch(Exception){status.Text="Introduce entre 1 y 500 números del 1 al 8.";}
    }
    void Save(){
        using(var d=new SaveFileDialog{Filter="Texto|*.txt",FileName="AlexClash.txt"}){
            if(d.ShowDialog()!=DialogResult.OK)return;
            try{File.WriteAllLines(d.FileName,new[]{String.Join(", ",names.Select((n,i)=>n+":"+motor.costes[i])),stats.Text,String.Join(" ",motor.historial.Select(x=>x+1))});status.Text="Sesión guardada.";}
            catch(Exception ex){status.Text=ex.Message;}
        }
    }
}
