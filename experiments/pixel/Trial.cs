using System;
using System.Diagnostics;
using PixelTrial;
public class Trial {
 static int n=0;
 static void Check(bool ok){n++;if(!ok)throw new Exception("case "+n);}
 static byte[] Frame(byte[] t,int side,int r,int x,int y,int noise,int seed) {
  int w=side+r*2;byte[] image=new byte[w*w]; var rng=new Random(seed);
  for(int j=0;j<side;j++)for(int i=0;i<side;i++)
   image[(y+j)*w+x+i]=(byte)Math.Max(0,Math.Min(255,t[j*side+i]+rng.Next(-noise,noise+1)));
  return image;
 }
 public static void Main(string[] args){
  var timer=Stopwatch.StartNew();
  if(args.Length==0 || args[0]=="pixels"){
   int accepted=0,abstained=0,wrong=0;
   for(int seed=1;seed<=64;seed++){
    int side=16,r=12;byte[] t=new byte[side*side];new Random(seed).NextBytes(t);
    byte[] clean=Frame(t,side,r,seed%25,seed*7%25,8,seed+341);
    Check(Vision.Match(Vision.Score(t,clean,side,r)));accepted++;
    byte[] other=new byte[clean.Length];new Random(seed+306).NextBytes(other);
    if(Vision.Match(Vision.Score(t,other,side,r)))wrong++;
    Array.Clear(other,0,other.Length);
    Check(!Vision.Match(Vision.Score(t,other,side,r)));abstained++;
    byte[] two=Frame(t,side,r,0,0,0,seed);
    byte[] b=Frame(t,side,r,22,22,0,seed);
    for(int k=0;k<two.Length;k++)two[k]|=b[k];
    Check(Vision.Score(t,two,side,r)==-2);abstained++;
    Check(Vision.Score(new byte[t.Length],clean,side,r)==-1);abstained++;
   }
   Check(wrong==0);
   Console.WriteLine("seeds=1..64 accepted="+accepted+" rejected_blank_duplicate_flat="+abstained+" wrong_random="+wrong);
  }
  if(args.Length==0 || args[0]=="recovery"){
   for(int fault=0;fault<4;fault++){
    var gate=new Gate();
    Check(gate.Observe(1,0,true,true,true,false)=="WAIT");
    Check(gate.Observe(1,200,true,true,true,false)=="WAIT");
    Check(gate.Observe(1,400,true,true,true,false)=="ISSUE_ONCE");
    Check(gate.Observe(1,600,true,true,true,false)=="PENDING");
    string s=gate.Observe(fault==0?2:1,fault==1?3000:fault==2?600:800,fault!=3,true,true,false);
    Check(s=="UNKNOWN_NO_REPLAY");
    Check(gate.Observe(1,900,true,true,true,false)=="UNKNOWN_NO_REPLAY");
   }
   var g=new Gate();int issued=0;
   for(int i=0;i<12;i++){
    string s=g.Observe(5,200*i,true,true,i<5,i>=5);
    if(s=="ISSUE_ONCE")issued++;
   }
   Check(issued==1 && g.End()=="EFFECT_OBSERVED");
   g=new Gate();for(int i=0;i<8;i++)Check(g.Observe(1,200*i,true,true,true,true)=="WAIT");
   Check(g.End()=="ABSTAIN");
   g=new Gate();Check(g.Observe(2,0,false,true,true,false)=="REACQUIRE");
   g=new Gate();g.Observe(2,0,true,true,true,false);g.Observe(2,200,true,true,true,false);
   Check(g.Observe(2,400,true,false,true,false)=="WAIT");
   Check(g.Observe(2,600,true,true,true,false)=="WAIT");
   Check(g.End()=="ABSTAIN");
  }
  Check(n>0);Console.WriteLine("PASS checks="+n+" elapsed_ms="+timer.ElapsedMilliseconds);
 }
}
