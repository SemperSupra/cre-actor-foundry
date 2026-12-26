using System;
namespace PixelTrial {
 public static class Vision {
  // Template and search region are 8-bit luma arrays, side and side+2*radius square.
  // Return the mean absolute error times 100. Refuse low texture and duplicate minima.
  public static int Score(byte[] template, byte[] search, int side, int radius) {
   if(side<12 || side>64 || radius<0 || radius>24 || template==null || search==null)
    throw new ArgumentException("geometry");
   int width=side+2*radius;
   if(template.Length!=side*side || search.Length!=width*width) throw new ArgumentException("length");
   long sum=0,squares=0;
   foreach(byte v in template){ sum+=v; squares+=v*v; }
   int count=template.Length;
   if(squares*count-sum*sum<400L*count*count) return -1;
   int best=Int32.MaxValue, bx=0,by=0;
   int[,] scores=new int[2*radius+1,2*radius+1];
   for(int y=0;y<=2*radius;y++) for(int x=0;x<=2*radius;x++){
    int delta=0;
    for(int row=0;row<side;row++) for(int col=0;col<side;col++)
     delta+=Math.Abs(template[row*side+col]-search[(row+y)*width+col+x]);
    scores[x,y]=delta*100/count;
    if(scores[x,y]<best){best=scores[x,y];bx=x;by=y;}
   }
   for(int y=0;y<=2*radius;y++) for(int x=0;x<=2*radius;x++)
    if((Math.Abs(bx-x)>2 || Math.Abs(by-y)>2) && scores[x,y]<best+300) return -2;
   return best;
  }
  public static bool Match(int score){return score>=0 && score<=650;}
 }
 public sealed class Gate {
  private long last=-1,first=-1,epoch=-1;
  private int count=0;
  private bool issued=false,terminal=false;
  private string result="WAIT";
  public string Observe(long generation,long ms,bool foreground,bool context,bool target,bool verified){
   if(terminal) return result;
   if(generation<0 || ms<0 || (epoch!=-1 && generation!=epoch) || !foreground ||
      (last!=-1 && (ms<=last || ms-last>1500))){
    terminal=true; return result=issued?"UNKNOWN_NO_REPLAY":"REACQUIRE";
   }
   epoch=generation;last=ms;
   bool good=issued ? verified && !target : context && target && !verified;
   if(!good){count=0;first=-1;return result=issued?"PENDING":"WAIT";}
   if(count==0) first=ms;
   count++;
   if(count<3 || ms-first<400) return result=issued?"PENDING":"WAIT";
   if(issued){terminal=true;return result="EFFECT_OBSERVED";}
   issued=true;count=0;first=-1;return result="ISSUE_ONCE";
  }
  public string End(){
   if(!terminal){terminal=true;result=issued?"UNKNOWN_NO_REPLAY":"ABSTAIN";}
   return result;
  }
 }
}
