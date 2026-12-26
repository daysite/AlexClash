using System;
using System.Linq;
using System.Drawing;
using System.Windows.Forms;
using System.Web.Script.Serialization;
partial class Dashboard {
    public static void TestPanel(){
        using(var d=new Dashboard()){
            Func<int,object[]> deck=start=>Enumerable.Range(start,8).Select(i=>(object)new{id=i,name="Card"+i,elixirCost=3}).ToArray();
            var test=new[]{new{team=new[]{new{name="Player",cards=deck(1),crowns=2}},opponent=new[]{new{name="Opponent",cards=deck(9),crowns=1}}}};
            var js=new JavaScriptSerializer();
            d.LoadBattles((object[])Parse(js.Serialize(test)),new object[0]);
            if(d.decks.Count!=2||d.decks[0].wins!=1||!d.decks[0].Url.EndsWith("1;2;3;4;5;6;7;8"))throw new Exception("Deck");
            d.players=(object[])Parse("[{\"name\":\"Test\",\"rank\":1,\"trophies\":8}]");
            d.Show();
            using(var bmp=new Bitmap(d.Width,d.Height)){for(int i=0;i<6;i++){
                d.page=i;d.DrawToBitmap(bmp,d.ClientRectangle);
                if(d.links.Count<7)throw new Exception("Tabs");
            }
            d.page=0;d.extras=true;d.DrawToBitmap(bmp,d.ClientRectangle);}
            d.Close();
        }
        Console.WriteLine("Panel OK");
    }
}
class PanelTests {static void Main(){Dashboard.TestPanel();}}
