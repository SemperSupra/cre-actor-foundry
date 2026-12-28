const {chromium,firefox,webkit}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
 for(const engine of [chromium,firefox,webkit]){
  const b=await engine.launch();
  try{
   for(const [width,height] of [[1920,1080],[390,844],[844,390],[320,568]]){
    const p=await b.newPage({viewport:{width,height},hasTouch:width<1000});
    await p.setContent('<style>body{margin:0}#pane{height:80vh;overflow:auto}#content{height:200000px}</style><div id=pane><div id=content></div></div>');
    await p.addScriptTag({path:__dirname+'/row_anchor.js'});
    const result=await p.evaluate(()=>{
      const ids=Array.from({length:4000},(_,i)=>'id-'+i),pane=document.querySelector('#pane');
      pane.scrollTop=18000; const a=CedarRowAnchor.capture(ids,pane.scrollTop,24);
      pane.scrollTop=CedarRowAnchor.restore(ids,a,44,pane.scrollHeight-pane.clientHeight);
      const b=CedarRowAnchor.capture(ids,pane.scrollTop,44);
      return a.id===b.id&&Math.abs(a.fraction-b.fraction)<.03;
    });
    assert(result,engine.name()+':'+width);await p.close();
   }
   console.log('PASS',engine.name());
  }finally{await b.close()}
 }
})().catch(e=>{console.error(e);process.exit(1)});
