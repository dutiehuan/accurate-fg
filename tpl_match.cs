using System;using System.Drawing;using System.Drawing.Imaging;
class T{
 static double[,] Gray(string p){ using(var b=new Bitmap(p)){ var a=new double[b.Width,b.Height];
  for(int y=0;y<b.Height;y++)for(int x=0;x<b.Width;x++){var c=b.GetPixel(x,y);a[x,y]=0.299*c.R+0.587*c.G+0.114*c.B;} return a; } }
 static int Main(string[] args){
  var img=Gray(args[0]); var tpl=Gray(args[1]);
  int W=img.GetLength(0),H=img.GetLength(1),w=tpl.GetLength(0),h=tpl.GetLength(1);
  double tm=0; for(int y=0;y<h;y++)for(int x=0;x<w;x++)tm+=tpl[x,y]; tm/=(w*h);
  double tv=0; for(int y=0;y<h;y++)for(int x=0;x<w;x++){double d=tpl[x,y]-tm;tv+=d*d;}
  double best=-2; int bx=0,by=0;
  for(int oy=0;oy<=H-h;oy++)for(int ox=0;ox<=W-w;ox++){
   double im=0; for(int y=0;y<h;y++)for(int x=0;x<w;x++)im+=img[ox+x,oy+y]; im/=(w*h);
   double num=0,iv=0;
   for(int y=0;y<h;y++)for(int x=0;x<w;x++){double a=img[ox+x,oy+y]-im,b=tpl[x,y]-tm;num+=a*b;iv+=a*a;}
   double s=(iv==0||tv==0)?0:num/Math.Sqrt(iv*tv);
   if(s>best){best=s;bx=ox;by=oy;}
  }
  Console.WriteLine("{{\"score\":{0:F4},\"x\":{1},\"y\":{2},\"cx\":{3},\"cy\":{4}}}",best,bx,by,bx+w/2,by+h/2);
  return 0;
 }
}
