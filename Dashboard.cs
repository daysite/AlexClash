using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;
using System.Linq;
using System.Collections.Generic;
using System.IO;

class Dashboard:Form {
    readonly string dir=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"AlexClash");
    readonly List<string> log=new List<string>();
    readonly List<Tuple<Rectangle,Action>> links=new List<Tuple<Rectangle,Action>>();
    readonly bool[] opt={false,false,true,true,true,true,true,false};
    readonly string[] tabs={"CONTROL","TROFEOS","BATALLAS","RANKING","LOGS","MAZOS"};
    readonly string[] settings={"Permitir Batalla y Volver","Ciclo rápido","Estrategia por elixir y presión","IA local recurrente","Arrastrar cartas","Mostrar imágenes de la mano","Registrar cambios de mano","Aviso sonoro al terminar"};
    Vivo live;
    string tag="#",cups="—",last="Esperando lectura",hand="",profile;
    string[] rows=new string[0],cards=new string[4];
    int limit=20,dayCount,page,energy=-1;
    double enemy=-1;
    bool running,after;
    DateTime started;
    Bitmap[] pics=new Bitmap[4];
    Bitmap logo;
    Graphics g;
    float scale=1;
    int dx,dy;
    const string white="F4F5FA",muted="A0A9BC",green="26DEAF",red="FF666A",edge="2C303B",pink="F45BBC",cyan="51CBFA";
    static Color C(string hex){return ColorTranslator.FromHtml("#"+hex);}
    public Dashboard(){
        Text="AlexClash   /   Control de bot   •   4.1";
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath)??SystemIcons.Application;
        using(var stream=typeof(Dashboard).Assembly.GetManifestResourceStream("Marca.png"))using(var img=new Bitmap(stream))logo=new Bitmap(img);
        BackColor=C("090A10"); DoubleBuffered=ResizeRedraw=KeyPreview=true;
        MinimumSize=new Size(900,575);StartPosition=FormStartPosition.CenterScreen;
        var area=Screen.PrimaryScreen.WorkingArea;
        ClientSize=new Size(Math.Min(1600,area.Width-28),Math.Min(1000,area.Height-60));
        profile=Path.Combine(dir,"panel.txt");
        try{
            Directory.CreateDirectory(dir);
            if(File.Exists(profile)){
                var p=File.ReadAllLines(profile);
                if(p.Length>=4){tag=p[0];cups=p[1];limit=Math.Max(1,Math.Min(999,int.Parse(p[2])));
                    for(int i=0;i<opt.Length&&i<p[3].Length;i++)opt[i]=p[3][i]=='1';}
            }
        }catch(Exception e){Log(e.Message);}
        RefreshStats();
        Log("Panel preparado · conecta Android por ADB.");
        Log("Abre Android para comprobar la captura.");
        var clock=new Timer{Interval=1000};
        clock.Tick+=(s,e)=>{if(running)Invalidate();};clock.Start();
        FormClosed+=(s,e)=>{clock.Dispose();Stop();logo.Dispose();ClearImages();};
        KeyDown+=(s,e)=>{if(e.KeyCode==Keys.Escape)Stop();};
        MouseMove+=(s,e)=>Cursor=Hit(e)==null?Cursors.Default:Cursors.Hand;
        MouseClick+=(s,e)=>{var a=Hit(e);if(a!=null&&e.Button==MouseButtons.Left){try{a.Item2();}catch(Exception ex){MessageBox.Show(ex.Message);}Invalidate();}};
    }
    Tuple<Rectangle,Action> Hit(MouseEventArgs e){return links.LastOrDefault(a=>a.Item1.Contains((int)((e.X-dx)/scale),(int)((e.Y-dy)/scale)));}
    void Save(){
        try{File.WriteAllLines(profile,new[]{tag,cups,limit.ToString(),String.Concat(opt.Select(x=>x?"1":"0"))});}
        catch(Exception e){Log(e.Message);}
    }
    void RefreshStats(){
        try{
            var f=Path.Combine(dir,"partidas-4.0.csv");
            rows=File.Exists(f)?File.ReadAllLines(f):new string[0];
            dayCount=rows.Count(x=>x.StartsWith(DateTime.UtcNow.ToString("yyyy-MM-dd")));
        }catch(Exception e){Log(e.Message);}
    }
    void Log(string s){
        log.Add(DateTime.Now.ToString("HH:mm:ss")+"   "+s);
        if(log.Count>500)log.RemoveAt(0);
        if(s.StartsWith("Orden enviada"))last=s.Substring(15);
        Invalidate();
    }
    void ClearImages(){for(int i=0;i<4;i++){if(pics[i]!=null)pics[i].Dispose();pics[i]=null;}}
    void Frame(Bitmap frame,string[] labels,int own,double rival){
        ClearImages();energy=own;enemy=rival;
        cards=frame==null?new string[4]:labels;
        string now=String.Join(" · ",cards);
        if(now!=hand&&frame!=null&&opt[6])Log("[VISIÓN] "+now);
        hand=frame==null?"":now;
        if(frame!=null&&opt[5])for(int i=0;i<4;i++){
            pics[i]=new Bitmap(86,108);
            using(var cg=Graphics.FromImage(pics[i]))cg.DrawImage(frame,new Rectangle(0,0,86,108),
                new Rectangle((205+i*171)*frame.Width/900,1322*frame.Height/1600,144*frame.Width/900,184*frame.Height/1600),GraphicsUnit.Pixel);
        }
        Invalidate();
    }
    void Stop(){if(live!=null)live.Stop();}
    async void Start(){
        if(running)return;
        RefreshStats();
        if(dayCount>=limit){Log("Límite diario alcanzado.");return;}
        running=true;after=false;started=DateTime.Now;last="Buscando Android";
        try{
            using(live=new Vivo()){
                live.StopPending=()=>after;live.Report=Log;live.UpdateHand=Frame;
                live.Finished=()=>{RefreshStats();Log("Resultado estimado · "+rows.LastOrDefault());
                    if(opt[7])System.Media.SystemSounds.Asterisk.Play();
                    return after||dayCount>=limit;};
                Log("Iniciando lector visual…");
                await live.BeginPanel(opt);
            }
        }catch(Exception e){Log(e.Message);}
        finally{live=null;if(last=="Buscando Android")last="Esperando lectura";running=after=false;Frame(null,null,-1,-1);Log("Lector detenido.");}
    }
    void Edit(string title,string value,Action<string> set){
        using(var f=new Form{Text=title,ClientSize=new Size(360,110),StartPosition=FormStartPosition.CenterParent,BackColor=C("12141B")}){
            var t=new TextBox{Text=value,MaxLength=24,Bounds=new Rectangle(18,18,324,30),Font=new Font("Segoe UI",12)};
            var b=new Button{Text="Guardar",Bounds=new Rectangle(220,60,122,34),BackColor=C("DA2B36"),ForeColor=Color.White,FlatStyle=FlatStyle.Flat,DialogResult=DialogResult.OK};
            f.Controls.AddRange(new Control[]{t,b});f.AcceptButton=b;
            if(f.ShowDialog(this)==DialogResult.OK){set(t.Text.Trim());Save();}
        }
    }
    void Box(int x,int y,int w,int h,string fill="11131B",string line=edge,int radius=7){
        using(var p=new GraphicsPath()){
            int d=2*radius;
            p.AddArc(x,y,d,d,180,90);p.AddArc(x+w-d,y,d,d,270,90);p.AddArc(x+w-d,y+h-d,d,d,0,90);p.AddArc(x,y+h-d,d,d,90,90);p.CloseFigure();
            using(var b=new SolidBrush(C(fill)))g.FillPath(b,p);
            using(var pen=new Pen(C(line),1.5f))g.DrawPath(pen,p);
        }
    }
    void T(string s,int x,int y,int w,int size=16,string col=white,bool bold=false,bool center=false){
        using(var f=new Font("Segoe UI",size,bold?FontStyle.Bold:FontStyle.Regular,GraphicsUnit.Pixel))
        using(var b=new SolidBrush(C(col)))
        using(var fmt=new StringFormat{Alignment=center?StringAlignment.Center:StringAlignment.Near,LineAlignment=StringAlignment.Center,FormatFlags=StringFormatFlags.NoWrap,Trimming=StringTrimming.EllipsisCharacter})
            g.DrawString(s??"",f,b,new RectangleF(x,y,w,size+10),fmt);
    }
    void Link(int x,int y,int w,int h,Action a){links.Add(Tuple.Create(new Rectangle(x,y,w,h),a));}
    void Btn(string title,int x,int y,int w,int h,Action a,bool hot=false){
        Box(x,y,w,h,hot?"DC2733":"191D26",hot?red:edge);
        T(title,x+3,y+(h-26)/2,w-6,16,white,true,true);Link(x,y,w,h,a);
    }
    protected override void OnPaint(PaintEventArgs e){
        base.OnPaint(e);if(ClientSize.Width<1||ClientSize.Height<1)return;
        g=e.Graphics;links.Clear();scale=Math.Min(ClientSize.Width/1600f,ClientSize.Height/1000f);
        dx=(int)((ClientSize.Width-1600*scale)/2);dy=(int)((ClientSize.Height-1000*scale)/2);
        g.TranslateTransform(dx,dy);g.ScaleTransform(scale,scale);g.SmoothingMode=SmoothingMode.AntiAlias;
        using(var pen=new Pen(C("11121B"))){for(int i=0;i<1600;i+=50)g.DrawLine(pen,i,0,i,1000);for(int i=0;i<1000;i+=50)g.DrawLine(pen,0,i,1600,i);}
        Box(0,0,290,999,"0C0E14");
        g.DrawImage(logo,14,20,56,56);T("ALEXCLASH",80,31,210,24,white,true);T("V4.1",81,68,100,14,muted);
        Box(8,110,272,36,"211217","883038");T("PERFIL LOCAL",8,115,272,15,red,true,true);
        for(int i=0;i<6;i++){
            int n=i,y=162+i*63;bool on=page==i;
            Box(8,y,272,54,on?"2A1319":"101219",on?"E23942":edge);
            T("0"+(i+1),27,y+14,36,15,on?red:muted,true);T(tabs[i],70,y+13,174,17,on?white:muted,true);T("›",246,y+9,24,22);
            Link(8,y,272,54,()=>page=n);
        }
        g.DrawImage(logo,56,571,180,180);
        Btn("ANDROID   /   ADB",17,782,256,54,()=>{if(!running){using(var v=new Vivo())v.ShowDialog(this);RefreshStats();}else Log("Detén el lector antes de calibrar.");},true);
        Box(9,872,271,108);T(running?"●  ACTIVO   "+(DateTime.Now-started).ToString(@"mm\:ss"):"●  EN ESPERA",24,886,244,17,running?green:muted,true);
        T("Hoy   "+dayCount+" / "+limit+" partidas",24,918,245);T("Esc   ·   Detener",24,945,234,14,muted);
        T(page==0?"CONTROL DE BOT":tabs[page],325,36,440,24,white,true);
        T("[   VISIÓN   /   ADB   ]",774,42,216,15,muted,true);
        T("MODELO",1000,42,120,15,muted,true);
        Box(1100,36,218,42);T(opt[2]?(opt[3]?"Red recurrente":"Estratégico"):"Por referencia",1115,44,200);
        Box(1340,32,228,50,"0B1E1D","185749");T(energy>=0?"ARENA DETECTADA":running?"LEYENDO…":"SIN LECTURA",1340,44,228,15,green,true,true);
        using(var pen=new Pen(C(edge)))g.DrawLine(pen,325,112,1570,112);
        if(page==0)ControlPage();else Detail();
    }
    void ControlPage(){
        Box(325,134,610,360);T("▸ CONFIGURACIÓN"+(running?"   ·   Bloqueada durante la sesión":""),345,149,560,15,muted,true);
        for(int i=0;i<8;i++){
            int y=186+i*38,n=i;
            T(settings[i],345,y,495,17);Box(866,y,48,24,opt[i]?"DA2730":"272B36",edge,12);
            g.FillEllipse(opt[i]?Brushes.White:Brushes.Gray,opt[i]?891:869,y+3,18,18);
            Link(344,y-4,575,34,()=>{if(running)return;opt[n]=!opt[n];if(n==3&&opt[3])opt[2]=true;if(n==2&&!opt[2])opt[3]=false;Save();});
        }
        Box(325,512,610,333);T("▸ TELEMETRÍA DE SESIÓN",345,528,555,15,muted,true);
        T(cups+"  ★",345,563,190,29,white,true);T(Partidas.Resumen(rows),538,571,370,16,green,true);
        T("Partidas hoy (UTC)",345,622,250);T(dayCount+" / "+limit,685,622,120);
        Btn("Actualizar",800,616,115,40,RefreshStats);
        T("Player TAG",345,680,220);T(tag,546,680,250);
        Btn("Editar",800,672,115,40,()=>Edit("Player TAG",tag,s=>tag=s));
        T("Límite diario",345,738,240);
        Btn(limit.ToString(),800,730,115,40,()=>Edit("Límite diario · 1 a 999",limit.ToString(),s=>{int k;if(int.TryParse(s,out k)&&k>0&&k<1000)limit=k;else Log("Límite inválido.");}));
        Box(345,788,570,8,edge,edge,3);g.FillRectangle(Brushes.IndianRed,345,788,Math.Min(570,570*dayCount/limit),8);
        T("Resultados estimados por visión   ·   Trofeos manuales",345,807,570,15,muted);
        Btn(running?"EN CURSO":"▶  INICIAR BOT",325,864,195,48,Start,true);
        Btn(after?"Cancelar parada":"Parar al terminar",534,864,194,48,()=>{if(running){after=!after;Log(after?"Parada al detectar resultado.":"Parada cancelada.");}});
        Btn("■  Parar ahora",741,864,194,48,Stop);
        Box(961,134,610,161);T("▸ ELIXIR   /   LECTURA VISUAL",981,149,560,15,muted,true);
        T("ELIXIR DISPONIBLE",981,187,380,15,muted,true);T(energy<0?"— / 10":energy+" / 10",1454,181,111,21,pink,true);
        for(int i=0;i<10;i++){
            int x=982+i*57;Box(x,226,51,16,"201828","392941",3);
            if(i<energy)using(var b=new LinearGradientBrush(new Rectangle(x,226,51,16),C("AB55ED"),C(pink),0f))g.FillRectangle(b,x,226,51,16);
        }
        T("RIVAL ESTIMADO",981,254,192,15,muted,true);Box(1175,264,305,7,"201828","392941",3);
        if(enemy>=0)g.FillRectangle(Brushes.HotPink,1175,264,(int)(30.5*enemy),7);
        T(enemy<0?"—":enemy.ToString("0.0"),1495,254,70);
        Box(961,312,610,272);T("▸ MANO DETECTADA",981,327,550,15,muted,true);
        for(int i=0;i<4;i++){
            int x=982+i*140;
            Box(x,363,125,135,"171923",pink);
            if(pics[i]!=null)g.DrawImage(pics[i],x+24,370,77,96);
            else T("0"+(i+1),x,393,125,32,"65506F",true,true);
            T(cards[i]??"Sin señal",x+3,468,119,14,white,true,true);
        }
        T(hand==""?"Esperando cartas del dispositivo":hand,981,507,570,16,red);
        T(last,981,542,570,16,white,true);
        Box(961,602,610,378);T("▸ EVENT LOG   /   CONSOLA",981,616,550,15,muted,true);
        Box(982,652,568,309,"090B10");int line=0;
        foreach(string s in log.Skip(Math.Max(0,log.Count-13)))T(s,994,660+line++*22,545,14,s.Contains("Orden")?red:cyan);
    }
    void Detail(){
        Box(325,134,1246,845);T("▸ "+tabs[page]+(page==3?"   /   DÍAS POR VICTORIAS":"   /   LOCAL"),350,157,770,17,muted,true);
        if(page==1){
            T("Trofeos registrados     "+cups,350,218,670,26);
            Btn("Registrar trofeos",350,280,255,48,()=>Edit("Trofeos",cups,s=>{int k;if(int.TryParse(s,out k)&&k>=0){cups=k.ToString();File.AppendAllText(Path.Combine(dir,"copas.csv"),DateTime.Now.ToString("s")+","+cups+Environment.NewLine);}}),true);
            var path=Path.Combine(dir,"copas.csv");if(File.Exists(path))ListRows(File.ReadAllLines(path).Reverse(),360);
        }else if(page==2)ListRows(rows.Reverse(),214);
        else if(page==3)ListRows(rows.Where(s=>s.Length>10).GroupBy(s=>s.Substring(0,10)).OrderByDescending(a=>a.Count(s=>s.EndsWith(",Victoria"))).Select(a=>a.Key+"     "+Partidas.Resumen(a.ToArray())),214);
        else if(page==4){
            Btn("Exportar",1310,150,220,45,()=>{using(var d=new SaveFileDialog{FileName="AlexClash.txt"})if(d.ShowDialog()==DialogResult.OK)File.WriteAllLines(d.FileName,log);});
            ListRows(log.AsEnumerable().Reverse(),214);
        }else{
            T("Simulador local de mazos y ciclos de ocho cartas",350,212,1050,24);
            T("En Android, el lector identifica las cartas directamente desde la pantalla.",350,265,1120,18,muted);
            Btn("Abrir simulador",350,330,270,50,()=>{using(var a=new AlexClash())a.ShowDialog(this);},true);
        }
    }
    void ListRows(IEnumerable<string> lines,int y){
        foreach(var s in lines.DefaultIfEmpty("Aún no hay registros.").Take((960-y)/30)){T(s.Replace(",","    "),351,y,1190,17,cyan);y+=30;}
    }
}
