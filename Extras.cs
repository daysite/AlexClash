using System;
using System.IO;
using System.IO.Pipes;
using System.Diagnostics;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Linq;
using System.Web.Script.Serialization;

partial class Dashboard {
    bool extras;
    readonly string[] advanced={"Clasificatoria · inicio calibrado","Toques de espera en la mano","Emote al inicio de la partida","Menús ES / EN y referencias guardadas","Discord Rich Presence"};
    NamedPipeClientStream discord;
    void Advanced(){
        for(int i=0;i<advanced.Length;i++){
            int n=i+8,y=188+i*43;
            T(advanced[i],345,y,500,17);Box(866,y,48,24,opt[n]?"DA2730":"272B36",edge,12);
            g.FillEllipse(opt[n]?System.Drawing.Brushes.White:System.Drawing.Brushes.Gray,opt[n]?891:869,y+3,18,18);
            Link(344,y-4,575,34,()=>{if(running)return;opt[n]=!opt[n];if(opt[8])opt[0]=true;Save();});
        }
        T("Gemas   /   Pausa antes de una posible compra",345,409,565,16,green,true);
        T("Calibra los botones en Android / ADB con detección desactivada.",345,445,568,15,muted);
    }
    static void Send(NamedPipeClientStream stream,int code,object obj){
        var data=Encoding.UTF8.GetBytes(new JavaScriptSerializer().Serialize(obj));
        var writer=new BinaryWriter(stream);
        writer.Write(code);writer.Write(data.Length);writer.Write(data);writer.Flush();
    }
    async void Presence(DateTime session){
        string id=Environment.GetEnvironmentVariable("ALEXCLASH_DISCORD_ID");
        if(String.IsNullOrEmpty(id)||!id.All(char.IsDigit)){Log("Discord requiere ALEXCLASH_DISCORD_ID.");return;}
        try{
            var pipe=await Task.Run(()=>{
                for(int i=0;i<10;i++){
                    var p=new NamedPipeClientStream(".","discord-ipc-"+i,PipeDirection.InOut,PipeOptions.Asynchronous);
                    try{
                        p.Connect(150);
                        Send(p,0,new{v=1,client_id=id});
                        var read=Task.Run(()=>{var r=new BinaryReader(p);if(r.ReadInt32()!=1)return false;
                            int n=r.ReadInt32();return n>0&&n<65536&&Encoding.UTF8.GetString(r.ReadBytes(n)).Contains("READY");});
                        if(!read.Wait(2000)||!read.Result){p.Dispose();continue;}
                        Send(p,1,new{cmd="SET_ACTIVITY",args=new{pid=Process.GetCurrentProcess().Id,activity=new{details="AlexClash",state="Sesión Android"}},nonce=Guid.NewGuid().ToString()});
                        return p;
                    }catch{p.Dispose();}
                }
                return null;
            });
            if(!running||session!=started){if(pipe!=null)pipe.Dispose();return;}
            discord=pipe;Log(pipe==null?"Discord no disponible.":"Actividad enviada a Discord.");
        }catch(Exception){Log("Discord no disponible.");}
    }
}
