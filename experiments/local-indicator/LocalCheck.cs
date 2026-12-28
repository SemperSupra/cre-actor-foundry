// Local synthetic UI regression. No network, external windows or device events.
using System;
using System.Windows.Forms;
using System.Diagnostics;
using System.Collections.Generic;

class LocalCheck : Form {
    readonly Label state = new Label { Dock=DockStyle.Top, Height=42 };
    readonly Button test = new Button { Dock=DockStyle.Bottom, Text="Sample" };
    readonly HashSet<string> held = new HashSet<string>();
    int epoch, writes, checks, queued, rejected;
    int armedEpoch=-1;
    string armedName;
    string writer, candidate;
    long left, right, last;

    LocalCheck() {
        Text="Synthetic sample"; Width=440; Height=180;
        Controls.Add(state); Controls.Add(test);
        test.Click += delegate {
            if(armedEpoch==epoch && writer!=null && armedName==writer) writes++;
            else rejected++;
        };
        ResetState();
    }
    void ResetState() {
        epoch++; writer=null; candidate=null; held.Clear();
        left=right=-1; state.Text="Paused"; test.Enabled=false;
    }
    int BeginChoice(string name) {
        ResetState(); candidate=name; state.Text="Waiting for "+name; return epoch;
    }
    void TimeAt(long now) {
        if(now<last || (left>=0 && now-left>=100) || (right>=0 && now-right>=100))
            ResetState();
        last=Math.Max(last,now);
    }
    void Report(int version,int lane,string name,bool clear,long now) {
        TimeAt(now);
        if(version!=epoch || candidate==null) return;
        if(!clear || name!=candidate || (lane!=0 && lane!=1)) {ResetState();return;}
        if(lane==0) left=now; else right=now;
        if(left>=0 && right>=0) {
            writer=candidate; state.Text="Selected "+writer; test.Enabled=true;
        }
    }
    void Sample(int version,string name,long now) {
        TimeAt(now);
        if(version!=epoch || writer==null || writer!=name) return;
        armedEpoch=version; armedName=name;
        try { test.PerformClick(); }
        finally { armedEpoch=-1; armedName=null; }
    }
    void Check(bool good) {
        checks++; if(!good) throw new Exception("check "+checks);
    }
    void QueueChecks() {
        for(int i=0;i<100;i++) {
            long t=60000+i*500;
            int first=BeginChoice("A");
            Report(first,0,"A",true,t);
            Report(first,1,"A",true,t);
            int before=writes;
            // Deliberately delay the old callback until the next grant is active.
            BeginInvoke(new MethodInvoker(delegate { queued++; Sample(first,"A",t); }));
            string next=i%2==0?"A":"B";
            int second=BeginChoice(next);
            Report(second,1,next,true,t);
            Report(second,0,next,true,t);
            Application.DoEvents();
            Check(queued==i+1 && writes==before && state.Text=="Selected "+next);
            test.PerformClick();
            Check(rejected==i+1 && writes==before);
            BeginInvoke(new MethodInvoker(delegate { Sample(second,next,t+1); }));
            Application.DoEvents();
            Check(writes==before+1);
            BeginInvoke(new MethodInvoker(delegate { Sample(second,next,t+2); }));
            ResetState();
            Application.DoEvents();
            Check(writes==before+1 && !test.Enabled && state.Text=="Paused");
            int third=BeginChoice("A");
            Report(third,0,"A",true,t+5);
            Report(third,1,"A",true,t+5);
            TimeAt(t+4);
            Check(!test.Enabled && state.Text=="Paused");
        }
        Console.WriteLine("QUEUE stale={0} untagged={1} checks={2} samples={3}",queued,rejected,checks,writes);
    }
    void RunChecks() {
        Show(); Application.DoEvents();
        Check(IsHandleCreated && state.IsHandleCreated && test.IsHandleCreated);
        for(int i=0;i<100;i++) {
            long t=i*500;
            int a=BeginChoice("A");
            Report(a,0,"A",true,t);
            Sample(a,"A",t);
            Check(!test.Enabled && writes==2*i);
            Report(a,1,"A",true,t);
            Sample(a,"A",t);
            Check(state.Text=="Selected A" && writes==2*i+1);
            held.Add("sample");
            int b=BeginChoice("B");
            Check(held.Count==0 && !test.Enabled && state.Text=="Waiting for B");
            Report(a,1,"A",true,t);
            Report(b,1,"B",true,t);
            Check(!test.Enabled);
            Report(b,0,"B",true,t);
            Sample(a,"A",t); Sample(b,"A",t);
            Check(writes==2*i+1 && state.Text=="Selected B");
            Sample(b,"B",t);
            Check(writes==2*i+2);
            Report(b,i%2,"B",true,t+99);
            Sample(b,"B",t+100);
            Check(!test.Enabled && state.Text=="Paused" && writes==2*i+2);
            int c=BeginChoice("C");
            Report(c,0,"C",true,t+101);
            Report(c,1,"C",false,t+102);
            Check(state.Text=="Paused" && !test.Enabled);
            int d=BeginChoice("D");
            Report(d,0,"D",true,t+103);
            Report(d,1,"C",true,t+104);
            Check(state.Text=="Paused" && !test.Enabled);
            Application.DoEvents();
        }
        Console.WriteLine("LOCAL checks={0} samples={1} cycles=100 peak_bytes={2}",checks,writes,Process.GetCurrentProcess().PeakWorkingSet64);
    }
    [STAThread] static void Main() {
        using(var form=new LocalCheck()) { form.RunChecks(); form.QueueChecks(); }
    }
}