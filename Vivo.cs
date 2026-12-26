using System;
using System.IO;
using System.Drawing;
using System.Linq;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading.Tasks;
using System.Windows.Forms;

public partial class Vivo:Form {
    readonly PictureBox screen=new PictureBox();
    readonly Label info=new Label();
    readonly ComboBox mode=new ComboBox();
    readonly Label seguimiento=new Label();
    readonly CheckBox ia=new CheckBox();
    readonly CheckBox tactica=new CheckBox();
    readonly NumericUpDown coste=new NumericUpDown{Minimum=1,Maximum=10,Value=3};
    readonly ComboBox rol=new ComboBox();
    readonly CheckBox menu=new CheckBox();
    readonly Button start=new Button();
    readonly List<Ejemplo> examples=new List<Ejemplo>();
    readonly string folder=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"AlexClash");
    readonly string[] modes={"Referencia","Carta","Batalla","Volver","Inicio barra","Fin barra","Clasificatoria","Ganador ES"};
    // Layout 900 x 1600, test_idle_taps.py
    readonly int[] xs={279,450,621,792};
    static string chosenAdb;
    string adb;
    int selected=-1,epoch;
    bool busy,active;
    Bitmap frame;
    string Profile {get{return Path.Combine(folder,"aprendizaje.txt");}}
    void Place(Control c,string title,int y,int h){
        c.SetBounds(355,y,342,h);c.Text=title;c.ForeColor=Color.White;
        c.BackColor=Color.FromArgb(35,40,53);Controls.Add(c);
        if(c is Button)((Button)c).FlatStyle=FlatStyle.Flat;
    }
    public Vivo(){
        Text="AlexClash • Android";ClientSize=new Size(718,750);
        Font=new Font("Segoe UI",10);BackColor=Color.FromArgb(14,17,25);
        FormBorderStyle=FormBorderStyle.FixedSingle;MaximizeBox=false;StartPosition=FormStartPosition.CenterParent;
        screen.SetBounds(12,20,324,576);screen.SizeMode=PictureBoxSizeMode.StretchImage;screen.BackColor=Color.Black;
        Controls.Add(screen);screen.MouseClick+=Teach;
        var open=new Button();Place(open,"Localizar ADB manualmente",20,40);
        open.Click+=async(s,e)=>{
            if(busy)return;
            using(var d=new OpenFileDialog{Filter="Android Debug Bridge|adb.exe;adb_server.exe;HD-Adb.exe"}){
                if(d.ShowDialog()!=DialogResult.OK)return;
                adb=chosenAdb=d.FileName;await Run(false);
            }
        };
        var capture=new Button();Place(capture,"Actualizar captura",68,36);
        capture.Click+=async(s,e)=>await Run(false);

        Place(seguimiento,"Memoria del rival · esperando partida",407,50);
        Place(automatico,"Detección automática",115,32);
        automatico.Checked=true;
        adb=File.Exists(chosenAdb)?chosenAdb:BuscarAdb();
        Place(mode,"",151,32);mode.DropDownStyle=ComboBoxStyle.DropDownList;
        mode.Items.AddRange(modes);mode.SelectedIndex=0;
        PrepararTorres();
        balance.SetBounds(12,695,335,52);balance.ForeColor=Color.LightGreen;
        Controls.Add(balance);balance.BringToFront();MostrarBalance();
        mode.SelectedIndexChanged+=(s,e)=>selected=-1;
        Place(new Label(),"Referencia: marca un detalle fijo y exclusivo de la batalla.\nCarta: pulsa la carta y luego su destino.\nBatalla / Volver: marca el centro del botón en cada menú correspondiente.",190,117);
        Place(menu,"Permitir Batalla y Volver aprendidos",318,32);
        Place(start,"Iniciar automático",359,42);start.BackColor=Color.FromArgb(192,23,62);
        start.Click+=async(s,e)=>{if(active)Stop();else await Run(true);};
        var clear=new Button();Place(clear,"Borrar ejemplos locales",411,34);
        clear.Click+=(s,e)=>{
            if(busy||MessageBox.Show("¿Borrar los ejemplos guardados?","AlexClash",MessageBoxButtons.YesNo)!=DialogResult.Yes)return;
            try{File.Delete(Profile);examples.Clear();selected=-1;info.Text="Ejemplos borrados.";}catch(Exception ex){info.Text=ex.Message;}
        };
        var roleLabel=new Label();Place(roleLabel,"Rol y coste al guardar la carta",455,25);
        Place(rol,"",485,30);rol.Width=210;rol.DropDownStyle=ComboBoxStyle.DropDownList;
        rol.Items.AddRange(new[]{"Ataque","Defensa","Ciclo"});rol.SelectedIndex=0;
        Place(coste,"3",485,30);coste.Width=110;coste.Left=580;
        Place(tactica,"Estrategia por elixir y presión",526,34);tactica.Checked=true;
        Place(ia,"IA local · red recurrente",564,32);ia.Checked=true;
        tactica.CheckedChanged+=(s,e)=>ia.Enabled=tactica.Checked;
        Place(info,"",603,136);
        info.TextChanged+=(s,e)=>{if(Report!=null)Report(info.Text);};
        menu.Checked=true;menu.Text="Permitir Batalla y Volver";
        var instrucciones=Controls.OfType<Label>().First(a=>a.Top==190);
        string manual=instrucciones.Text;
        Action vista=()=>{
            seguimiento.Visible=automatico.Checked;
            mode.Visible=clear.Visible=rol.Visible=coste.Visible=roleLabel.Visible=!automatico.Checked;
            mode.Enabled=!automatico.Checked;
            screen.Invalidate();
            instrucciones.Text=automatico.Checked?"Abre el juego en Android vertical 9:16 y pulsa Iniciar automático. Detecta cartas, elixir, vida y menús compatibles. Si no reconoce la pantalla, espera sin tocar. Esc para detener.":manual;
        };
        automatico.CheckedChanged+=(s,e)=>vista();vista();
        try{
            if(File.Exists(Profile))foreach(string l in File.ReadAllLines(Profile)){
                var a=l.Split(new[]{'|'},System.StringSplitOptions.None);int x=int.Parse(a[1]),y=int.Parse(a[2]);
                if(modes.Contains(a[0])&&x>=0&&x<900&&y>=0&&y<1600)examples.Add(new Ejemplo(a[0],x,y,Convert.FromBase64String(a[3])){coste=a.Length>=6?int.Parse(a[4]):0,rol=a.Length>=6?a[5]:"Ciclo"});
            }
            info.Text=adb==null?"Buscando ADB al iniciar. Se necesita un Android autorizado.":"ADB localizado. Listo para iniciar.";
        }catch{examples.Clear();info.Text="Perfil inválido. Vuelve a enseñar las acciones.";}
        KeyPreview=true;KeyDown+=(s,e)=>{if(e.KeyCode==Keys.Escape)Stop();};
        FormClosing+=(s,e)=>Stop();FormClosed+=(s,e)=>{if(frame!=null)frame.Dispose();};
    }
    public Action<string> Report;
    public Action<Bitmap,string[],int,double> UpdateHand;
    public Func<bool> Finished,StopPending;
    public bool Fast,Drag=true,Ranked,Idle,Emote,Bilingual=true;
    public bool Running {get{return busy;}}
    public async Task BeginPanel(bool[] opts){
        automatico.Checked=true;
        menu.Checked=opts[0]; Fast=opts[1]; tactica.Checked=opts[2]; ia.Checked=opts[3]; Drag=opts[4];
        Ranked=opts[8];Idle=opts[9];Emote=opts[10];Bilingual=opts[11];
        await Run(true);
    }
    public void Stop(){epoch++;active=false;start.Enabled=false;info.Text="Detenido.";if(!busy)start.Enabled=true;}
    byte[] Patch(int x,int y,int w,int h){
        var bytes=new List<byte>();
        for(int j=-5;j<5;j++)for(int i=-5;i<5;i++){
            int px=Math.Max(0,Math.Min(899,x+i*w/10)),py=Math.Max(0,Math.Min(1599,y+j*h/10));
            Color c=frame.GetPixel(px*frame.Width/900,py*frame.Height/1600);
            bytes.Add(c.R);bytes.Add(c.G);bytes.Add(c.B);
        }
        return bytes.ToArray();
    }
    byte[] Card(int i){return Patch(xs[i],1424,118,126);}
    byte[] Mark(int x,int y){return Patch(x,y,96,60);}
    void Teach(object sender,MouseEventArgs e){
        if(mode.SelectedIndex>=modes.Length)return;
        if(busy||frame==null||automatico.Checked)return;
        int x=e.X*900/screen.Width,y=e.Y*1600/screen.Height;
        string t=mode.Text;
        if(t=="Carta"&&selected<0){
            int i=Array.FindIndex(xs,p=>Math.Abs(p-x)<83);
            if(i<0||Math.Abs(y-1424)>110){info.Text="Marca una de las cuatro cartas inferiores.";return;}
            selected=i;info.Text="Carta "+(i+1)+" seleccionada. Marca su destino en la arena.";return;
        }
        if(t=="Carta"&&(y<180||y>1290)){info.Text="Elige un punto dentro de la arena.";return;}
        byte[] data=t=="Carta"?Card(selected):Mark(x,y);
        selected=-1;
        if(!t.EndsWith("barra")&&data.Max()-data.Min()<65){info.Text="Elige un detalle con contraste.";return;}
        try{
            Directory.CreateDirectory(folder);
            File.AppendAllText(Profile,t+"|"+x+"|"+y+"|"+Convert.ToBase64String(data)+"|"+coste.Value+"|"+rol.Text+Environment.NewLine);
            examples.Add(new Ejemplo(t,x,y,data){coste=(int)coste.Value,rol=rol.Text});
            info.Text=t+" guardada. Ejemplos: "+examples.Count+". No se enviaron toques.";
        }catch(Exception ex){info.Text=ex.Message;}
    }
    string destinoAdb="";
    byte[] Read(string args){return EjecutarAdb(destinoAdb+args);}
    string[] ConectarMuMu(){
        destinoAdb="";
        string archivo=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"mumu-port.txt");
        bool manual=File.Exists(archivo);
        int port=16384;
        if(manual&&(!int.TryParse(File.ReadAllText(archivo).Trim(),out port)||port<1||port>65535))
            throw new Exception("Puerto incorrecto en mumu-port.txt");
        var raw=EjecutarAdb("devices");
        var hosts=new List<string>();
        if(manual)hosts.Add("127.0.0.1:"+port);
        else{
            foreach(var serial in Dispositivos(raw))
                if(serial.StartsWith("127.0.0.1:")||serial.StartsWith("localhost:")||serial.StartsWith("emulator-"))hosts.Add(serial);
            var dirs=new[]{Path.GetDirectoryName(adb),@"C:\Program Files\Netease\MuMuPlayer-12.0\shell",
                @"C:\Program Files\Netease\MuMuPlayerGlobal-12.0\shell",@"C:\Program Files\Netease\MuMuPlayer\nx_main"};
            foreach(var dir in dirs.Distinct()){
                string manager=Path.Combine(dir,"MuMuManager.exe");
                if(!File.Exists(manager))continue;
                try{
                    string json=System.Text.Encoding.UTF8.GetString(EjecutarAdb("info -v all",manager));
                    foreach(System.Text.RegularExpressions.Match m in System.Text.RegularExpressions.Regex.Matches(json, @"""adb_port""\s*:\s*""?(\d+)")){
                        int n;
                        if(int.TryParse(m.Groups[1].Value,out n)&&n>0&&n<=65535)hosts.Add("127.0.0.1:"+n);
                    }
                }catch(Exception){continue;}
            }
            if(hosts.Count==0)hosts.Add("127.0.0.1:16384");
        }
        var disponibles=new List<string>();
        string detalle="";
        foreach(string host in hosts.Distinct()){
            if(!Dispositivos(raw).Contains(host)){
                try{
                    EjecutarAdb("connect "+host);
                    for(int i=0;i<5;i++){
                        raw=EjecutarAdb("devices");
                        if(Dispositivos(raw).Contains(host))break;
                        System.Threading.Thread.Sleep(300);
                    }
                }catch(Exception ex){detalle=ex.Message;continue;}
            }
            if(Dispositivos(raw).Contains(host))disponibles.Add(host);
        }
        if(disponibles.Count==0){
            string lista=System.Text.Encoding.UTF8.GetString(raw);
            if(lista.Contains("unauthorized"))throw new Exception("Acepta la autorización de depuración ADB en MuMu.");
            if(lista.Contains("offline"))throw new Exception("ADB indica offline. Reinicia la instancia de MuMu.");
            if(!manual&&Dispositivos(raw).Length==1&&adb.IndexOf("mumu",StringComparison.OrdinalIgnoreCase)<0)
                disponibles.Add(Dispositivos(raw)[0]);
            else throw new Exception("Sin conexión a "+String.Join(", ",hosts.ToArray())+". Activa ADB local y revisa mumu-port.txt. "+detalle);
        }
        if(disponibles.Count>1){
            var juegos=new List<string>();
            var arranques=new List<Guid>();
            foreach(string serial in disponibles){
                destinoAdb="-s "+serial+" ";
                try{CheckGame();}catch(Exception){continue;}
                try{
                    Guid boot;
                    var texto=System.Text.Encoding.UTF8.GetString(Read("shell cat /proc/sys/kernel/random/boot_id")).Trim();
                    if(Guid.TryParse(texto,out boot)&&boot!=Guid.Empty){
                        if(arranques.Contains(boot))continue;
                        arranques.Add(boot);
                    }
                }catch(Exception){ /* Sin identificador, conservar la opción. */ }
                juegos.Add(serial);
            }
            if(juegos.Count==0)throw new Exception("ADB conectado. Abre Clash Royale en primer plano en MuMu y pulsa Iniciar.");
            disponibles=juegos;
        }
        destinoAdb="";
        return disponibles.ToArray();
    }
    static string ElegirInstancia(string[] opciones){
        if(opciones.Length==1)return opciones[0];
        using(var ventana=new Form{Text="AlexClash · Elegir instancia",ClientSize=new Size(400,145),
            StartPosition=FormStartPosition.CenterScreen,FormBorderStyle=FormBorderStyle.FixedDialog,MaximizeBox=false}){
            var lista=new ComboBox{Left=16,Top=50,Width=365,DropDownStyle=ComboBoxStyle.DropDownList};
            lista.Items.AddRange(opciones);
            var aceptar=new Button{Text="Conectar",Left=271,Top=95,Width=110,Enabled=false,DialogResult=DialogResult.OK};
            lista.SelectedIndexChanged+=(s,e)=>aceptar.Enabled=lista.SelectedIndex>=0;
            ventana.Controls.AddRange(new Control[]{new Label{Text="Elige la conexión ADB de MuMu con Clash Royale",Left=16,Top=17,Width=370},lista,aceptar,
                new Button{Text="Cancelar",Left=151,Top=95,Width=110,DialogResult=DialogResult.Cancel}});
            return ventana.ShowDialog()==DialogResult.OK?(string)lista.SelectedItem:null;
        }
    }
    internal static string[] Dispositivos(byte[] salida){
        return System.Text.Encoding.UTF8.GetString(salida).Split(new[]{'\n'},StringSplitOptions.RemoveEmptyEntries)
            .Select(l=>l.Trim().Split(new[]{'\t',' '},StringSplitOptions.RemoveEmptyEntries))
            .Where(a=>a.Length==2&&a[1]=="device"&&System.Text.RegularExpressions.Regex.IsMatch(a[0],@"^[a-zA-Z0-9_.:-]+$"))
            .Select(a=>a[0]).ToArray();
    }
    byte[] EjecutarAdb(string args,string programa=null){
        using(var p=Process.Start(new ProcessStartInfo(programa??adb,args){UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true}))
        using(var stream=new MemoryStream()){
            var copy=p.StandardOutput.BaseStream.CopyToAsync(stream);
            var err=p.StandardError.ReadToEndAsync();
            if(!p.WaitForExit(8000)){p.Kill();throw new Exception("ADB agotó el tiempo de espera.");}
            if(!copy.Wait(3000)||p.ExitCode!=0)throw new Exception("ADB: "+err.Result);
            return stream.ToArray();
        }
    }
    string CheckGame(){
        string dump=System.Text.Encoding.UTF8.GetString(Read("shell dumpsys window"));
        if(!dump.Split(new[]{'\n'},System.StringSplitOptions.None).Any(l=>(l.Contains("mCurrentFocus=")||(!dump.Contains("mCurrentFocus=")&&l.Contains("mFocusedApp=")))&&l.Contains("com.supercell.clashroyale/")))
            throw new Exception("No se confirmó Clash Royale en primer plano. Revisa ADB y el dispositivo.");
        return dump;
    }
    Color Pixel(int x,int y){return frame.GetPixel(x*frame.Width/900,y*frame.Height/1600);}
    bool Red(int x,int y){
        Color c=Pixel(x,y);return c.R>165&&c.R-c.G>85&&c.R-c.B>65;
    }
    int Energy(Ejemplo a,Ejemplo b){
        var line=new bool[100];
        for(int i=0;i<100;i++){
            int x=a.x+(b.x-a.x)*(2*i+1)/200;
            int y=a.y+(b.y-a.y)*i/100;
            int count=0;
            for(int j=-3;j<=3;j++){
                Color c=Pixel(x,y+j);
                if(Estrategia.Morado(c.R,c.G,c.B))count++;
            }
            line[i]=count>=4;
        }
        return Estrategia.Reserva(line);
    }
    async Task Run(bool loop){
        if(busy)return;
        bool auto=automatico.Checked;
        bool use=tactica.Checked;
        Red red=use&&ia.Checked?new Red():null;
        var left=examples.LastOrDefault(e=>e.tipo=="Inicio barra");
        var right=examples.LastOrDefault(e=>e.tipo=="Fin barra");
        if(!auto&&loop&&use&&(left==null||right==null||right.x-left.x<300||left.y<1450||right.y<1450||Math.Abs(left.y-right.y)>25||Math.Max(left.y,right.y)>1595||!examples.Any(e=>e.tipo=="Carta"&&e.coste>0))){
            info.Text="Guarda cartas con rol y coste. Marca Inicio barra y Fin barra en los extremos izquierdo y derecho de la barra de elixir, a la misma altura.";return;
        }
        if(string.IsNullOrEmpty(adb)){
            adb=File.Exists(chosenAdb)?chosenAdb:BuscarAdb();
            if(adb==null){info.Text="ADB no encontrado. Instala Android Platform Tools o selecciona adb.exe.";return;}
        }
        if(!auto&&loop&&(!examples.Any(a=>a.tipo=="Carta")||!examples.Any(a=>a.tipo=="Referencia"))){
            info.Text="Enseña una referencia de batalla y al menos una carta.";return;
        }
        anterior=new int[6];objetivo=0;
        automatico.Enabled=false;busy=true;active=loop;selected=-1;int id=++epoch;
        start.Text=loop?"Detener":"Capturando…";ia.Enabled=tactica.Enabled=rol.Enabled=coste.Enabled=menu.Enabled=mode.Enabled=false;
        bool manualRanked=Ranked&&!examples.Any(a=>a.tipo=="Clasificatoria");
        bool nav=menu.Checked&&!manualRanked;
        try{
            var opciones=await Task.Run(()=>ConectarMuMu());
            if(id!=epoch)return;
            var elegido=ElegirInstancia(opciones);
            if(elegido==null)return;
            destinoAdb="-s "+elegido+" ";
            if(id!=epoch)return;
            info.Text="ADB conectado "+destinoAdb.Substring(3).Trim();
            var rival=new LecturaRival();var reloj=Stopwatch.StartNew();int vacias=0;
            double nextIdle=0;bool greeted=false;int contra=0;var ventana=Stopwatch.StartNew();
            int missed=0,repeat=0;string last="",anteriorMenu="";
            do{
                byte[] bytes=null;
                for(int intento=0;intento<3;intento++){
                    try{
                        bytes=await Task.Run(()=>{CheckGame();return Read("exec-out screencap -p");});
                        if(bytes.Length<24||bytes[0]!=137||bytes[1]!=80)throw new IOException("Captura incompleta.");
                        break;
                    }catch(Exception error){
                        if(id!=epoch)return;
                        if(intento==2)throw;
                        info.Text="Captura en pausa. Reintentando… "+error.Message;
                        anteriorMenu="";registro.Interrumpir();
                        await Task.Delay(800*(intento+1));
                        if(id!=epoch)return;
                    }
                }
                if(id!=epoch)return;
                using(var ms=new MemoryStream(bytes))using(var img=new Bitmap(ms)){
                    if(Math.Abs(img.Width/(double)img.Height-0.5625)>0.012)throw new Exception("Configura una pantalla 9:16 vertical, por ejemplo 900 × 1600.");
                    var old=frame;screen.Image=frame=new Bitmap(img);if(old!=null)old.Dispose();
                }
                if(loop)ComprobarAvisos();
                string nombres="";
                var disponibles=auto?ManoAuto(out nombres):examples;
                int estimado=auto?Barra():-1;
                bool arena=auto&&disponibles.Count>=2&&estimado>=0;
                if(UpdateHand!=null&&auto){
                    string[] labels=xs.Select(x=>{int k=Reconocer(x);return k<0?"?":vision.datos[k][0]+" ("+vision.datos[k][1]+")";}).ToArray();
                    UpdateHand(arena?frame:null,labels,arena?estimado:-1,arena&&use?rival.Elixir:-1);
                }
                if(!loop){
                    LeerTorres(false);
                    info.Text=auto?"Cartas: "+nombres+" · Elixir: "+(estimado<0?"?":estimado.ToString()):"Captura lista. Elige qué enseñar y pulsa la imagen.";
                    return;
                }
                var matches=examples.Where(a=>(a.tipo=="Referencia"||a.tipo=="Batalla"||a.tipo=="Volver")&&Decision.Error(a.muestra,Mark(a.x,a.y))<15).ToList();
                if(auto){
                    matches.Clear();
                    var boton=arena?null:MenuAuto();
                    if(!arena&&boton!=null&&boton.tipo=="Batalla"&&Ranked)boton=null;
                    if(!arena&&boton==null&&nav&&(Bilingual||Ranked)){
                        var learned=examples.LastOrDefault(a=>(a.tipo==(Ranked?"Clasificatoria":"Batalla")||(Bilingual&&a.tipo=="Volver"))&&Decision.Error(a.muestra,Mark(a.x,a.y))<10);
                        if(learned!=null)boton=new Ejemplo(learned.tipo=="Volver"?"Volver":"Batalla",learned.x,learned.y,null);
                    }
                    if(arena)registro.Arena();
                    else if(boton!=null&&boton.tipo=="Volver"){
                        string resultado=registro.Final(LeerGanador());
                        if(resultado!=null){
                            greeted=false;MostrarBalance(resultado);
                            rival=new LecturaRival();contra=0;if(red!=null)red.Reiniciar();
                            if(Finished!=null&&Finished())return;
                            if(anteriorMenu=="Volver"&&resultado!="Dudosa"&&registro.Repetir){
                                boton.x-=282;
                                boton.tipo="Repetir";
                                anteriorMenu="Repetir";
                            }
                        }
                    }else registro.Interrumpir();
                    if(!nav||(StopPending!=null&&StopPending()))boton=null;
                    if(boton!=null&&anteriorMenu==boton.tipo)matches.Add(boton);
                    anteriorMenu=boton==null?"":boton.tipo;
                }
                string cmd="",action="",destinoPanel="";
                bool enBatalla=arena||matches.Any(a=>a.tipo=="Referencia");
                if(enBatalla)vacias=0;
                else if(++vacias==8||matches.Any(m=>m.tipo=="Volver"||m.tipo=="Batalla"||m.tipo=="Repetir")){
                    rival=new LecturaRival();seguimiento.Text="Esperando partida";
                }
                if(enBatalla){var prevHp=anterior;LeerTorres(true);rival.TorresPropias(anterior,prevHp);}else{if(red!=null)red.Reiniciar();contra=0;anterior=new int[6];objetivo=0;vida.Text="Sin referencia de batalla";}
                if(enBatalla){
                    int slot;Ejemplo pick;
                    if(use){
                        int energy=auto?estimado:Energy(left,right);
                        string reason;
                        var ladoI=Amenaza.Buscar(Red,60);
                        var ladoD=Amenaza.Buscar(Red,470);
                        int izq=ladoI.fuerza,der=ladoD.fuerza;
                        if(auto){
                            rival.Observar(reloj.Elapsed.TotalSeconds,disponibles,ladoI,ladoD,(x,y)=>Patch(x,y,45,45));
                            seguimiento.Text=rival.Resumen;
                        }
                        bool avanzada=auto&&red!=null;
                        if(avanzada&&izq>0&&der>0){
                            if(rival.Vulnerable<0)izq++;else if(rival.Vulnerable>0)der++;
                            if(izq==der){if(ladoI.y>=ladoD.y)izq++;else der++;}
                        }
                        if(ventana.ElapsedMilliseconds>(avanzada&&rival.Ritmo>1?5500:8500))contra=0;
                        pick=Estrategia.Plan(disponibles,Enumerable.Range(0,4).Select(Card).ToArray(),energy,
                            izq,der,out slot,out reason,contra,red,objetivo,auto?rival:null);
                        if(avanzada)Estrategia.Colocar(pick,ladoI,ladoD,izq.CompareTo(der)*-1);
                        else if(pick!=null&&pick.area)(izq>=der?ladoI:ladoD).Apuntar(pick);
                        if(pick!=null&&!pick.area&&pick.rol=="Defensa"&&izq!=der&&(!avanzada||!pick.esEdificio)){
                            contra=izq>der?-1:1;ventana.Restart();
                        }else if(pick!=null&&pick.rol=="Ataque")contra=0;
                        if(pick!=null&&pick.rol=="Ataque"&&objetivo!=0&&!reason.StartsWith("Contraataque")&&pick.x!=450&&(pick.x<450)!=(objetivo<0))pick.x=899-pick.x;
                        action=(red==null?"":"IA · ")+reason+" · elixir "+(energy<0?"?":energy.ToString());
                    }else pick=Decision.Elegir(disponibles,Enumerable.Range(0,4).SelectMany(Card).ToArray(),out slot);
                    if(pick!=null){
                        cmd="swipe "+PointText(xs[slot],1424)+" "+PointText(pick.x,pick.y)+" 200";
                        destinoPanel=PointText(pick.x,pick.y);if(!Drag)cmd="tap "+PointText(xs[slot],1424);
                        action=(pick.nombre??("Carta "+(slot+1)))+" → "+(pick.x<450?"izq":"der")+" ("+pick.x+", "+pick.y+") · "+action;
                    }
                }else if(nav&&matches.Count>0&&matches.All(a=>a.tipo==matches[0].tipo)){
                    contra=0;var b=matches[0];cmd="tap "+PointText(b.x,b.y);action=b.tipo;
                }
                if(arena&&cmd==""&&reloj.Elapsed.TotalSeconds>=nextIdle){
                    if(Emote&&!greeted){
                        greeted=true;cmd="tap "+PointText(88,1365);action="Emote de inicio";
                        nextIdle=reloj.Elapsed.TotalSeconds+15;
                    }else if(Idle){
                        cmd="tap "+PointText(xs[0],1424);action="Toque de espera";
                        nextIdle=reloj.Elapsed.TotalSeconds+15;
                    }
                }
                if(cmd!=""){
                    repeat=cmd==last?repeat+1:1;last=cmd;

                    if(repeat>3&&action!="Toque de espera")throw new Exception("Acción repetida sin cambio. Comprueba el perfil.");
                    missed=0;
                    await Task.Run(()=>CheckGame());
                    if(id!=epoch)return;
                    await Task.Run(()=>Read("shell input "+cmd));
                    if(id!=epoch)return;
                    if(action=="Emote de inicio"){
                        await Task.Delay(200);if(id!=epoch)return;
                        await Task.Run(()=>{CheckGame();Read("shell input tap "+PointText(710,1195));});
                        if(id!=epoch)return;
                    }
                    if(!Drag&&destinoPanel!=""){
                        await Task.Delay(140);
                        if(id!=epoch)return;
                        await Task.Run(()=>Read("shell input tap "+destinoPanel));
                        if(id!=epoch)return;
                    }
                    info.Text="Orden enviada: "+action+". Esc para detener.";
                }else{
                    if(manualRanked&&!arena)info.Text="Lector activo. Inicia la partida en MuMu o calibra Clasificatoria en Android / ADB.";
                    else info.Text=action==""?"Esperando pantalla o carta conocida.":action;
                    if(arena||manualRanked)missed=0;else if(++missed>=20)throw new Exception("No se reconoce la pantalla. Se detuvo sin enviar más órdenes.");
                }
                await Task.Delay(Fast?(cmd==""?650:1400):(cmd==""?1200:2500));
            }while(id==epoch);
        }catch(Exception ex){if(id==epoch)info.Text=ex.Message;}
        finally{busy=active=false;if(!IsDisposed){automatico.Enabled=true;start.Enabled=tactica.Enabled=rol.Enabled=coste.Enabled=mode.Enabled=menu.Enabled=true;mode.Enabled=!auto;ia.Enabled=tactica.Checked;start.Text="Iniciar automático";}}
    }
    string PointText(int x,int y){return (x*frame.Width/900)+" "+(y*frame.Height/1600);}
}
