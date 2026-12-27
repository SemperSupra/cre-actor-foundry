const assert=require('node:assert/strict');
const fs=require('node:fs');
require('../attention.js');
const kind=process.argv[2],f=JSON.parse(fs.readFileSync(__dirname+'/'+kind+'.json'));
let ids,edges;
if(kind==='project'){
 ids=f.map((_,i)=>String(i));
 const groups=new Map();
 f.forEach((r,i)=>{
  assert(r[3]<=r[4]);
  assert(['actual','forecast'].includes(r[5]));
  if(!groups.has(r[0]))groups.set(r[0],[]);
  groups.get(r[0]).push(String(i));
 });
 edges=[...groups.values()].flatMap(list=>list.slice(1).map((id,i)=>[list[i]+'-'+id,list[i],id]));
}else{ids=f.nodes;edges=f.edges.map(([a,b],i)=>[String(i),a,b])}
const start=performance.now();let n=0;
for(const [e,a,b] of edges)for(const [source,target] of [[a,b],[b,a]]){
 const v=CedarAttention.create({scope:'fixture',revision:'1',ids,edges,start:source});
 const run=(op,p={})=>{const s=v.read();return v.apply({op,scope:s.scope,revision:s.revision,at:s.version,seq:s.sequence+1,...p})};
 assert.equal(run('peek',{edge:e}).preview,target);assert.equal(v.read().here,source);
 run('pin');assert.equal(run('jump',{edge:e}).here,target);assert.equal(run('back').here,source);
 assert.equal(run('forward').here,target);assert.equal(run('swap').here,source);
 assert.throws(()=>run('jump',{target:'missing'}));n++;
}
console.log(JSON.stringify({kind,nodes:ids.length,relationships:edges.length,directed:n,elapsedMs:Math.round(performance.now()-start),node:process.version}));
