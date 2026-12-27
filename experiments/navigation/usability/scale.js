/* Generic bounded search, adjacency and overview primitives. No application or data access. */
(function(host){
'use strict';
const normalize=x=>String(x??'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().trim();
function index(items){
 const rows=items.map(({id,label,group=''})=>({id,label:String(label),group:String(group),name:normalize(label),key:normalize(id),category:normalize(group)}));
 if(new Set(rows.map(x=>x.id)).size!==rows.length)throw Error('Duplicate object identifier');
 return Object.freeze({query(value='',offset=0,limit=20){
  if(!Number.isSafeInteger(offset)||offset<0||!Number.isSafeInteger(limit)||limit<1||limit>100)throw Error('Invalid page');
  const q=normalize(value),words=q.split(/\s+/).filter(Boolean);
  const hits=rows.map((r,i)=>({r,i,rank:q===r.key?0:q===r.name?1:r.name.startsWith(q)?2:3})).filter(({r})=>words.every(w=>[r.name,r.key,r.category].some(s=>s.includes(w))));
  hits.sort((a,b)=>a.rank-b.rank||a.i-b.i);
  return Object.freeze({total:hits.length,offset,items:hits.slice(offset,offset+limit).map(({r})=>({id:r.id,label:r.label,group:r.group}))});
 }});
}
function neighborhood(edges,here,other=null,offset=0,limit=16){
 if(!Number.isSafeInteger(offset)||offset<0||!Number.isSafeInteger(limit)||limit<1||limit>100)throw Error('Invalid page');
 const all=edges.filter(e=>e.a===here||e.b===here);
 const sorted=all.map((e,i)=>({e,i,rank:other&&(e.a===other||e.b===other)?0:e.a===here?1:2})).sort((a,b)=>a.rank-b.rank||a.i-b.i).map(x=>x.e);
 return {total:all.length,items:sorted.slice(offset,offset+limit)};
}
function spatial(items,width,height,cols=12,rows=8){
 if(!(width>0&&height>0)||!Number.isInteger(cols)||!Number.isInteger(rows)||cols<1||rows<1||cols*rows>400)throw Error('Invalid grid');
 const bins=new Map();
 for(const t of items){
  const x=Math.max(0,Math.min(cols-1,Math.floor((t.x+t.w/2)/width*cols))),y=Math.max(0,Math.min(rows-1,Math.floor((t.y+t.h/2)/height*rows)));
  const k=y*cols+x;bins.set(k,(bins.get(k)||0)+1);
 }
 return [...bins].map(([key,count])=>({col:key%cols,row:Math.floor(key/cols),count}));
}
function intervals(items){
 const out=[];
 for(const t of [...items].sort((a,b)=>a.a-b.a||a.b-b.b)){
  if(!Number.isFinite(t.a)||!Number.isFinite(t.b)||t.b<=t.a)throw Error('Invalid interval');
  const last=out.at(-1);if(last&&t.a<=last.b)last.b=Math.max(last.b,t.b);else out.push({a:t.a,b:t.b});
 }
 return out;
}
host.CedarScale=Object.freeze({index,neighborhood,spatial,intervals});
})(globalThis);
