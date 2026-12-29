// Local synthetic UI regression. No network, external windows or device events.
using System;
using System.Windows.Forms;
using System.Diagnostics;
using System.Collections.Generic;

class LocalCheck : Form {
    readonly Label state = new Label { Dock=DockStyle.Top, Height=42 };
    readonly Label evidence = new Label { Dock=DockStyle.Top, Height=42 };
    readonly Label discarded = new Label { Dock=DockStyle.Top, Height=42 };
    readonly Button test = new Button { Dock=DockStyle.Bottom, Text="Sample" };
    readonly HashSet<string> held = new HashSet<string>();
    readonly Button take = new Button { Dock=DockStyle.Bottom, Text="Take control", AccessibleName="Take control" };
    bool humanPending;
    bool retired;
    readonly int[] seen=new int[2];
    int epoch, writes, checks, queued, rejected;
    int armedEpoch=-1;
    string armedName;
    string writer, candidate;
    long left, right, last;

    LocalCheck() {
        Text="Synthetic sample"; Width=440; Height=264;
        state.TextChanged += delegate { state.AccessibleName=state.Text; };
        evidence.TextChanged += delegate { evidence.AccessibleName=evidence.Text; };
        discarded.TextChanged += delegate { discarded.AccessibleName=discarded.Text; };
        Controls.Add(discarded); Controls.Add(evidence); Controls.Add(state); Controls.Add(test); Controls.Add(take);
        take.Click += delegate {
            if (retired || IsDisposed) return;
            int request=BeginChoice("Human");
            humanPending=request>=0;
        };
        test.Click += delegate {
            if(armedEpoch==epoch && writer!=null && armedName==writer) writes++;
            else rejected++;
        };
        ResetState();
    }
    void ResetState() {
        if(epoch==int.MaxValue) retired=true;
        else epoch++;
        seen[0]=seen[1]=0;
        humanPending=false; writer=null; candidate=null; held.Clear();
        left=right=-1; state.Text="Paused"; test.Enabled=false;
        evidence.Text="No current evidence";
        discarded.Text="No discarded event";
    }
    void Unknown() { ResetState(); state.Text="Unknown"; evidence.Text="Current evidence unavailable"; }
    int BeginChoice(string name) {
        if(retired || IsDisposed || (humanPending && name!="Human")) return -1;
        ResetState();
        if(retired) {state.Text="Unknown";return -1;}
        candidate=name; state.Text="Waiting for "+name; evidence.Text="Waiting for current evidence"; return epoch;
    }
    void TimeAt(long now) {
        if(now<last || (left>=0 && now-left>=100) || (right>=0 && now-right>=100))
            Unknown();
        last=Math.Max(last,now);
    }
    void Report(int version,int lane,string name,bool clear,long now,int seq=1) {
        if(retired || IsDisposed) return;
        TimeAt(now);
        if(version!=epoch || candidate==null) {
            discarded.Text=version!=epoch ? "Ignored superseded report" : "Ignored report without selection";
            return;
        }
        if(!clear || name!=candidate || (lane!=0 && lane!=1)) {Unknown();return;}
        if(seen[lane]==int.MaxValue || seq!=seen[lane]+1) {Unknown();return;}
        seen[lane]=seq;
        evidence.Text="Current report received";
        if(lane==0) left=now; else right=now;
        if(left>=0 && right>=0) {
            writer=candidate; state.Text="Selected "+writer; test.Enabled=true;
        }
    }
    void Sample(int version,string name,long now) {
        if(retired || IsDisposed) return;
        TimeAt(now);
        if(version!=epoch || writer==null || writer!=name) {
            discarded.Text=version!=epoch ? "Ignored superseded sample" : "Ignored sample without matching selection";
            return;
        }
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
            Check(discarded.AccessibilityObject.Name=="Ignored superseded sample" && evidence.AccessibilityObject.Name=="Current report received");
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
            Check(!test.Enabled && state.Text=="Unknown");
        }
        Console.WriteLine("QUEUE stale={0} untagged={1} checks={2} samples={3}",queued,rejected,checks,writes);
    }
    void CheckLoss() {
        long t=last+500;
        int a=BeginChoice("Automatic");
        Report(a,0,"Automatic",true,t);
        Report(a,1,"Automatic",true,t+100);
        Check(state.Text=="Unknown" && !test.Enabled);
        for(int pass=0;pass<2;pass++) {
            int old=BeginChoice("Automatic");
            Report(old,0,"Automatic",true,t+200);
            if(pass==1) Report(old,1,"Automatic",true,t+200);
            int next=BeginChoice("Human");
            Report(old,1,"Automatic",true,t+200);
            Check(!test.Enabled && state.Text=="Waiting for Human");
            Check(discarded.Text=="Ignored superseded report" && discarded.AccessibilityObject.Name==discarded.Text);
            Check(evidence.AccessibilityObject.Name=="Waiting for current evidence");
            Report(next,0,"Human",true,t+200);
            Report(next,1,"Human",true,t+200);
            Check(state.Text=="Selected Human" && test.Enabled);
            Check(evidence.Visible && evidence.AccessibilityObject.Name=="Current report received");
            Check(discarded.Visible && discarded.AccessibilityObject.Name=="Ignored superseded report");
            Check(state.Visible && state.AccessibilityObject.Name==state.Text);
        }
        ResetState();
        Check(state.Text=="Paused" && !test.Enabled);
        last=0;
        var clock=Stopwatch.StartNew();
        int version=BeginChoice("Human");
        Report(version,0,"Human",true,0);
        Report(version,1,"Human",true,0);
        using(var timer=new System.Windows.Forms.Timer()) {
            timer.Interval=15;
            timer.Tick+=delegate {TimeAt(clock.ElapsedMilliseconds);};
            timer.Start();
            while(test.Enabled && clock.ElapsedMilliseconds<3000) {
                Application.DoEvents();
                System.Threading.Thread.Sleep(3);
            }
            timer.Stop();
        }
        Check(clock.ElapsedMilliseconds>=100 && clock.ElapsedMilliseconds<3000);
        Check(!test.Enabled && state.Text=="Unknown" && state.AccessibilityObject.Name=="Unknown");
        Check(evidence.AccessibilityObject.Name=="Current evidence unavailable");
        Report(version,0,"Human",true,clock.ElapsedMilliseconds);
        Check(state.Text=="Unknown" && !test.Enabled && discarded.AccessibilityObject.Name=="Ignored superseded report");
        Check(evidence.AccessibilityObject.Name=="Current evidence unavailable");
        Console.WriteLine("DISPLAY current_and_discarded=independent loss_preserved=pass accessible=pass");
        Console.WriteLine("LOSS idle_ms={0} checks={1} accessible={2}",clock.ElapsedMilliseconds,checks,state.AccessibilityObject.Name);
    }
    protected override void OnFormClosed(FormClosedEventArgs e) {
        retired=true; ResetState(); base.OnFormClosed(e);
    }
    // Each synthetic witness is a distinct child with its own stdout.
    // Bind replies to the child object and request. Never accept a lane number from text.
    Process Witness(int v,string name) {
        var info=new ProcessStartInfo(Application.ExecutablePath,"--witness "+v+" "+name);
        info.UseShellExecute=false;
        info.RedirectStandardOutput=true;
        info.CreateNoWindow=true;
        return Process.Start(info);
    }
    void PairedChecks() {
        long t=last+1000;
        for(int phase=0;phase<2;phase++){
            int old=BeginChoice("Automatic");
            Report(old,0,"Automatic",true,t);
            if(phase==1) Report(old,1,"Automatic",true,t);
            int before=writes;
            BeginInvoke(new MethodInvoker(delegate { Sample(old,"Automatic",t); }));
            take.PerformClick();
            int request=epoch;
            Application.DoEvents();
            Check(writes==before && !test.Enabled && humanPending && state.Text=="Waiting for Human");
            Check(BeginChoice("Automatic")==-1);
            Report(old,1,"Automatic",true,t);
            Check(!test.Enabled);
            using(var a=Witness(request,"Human"))
            using(var b=Witness(request,"Human")){
                Check(a.Id!=b.Id && a.Id!=Process.GetCurrentProcess().Id);
                Check(a.WaitForExit(5000) && b.WaitForExit(5000) && a.ExitCode==0 && b.ExitCode==0);
                var binding=new Dictionary<Process,int>{{a,0},{b,1}};
                string expected=request+" Human";
                foreach(var child in new[]{a,b}){
                    string receipt=child.StandardOutput.ReadLine();
                    Check(receipt==expected && child.StandardOutput.ReadLine()==null);
                    Report(request,binding[child],"Human",true,t+1);
                    Check(test.Enabled==(child==b));
                }
                Check(!binding.ContainsKey(Process.GetCurrentProcess()));
            }
            Check(BeginChoice("Automatic")==-1 && state.Text=="Selected Human");
            Sample(old,"Automatic",t+2);
            Check(writes==before);
            Sample(request,"Human",t+2);
            Check(writes==before+1);
            ResetState(); t+=10;
        }
        Console.WriteLine("PRIORITY waiting=pass selected=pass child_pairs=2 checks={0}",checks);
    }
    void Lifecycle() {
        long t=last+1000;
        for(int lane=0;lane<2;lane++) {
            for(int phase=0;phase<3;phase++) {
                int v=BeginChoice("A");
                Report(v,lane,"A",true,t);
                if(phase>0) Report(v,1-lane,"A",true,t);
                if(phase==2) Report(v,lane,"A",true,t+1,2);
                Report(v,lane,"A",true,t+2,1);
                Check(!test.Enabled && state.Text=="Unknown");
                t+=10;
            }
        }
        int prior=BeginChoice("A");
        Report(prior,0,"A",true,t);
        Report(prior,1,"B",true,t);
        Check(state.Text=="Unknown" && !test.Enabled);
        epoch=int.MaxValue-1;
        int final=BeginChoice("A");
        Check(final==int.MaxValue);
        Check(BeginChoice("B")==-1 && retired && !test.Enabled);
        Report(final,0,"A",true,t);
        Check(!test.Enabled && writer==null && state.Text=="Unknown");
        using(var other=new LocalCheck()) {
            other.Show(); Application.DoEvents();
            int v=other.BeginChoice("C");
            other.Report(v,0,"C",true,0);
            other.Close();
            other.Report(v,1,"C",true,1);
            other.Sample(v,"C",2);
            Check(other.retired && other.IsDisposed && other.writes==0 && other.writer==null);
        }
        Console.WriteLine("LIFECYCLE duplicate_replay=6 conflict=1 wrap=held close=held checks={0}",checks);
    }
    void RunChecks() {
        Show(); Application.DoEvents();
        Check(IsHandleCreated && state.IsHandleCreated && test.IsHandleCreated);
        var labels=new[]{state,evidence,discarded};
        foreach(var label in labels) { Check(label.Visible && ClientRectangle.Contains(label.Bounds)); }
        for(int i=0;i<labels.Length;i++) for(int j=i+1;j<labels.Length;j++) Check(!labels[i].Bounds.IntersectsWith(labels[j].Bounds));
        Console.WriteLine("DISPLAY local_layout=nonoverlap");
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
            Report(b,i%2,"B",true,t+99,2);
            Sample(b,"B",t+100);
            Check(!test.Enabled && state.Text=="Unknown" && writes==2*i+2);
            int c=BeginChoice("C");
            Report(c,0,"C",true,t+101);
            Report(c,1,"C",false,t+102);
            Check(state.Text=="Unknown" && !test.Enabled);
            int d=BeginChoice("D");
            Report(d,0,"D",true,t+103);
            Report(d,1,"C",true,t+104);
            Check(state.Text=="Unknown" && !test.Enabled);
            Application.DoEvents();
        }
        Console.WriteLine("LOCAL checks={0} samples={1} cycles=100 peak_bytes={2}",checks,writes,Process.GetCurrentProcess().PeakWorkingSet64);
    }
    [STAThread] static void Main(string[] args) {
        if(args.Length==3 && args[0]=="--witness"){
            Console.WriteLine(args[1]+" "+args[2]);
            return;
        }
        using(var form=new LocalCheck()) { form.RunChecks(); form.QueueChecks(); form.CheckLoss(); form.PairedChecks(); form.Lifecycle(); }
    }
}