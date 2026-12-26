using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Net;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Web.Script.Serialization;
using Obj=System.Collections.Generic.Dictionary<string,object>;

partial class Dashboard {
    internal static object Get(object item,string key){
        var d=item as Obj;object value;return d!=null&&d.TryGetValue(key,out value)?value:null;
    }
    static string S(object item,string key){return Convert.ToString(Get(item,key));}
    static int N(object item,string key){int n;return int.TryParse(S(item,key),out n)?n:0;}
    static object[] A(object item,string key){return Get(item,key) as object[]??new object[0];}
    static object Parse(string json){return new JavaScriptSerializer().DeserializeObject(json);}
    class Client:WebClient{
        protected override WebRequest GetWebRequest(Uri u){
            var r=(HttpWebRequest)base.GetWebRequest(u);r.Timeout=12000;r.ReadWriteTimeout=12000;r.AllowAutoRedirect=false;return r;
        }
    }
    static object Request(string route,string key){
        using(var wc=new Client()){
            wc.Headers["Authorization"]="Bearer "+key;
            wc.Encoding=System.Text.Encoding.UTF8;
            return Parse(wc.DownloadString("https://api.clashroyale.com/v1/"+route));
        }
    }
    string token=Environment.GetEnvironmentVariable("ALEXCLASH_API_TOKEN")??"";
    string note="Conecta la API oficial o consulta tus registros locales.",region="global",filter="";
    bool syncing,pathMode;
    int offset;
    object[] battles=new object[0],players=new object[0];
    readonly Dictionary<int,Bitmap> art=new Dictionary<int,Bitmap>();
    readonly List<Deck> decks=new List<Deck>();
    class Deck{
        public object[] cards;
        public int games,wins;
        public string source;
        public string Key{get{return String.Join(";",cards.Select(c=>N(c,"id")).OrderBy(x=>x));}}
        public string Url{get{return "https://link.clashroyale.com/en/?clashroyale://copyDeck?deck="+String.Join(";",cards.Select(c=>N(c,"id")));}}
    }
    void AddDeck(object[] cards,string label,int games,int wins){
        if(cards.Length!=8||cards.Any(c=>N(c,"id")<=0))return;
        var d=new Deck{cards=cards,source=label,games=games,wins=wins};
        var found=decks.FirstOrDefault(a=>a.Key==d.Key);
        if(found==null)decks.Add(d);
        else{found.games+=games;found.wins+=wins;}
    }
    void LoadBattles(object[] list,object[] current){
        battles=list;decks.Clear();AddDeck(current,"Mazo actual",0,0);
        foreach(var b in list){
            var a=A(b,"team").FirstOrDefault();var r=A(b,"opponent").FirstOrDefault();
            if(a==null||r==null)continue;
            int delta=N(a,"crowns")-N(r,"crowns");
            AddDeck(A(a,"cards"),"Tus partidas",1,delta>0?1:0);
            AddDeck(A(r,"cards"),"Rivales",1,delta<0?1:0);
        }
        decks.Sort((a,b)=>b.wins.CompareTo(a.wins)!=0?b.wins.CompareTo(a.wins):b.games.CompareTo(a.games));
    }
    async Task Images(){
        var all=decks.SelectMany(d=>d.cards).GroupBy(c=>N(c,"id")).Select(a=>a.First()).ToArray();
        for(int i=0;i<all.Length&&!IsDisposed;i+=6){
            await Task.WhenAll(all.Skip(i).Take(6).Select(async c=>{
                int id=N(c,"id");Uri u;
                if(art.ContainsKey(id)||!Uri.TryCreate(S(Get(c,"iconUrls"),"medium"),UriKind.Absolute,out u)||u.Scheme!="https"||!u.Host.EndsWith(".clashroyale.com"))return;
                try{
                    byte[] data=await Task.Run(()=>{using(var wc=new Client())return wc.DownloadData(u);});
                    if(IsDisposed)return;
                    using(var ms=new MemoryStream(data))using(var im=new Bitmap(ms))art[id]=new Bitmap(im,96,116);
                }catch(WebException){}catch(ArgumentException){}
            }));
            Invalidate();
        }
    }
    async void Sync(){
        if(syncing)return;
        if(token.Length==0){KeyDialog();if(token.Length==0)return;}
        bool board=page==3,meta=page==5;
        string key=token,who=tag.TrimStart('#').ToUpperInvariant(),loc=region;
        if(!board&&!meta&&(who.Length<3||!who.All(char.IsLetterOrDigit))){note="Edita tu Player TAG en Control antes de actualizar.";Invalidate();return;}
        syncing=true;note="Consultando la API oficial…";Invalidate();
        try{
            var route="players/%23"+who;
            if(board||meta){
                var ladder=pathMode?"/pathoflegend/players":"/rankings/players";
                var result=await Task.Run(()=>Request("locations/"+loc+ladder+"?limit=100",key));
                players=A(result,"items");
                if(meta){
                    var top=new List<object[]>();
                    foreach(var p in players.Take(8)){
                        if(IsDisposed)return;
                        string path="players/"+Uri.EscapeDataString(S(p,"tag"));
                        var profileData=await Task.Run(()=>Request(path,key));
                        top.Add(A(profileData,"currentDeck"));
                    }
                    decks.RemoveAll(d=>d.source.StartsWith("Top "));
                    for(int i=0;i<top.Count;i++)AddDeck(top[i],"Top "+(i+1)+" · "+loc,0,0);
                }
                note=meta?"Mazos actuales de los primeros 8 jugadores · "+loc:players.Length+" jugadores · "+loc;
            }else{
                var info=await Task.Run(()=>Request(route,key));
                var list=await Task.Run(()=>Request(route+"/battlelog",key)) as object[];
                if(who!=tag.TrimStart('#').ToUpperInvariant())return;
                cups=S(info,"trophies");Save();
                if(cups.Length>0)File.AppendAllText(Path.Combine(dir,"copas.csv"),DateTime.Now.ToString("s")+","+cups+Environment.NewLine);
                LoadBattles(list??new object[0],A(info,"currentDeck"));
                note=S(info,"name")+"   ·   "+cups+" trofeos   ·   "+battles.Length+" batallas recientes";
            }
            offset=0;Log(note);
            if(!board)await Images();
        }catch(WebException ex){
            var resp=ex.Response as HttpWebResponse;
            note=resp==null?"Comprueba la conexión.":"API "+(int)resp.StatusCode+" · Revisa TAG, token, IP autorizada y región.";
            if(resp!=null)resp.Close();Log(note);
        }catch(Exception){note="No se pudo procesar la respuesta de la API.";Log(note);}
        finally{syncing=false;Invalidate();}
    }
    void KeyDialog(){
        using(var f=new Form{Text="Clave de developer.clashroyale.com · solo en memoria",ClientSize=new Size(540,115),StartPosition=FormStartPosition.CenterParent}){
            var t=new TextBox{UseSystemPasswordChar=true,Bounds=new Rectangle(16,18,505,32)};
            var b=new Button{Text="Usar en esta sesión",Bounds=new Rectangle(298,60,224,36),DialogResult=DialogResult.OK};
            f.Controls.AddRange(new Control[]{t,b});f.AcceptButton=b;
            if(f.ShowDialog(this)==DialogResult.OK){token=t.Text.Trim();note=token==""?"Clave retirada.":"Clave en memoria. Pulsa Actualizar.";}
        }
    }
    void CardRow(object[] items,int x,int y,int step){
        foreach(var item in items.Take(8)){
            Bitmap im;
            if(art.TryGetValue(N(item,"id"),out im))g.DrawImage(im,x,y,step-5,78);
            else{Box(x,y,step-5,78,"201829","65355D");T(S(item,"name").Split(new[]{' '},System.StringSplitOptions.None)[0],x,y+23,step-5,12,white,true,true);}
            x+=step;
        }
    }
    void Pager(int count,int per){
        int max=Math.Max(0,(count-1)/per);offset=Math.Min(max,Math.Max(0,offset));
        Btn("‹",1300,916,65,42,()=>offset=Math.Max(0,offset-1));
        T((offset+1)+" / "+(max+1),1370,923,98,16,white,true,true);
        Btn("›",1470,916,65,42,()=>offset=Math.Min(max,offset+1));
    }
    void Online(){
        Box(325,134,1246,845);
        T(note,345,157,742,16,cyan,true);
        Btn("Clave API",1100,148,180,44,KeyDialog);
        Btn(syncing?"Cargando…":page==5?"Actualizar meta":"Actualizar",1296,148,240,44,Sync,true);
        if(page==1){
            T(cups+"   ★",355,230,530,42,white,true);T("Jugador   "+tag,357,300,700,20);
            Btn("Registrar manualmente",355,362,298,46,()=>Edit("Trofeos",cups,s=>{int k;if(int.TryParse(s,out k)&&k>=0){cups=k.ToString();File.AppendAllText(Path.Combine(dir,"copas.csv"),DateTime.Now.ToString("s")+","+cups+Environment.NewLine);}}));
            var path=Path.Combine(dir,"copas.csv");if(File.Exists(path))ListRows(File.ReadAllLines(path).Reverse(),445);
        }else if(page==2){
            if(battles.Length==0){T("RESULTADOS LOCALES  /  VISIÓN",350,218,660,17,muted,true);ListRows(rows.Reverse(),270);return;}
            Pager(battles.Length,4);int y=213;
            foreach(var b in battles.Skip(offset*4).Take(4)){
                var a=A(b,"team").FirstOrDefault();var r=A(b,"opponent").FirstOrDefault();
                int l=N(a,"crowns"),v=N(r,"crowns");
                Box(345,y,1198,159);
                T(l>v?"VICTORIA":l<v?"DERROTA":"EMPATE",364,y+8,160,15,l>v?green:red,true);
                T(S(a,"name")+"     "+l+"   –   "+v+"     "+S(r,"name"),553,y+6,770,18,white,true,true);
                T(S(b,"battleTime").Split(new[]{'.'},System.StringSplitOptions.None)[0],1330,y+9,190,14,muted);
                CardRow(A(a,"cards"),367,y+54,68);CardRow(A(r,"cards"),975,y+54,68);y+=171;
            }
        }else if(page==3){
            Btn(pathMode?"Camino de leyendas":"Trofeos",1070,210,317,42,()=>{if(syncing)return;pathMode=!pathMode;players=new object[0];Sync();});
            Btn("Región · "+region,350,210,260,42,()=>Edit("global o ID numérico de ubicación",region,s=>{if(!syncing&&(s=="global"||s.Length>0&&s.All(char.IsDigit))){region=s;players=new object[0];Sync();}}));
            Btn("Buscar   "+filter,628,210,420,42,()=>Edit("Nombre o TAG · vacío para todos",filter,s=>{filter=s;offset=0;}));
            if(players.Length==0){T("LOCAL   /   DÍAS POR VICTORIAS",352,275,880,16,muted,true);ListRows(rows.Where(s=>s.Length>10).GroupBy(s=>s.Substring(0,10)).OrderByDescending(a=>a.Count(s=>s.EndsWith(",Victoria"))).Select(a=>a.Key+"     "+Partidas.Resumen(a.ToArray())),319);return;}
            var results=players.Where(p=>(S(p,"name")+S(p,"tag")).IndexOf(filter,StringComparison.OrdinalIgnoreCase)>=0).ToArray();
            Pager(results.Length,12);int y=276;
            foreach(var p in results.Skip(offset*12).Take(12)){
                Box(350,y,1180,46);T("#"+S(p,"rank"),372,y+9,120,18,pink,true);
                T(S(p,"name"),502,y+9,360,18,white,true);T(S(Get(p,"clan"),"name"),912,y+9,340,17,muted);
                T((pathMode?S(p,"eloRating"):S(p,"trophies"))+"  ★",1320,y+9,175,18,green,true);y+=52;
            }
        }else{
            Btn("Simulador",350,208,214,42,()=>{if(!running)using(var f=new AlexClash())f.ShowDialog(this);else note="Detén el bot para simular.";});
            T("Victorias de tu historial y mazos del ranking   ·   Muestra reciente",597,215,941,16,muted);
            Pager(decks.Count,6);int y=265;
            if(decks.Count==0)T("Actualiza Batallas con tu TAG o pulsa Actualizar meta con tu clave API.",357,319,1100,19);
            foreach(var d in decks.Skip(offset*6).Take(6)){
                Box(345,y,1190,98);CardRow(d.cards,360,y+10,77);
                T(d.source,992,y+13,280,16,white,true);
                T(d.games>0?d.wins+" de "+d.games+" victorias":"Sin partidas en la muestra",992,y+48,297,15,green);
                Btn("Copiar al juego",1300,y+6,216,39,()=>Process.Start(new ProcessStartInfo(d.Url){UseShellExecute=true}));
                Btn("Simular mazo",1300,y+51,216,39,()=>{
                    if(running){note="Detén el bot para simular.";return;}
                    if(d.cards.Any(c=>N(c,"elixirCost")<1||N(c,"elixirCost")>10)){note="La API no indicó costes válidos para este mazo.";return;}
                    using(var f=new AlexClash(String.Join(", ",d.cards.Select(c=>S(c,"name")+":"+N(c,"elixirCost")))))f.ShowDialog(this);
                });y+=106;
            }
        }
    }
}
