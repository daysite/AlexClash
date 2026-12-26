using System;
using System.IO;
using System.Linq;
using System.Reflection;
public class Vision {
    public readonly string[][] datos;
    readonly float[][] pesos,proto;
    public readonly byte[][] botones=new byte[10][];
    public Vision(){
        using(var r=new BinaryReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("vision.bin"))){
            int n=r.ReadInt32();
            datos=new string[n][];pesos=new float[n][];proto=new float[n*4][];
            for(int k=0;k<n;k++){
                datos[k]=r.ReadString().Split(new[]{'|'},System.StringSplitOptions.None);
                pesos[k]=Enumerable.Range(0,300).Select(i=>r.ReadSingle()).ToArray();
                r.ReadBytes(1200);
            }
            for(int j=0;j<proto.Length;j++)proto[j]=Enumerable.Range(0,300).Select(i=>r.ReadSingle()).ToArray();
            for(int i=0;i<10;i++)botones[i]=r.ReadBytes(720);
        }
    }
    public int Clase(double[] v){
        double max=-1,segundo=-1,sim=0;
        int id=-1;
        var scores=new double[datos.Length];
        for(int k=0;k<datos.Length;k++){
            double a=0,b=-1;
            for(int i=0;i<300;i++)a+=pesos[k][i]*v[i];
            for(int j=0;j<4;j++){
                double d=0;var f=proto[k*4+j];
                for(int i=0;i<300;i++)d+=f[i]*v[i];
                b=Math.Max(b,d);
            }
            scores[k]=a+.8*b;
            if(scores[k]>max){max=scores[k];id=k;sim=b;}
        }
        if(max<=.35||sim<=.48)return -1;
        for(int i=0;i<datos.Length;i++)if(datos[i][0]!=datos[id][0])segundo=Math.Max(segundo,scores[i]);
        return max-segundo>.052?id:-1;
    }
    public static double[] Normalizar(double[] a){
        double m=a.Average(),s=Math.Sqrt(a.Sum(x=>(x-m)*(x-m)));
        return a.Select(x=>(x-m)/Math.Max(1,s)).ToArray();
    }
}
