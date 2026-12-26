using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using PixelTrial;
public static class RenderTrial {
 public static byte[] Crop(Bitmap b,int x,int y,int side) {
  byte[] pixels=new byte[side*side];
  for(int j=0;j<side;j++) for(int i=0;i<side;i++) {
   Color p=b.GetPixel(x-side/2+i,y-side/2+j);
   pixels[j*side+i]=(byte)((77*p.R+150*p.G+29*p.B)>>8);
  }
  return pixels;
 }
 static Bitmap Draw(int scale,bool dark,int state,int offset) {
  Bitmap b=new Bitmap(600,150);
  using(Graphics g=Graphics.FromImage(b))
  using(Font font=new Font("Segoe UI",scale,FontStyle.Bold,GraphicsUnit.Pixel)) {
   g.Clear(dark?Color.FromArgb(36,36,36):Color.White);
   Brush ink=dark?Brushes.White:Brushes.Black;
   g.DrawString("Draft 27",font,ink,40+offset,56);
   int cx=468+offset;
   if(state==0) g.FillPolygon(ink,new Point[]{new Point(cx-7,58),new Point(cx-7,82),new Point(cx+9,70)});
   if(state==1) g.DrawString("Loading",font,ink,399,58);
   if(state==2) g.FillRectangle(ink,cx-8,62,16,16);
   if(state==3) g.Clear(Color.Gray);
   if(state==4) g.FillEllipse(ink,cx-9,61,18,18);
  }
  return b;
 }
 static bool Hit(byte[] pattern,Bitmap b,int x) {
  return Vision.Match(Vision.Score(pattern,Crop(b,x,70,32),24,4));
 }
 public static void Run() {
  int trials=0, issued=0,verified=0;
  foreach(int scale in new int[]{14,18,22}) foreach(bool dark in new bool[]{false,true})
  using(Bitmap initial=Draw(scale,dark,0,0))
  using(Bitmap after=Draw(scale,dark,2,0)){
   byte[] context=Crop(initial,57,70,24), play=Crop(initial,468,70,24), stop=Crop(after,468,70,24);
   for(int fault=0;fault<8;fault++){
    var gate=new Gate();int calls=0;
    for(int tick=0;tick<10;tick++){
     int state=tick<3?0:tick<5?1:2;
     if(fault==1)state=3;
     if(fault==2)state=4;
     if(fault==3)state=0;
     if(fault==7 && tick>=3)state=3;
     using(Bitmap b=Draw(scale,dark,state,fault==6?14:2)){
      long epoch=fault==4 && tick>=3?2:1;
      bool focused=fault!=5 || tick!=1;
      string action=gate.Observe(epoch,220*tick,focused,Hit(context,b,57),Hit(play,b,468),Hit(stop,b,468));
      if(action=="ISSUE_ONCE"){calls++;issued++;}
     }
    }
    string expected=fault==0?"EFFECT_OBSERVED":fault==5?"REACQUIRE":
      (fault==3 || fault==4 || fault==7)?"UNKNOWN_NO_REPLAY":"ABSTAIN";
    string actual=gate.End();
    if(actual!=expected || calls!=(fault==0||fault==3||fault==4||fault==7?1:0))
     throw new Exception("case="+fault+" scale="+scale+" dark="+dark+" status="+actual+" calls="+calls);
    if(actual=="EFFECT_OBSERVED")verified++;
    trials++;
   }
  }
  Console.WriteLine("PASS rendered="+trials+" proposed="+issued+" verified="+verified+" no external input");
 }
}
