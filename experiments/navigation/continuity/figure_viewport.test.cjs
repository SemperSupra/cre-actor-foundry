const assert=require('node:assert/strict');
require('./figure_viewport.js');
const V=CedarFigureViewport;
const vp=V.rect(100,100,200,200);
assert(V.segment([-100,150],[400,150],vp),'crossing segment');
assert(!V.segment([-100,-100],[95,95],vp),'disjoint segment');
assert(V.segment([100,100],[100,100],vp),'inclusive boundary');
assert(!V.segment([99,99],[99,99],vp),'disjoint point');
const shape=(id,x,y,w=30,h=30,angle=0)=>({id,x,y,w,h,angle,text:'',fontSize:12});
let shapes=[shape('a',-250,135),shape('b',550,135),shape('c',-250,-250),shape('d',550,550),shape('visible',135,135),shape('hidden',900,900),shape('selected',990,990),shape('rot',192,200,10,140,90)];
let edges=[{id:'cross',fromId:'a',fromPort:'right',toId:'b',toPort:'left',route:'straight',strokeWidth:1},{id:'diag',fromId:'c',fromPort:'right',toId:'d',toPort:'left',route:'straight',strokeWidth:1},{id:'curve',fromId:'a',fromPort:'right',toId:'b',toPort:'left',route:'curved',strokeWidth:1},{id:'elbow',fromId:'c',fromPort:'right',toId:'d',toPort:'left',route:'orthogonal',strokeWidth:1},{id:'far',fromId:'hidden',toId:'selected',route:'straight',fromPort:'right',toPort:'left',strokeWidth:1}];
const before=JSON.stringify([shapes,edges]),ix=V.index(shapes,edges);
const got=V.select(shapes,edges,ix,vp,['selected'],[]);
assert(got.connectors.some(x=>x.id==='cross'));assert(got.connectors.some(x=>x.id==='diag'));assert(got.connectors.some(x=>x.id==='curve'));
assert(got.shapes.some(x=>x.id==='selected'));assert(got.shapes.some(x=>x.id==='visible'));assert(!got.shapes.some(x=>x.id==='hidden'));
assert(got.connectors.some(x=>x.id==='far'),'retained selected incidence');
assert(!V.select(shapes,edges,ix,vp).connectors.some(x=>x.id==='far'));
assert.equal(JSON.stringify([shapes,edges]),before,'no mutation');
const all=V.select(shapes,edges,ix,null);assert.equal(all.shapes.length,shapes.length);
const stage={getBoundingClientRect:()=>({left:10,top:20}),clientLeft:0,clientTop:0,clientWidth:400,clientHeight:250},svg={getBoundingClientRect:()=>({left:-90,top:-80})};
assert.deepEqual(V.viewport(stage,svg,.5,0),V.rect(200,200,1000,700));
let grid=Array.from({length:12000},(_,i)=>shape('s'+i,(i%120)*100,Math.floor(i/120)*100));
let local=grid.slice(1).map((t,i)=>({id:'c'+i,fromId:grid[i].id,toId:t.id,route:'straight',fromPort:'right',toPort:'left',strokeWidth:1}));
let at=performance.now(),big=V.index(grid,local),sel=V.select(grid,local,big,V.rect(500,500,1300,1300));
assert(sel.shapes.length>0&&sel.shapes.length<grid.length/10);
assert(sel.connectors.length>0&&sel.connectors.length<local.length/10);
console.log(JSON.stringify({result:'PASS',shapes:grid.length,connectors:local.length,visibleShapes:sel.shapes.length,visibleConnectors:sel.connectors.length,elapsed_ms:Math.round(performance.now()-at),crossing:'PASS',selection:'PASS',zoom:'PASS',noMutation:'PASS'}));

// Independent linear oracle for the old selection semantics. The spatial
// tree may not change the ordered renderer witness, including invalid data.
const linear=(s,e,i,v,keepS=[],keepE=[])=>{
 const ks=new Set(keepS),ke=new Set(keepE);
 const valid=b=>b&&[b.x0,b.y0,b.x1,b.y1].every(Number.isFinite)&&b.x0<=b.x1&&b.y0<=b.y1;
 const hit=(a,b)=>a.x0<=b.x1&&a.x1>=b.x0&&a.y0<=b.y1&&a.y1>=b.y0;
 return {
  shapes:s.filter(t=>{const b=i.shapeBounds.get(t.id);return ks.has(t.id)||!valid(b)||hit(b,v)}),
  connectors:e.filter(t=>ke.has(t.id)||ks.has(t.fromId)||ks.has(t.toId)||V.connectorHit(i.connectorBounds.get(t.id),v))
 }
};
let randomState=0x5eed;
const random=()=>{randomState=(Math.imul(randomState,1664525)+1013904223)>>>0;return randomState/2**32};
const uniform=(a,b)=>a+(b-a)*random();
const pick=a=>a[Math.floor(random()*a.length)];
let samples=Array.from({length:2000},(_,i)=>({...shape('random'+i,uniform(-8000,8000),uniform(-8000,8000),uniform(1,600),uniform(1,600),uniform(-360,360)),text:i%31===0?'long text '.repeat(30):'',fontSize:uniform(8,28)}));
samples.push(shape('invalid',NaN,NaN),shape('random13',120,-120)); // duplicate IDs and invalid fallback
const ports=['left','right','top','bottom','center'],routes=['straight','curved','orthogonal'];
let arrows=Array.from({length:4000},(_,i)=>({id:'arrow'+i,fromId:pick(samples).id,toId:pick(samples).id,fromPort:pick(ports),toPort:pick(ports),route:pick(routes),strokeWidth:uniform(.25,10),label:i%9===0?'label '.repeat(20):''}));
arrows.push({id:'dangling',fromId:'missing',toId:'random0',route:'straight'});
arrows.push({...arrows[0],id:'arrow10'}); // preserve duplicate ordering
const oracleIx=V.index(samples,arrows);
for(let n=0;n<120;n++){
 const x=uniform(-8000,8000),y=uniform(-8000,8000),r=V.rect(x,y,x+uniform(1,1100),y+uniform(1,1100));
 const retainedS=[pick(samples).id,'not present'],retainedE=[pick(arrows).id];
 assert.deepEqual(V.select(samples,arrows,oracleIx,r,retainedS,retainedE),linear(samples,arrows,oracleIx,r,retainedS,retainedE),'ordered linear witness #'+n);
}
const beforeMove=[shape('moved',85,85),shape('stay',150,150),shape('far',10000,10000)];
const beforeEdges=[{id:'movedEdge',fromId:'moved',toId:'far',route:'straight',fromPort:'right',toPort:'left'}];
const oldIndex=V.index(beforeMove,beforeEdges);
const newShapes=[{...beforeMove[0],x:22000,y:22000},beforeMove[1]];
const afterEdges=beforeEdges.map(x=>({...x,toId:'stay'}));
assert.deepEqual(V.select(newShapes,afterEdges,oldIndex,vp),V.select(newShapes,afterEdges,V.index(newShapes,afterEdges),vp),'snapshot stale index auto refresh');
assert(!V.select(newShapes,afterEdges,oldIndex,vp).shapes.some(x=>x.id==='moved'));
assert(V.select(beforeMove,beforeEdges,V.index(beforeMove,beforeEdges),vp).shapes.some(x=>x.id==='moved'),'undo snapshot rebuild');
newShapes[0].x=newShapes[0].y=85;
assert(V.select(newShapes,afterEdges,V.index(newShapes,afterEdges),vp).shapes.some(x=>x.id==='moved'),'explicit rebuild for in-place callers');
const queries=Array.from({length:96},(_,i)=>{
 const x=(i*701)%11000,y=(i*313)%9000;return V.rect(x,y,x+800,y+600)
});
let sparseStats={},counts=[],allEntries=0;
for(const r of queries){
 const q=V.select(grid,local,big,r,[],[],sparseStats);
 assert.deepEqual(q,linear(grid,local,big,r));
 counts.push(sparseStats.leafEntries);allEntries+=sparseStats.leafEntries;
}
assert(Math.max(...counts)<(grid.length+local.length)/10,'sparse query pruning');
const median=a=>a.sort((a,b)=>a-b)[Math.floor(a.length/2)];
const measure=fn=>median(Array.from({length:5},()=>{const t=performance.now();for(const r of queries)fn(r);return performance.now()-t}));
const oldMs=measure(r=>linear(grid,local,big,r));
const newMs=measure(r=>V.select(grid,local,big,r));
console.log(JSON.stringify({result:'PASS',differentialViewports:120,sparseQueries:queries.length,mutation:'PASS',sourceOrder:'PASS',invalidAndDuplicate:'PASS',meanLeafEntries:Math.round(allEntries/queries.length),maxLeafEntries:Math.max(...counts),totalEntries:grid.length+local.length,medianLinearBatchMs:+oldMs.toFixed(2),medianTreeBatchMs:+newMs.toFixed(2),querySpeedup:+(oldMs/newMs).toFixed(2)}));
