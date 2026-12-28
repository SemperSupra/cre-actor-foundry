/* Explicit, host-supplied semantic hierarchy; independent of display geometry. */
(function(host){
'use strict';
function build(rows,edges=[]){
 const nodes=new Map(),root={key:'[]',path:[],label:'All groups',ids:[],children:new Map(),internal:0,incoming:0,outgoing:0};nodes.set(root.key,root);
 const membership=new Map();
 for(const r of rows){
  if(typeof r.id!=='string'||!r.id||membership.has(r.id)||!Array.isArray(r.path)||r.path.some(x=>typeof x!=='string'||!x.trim()))throw Error('Invalid member or group path');
  let cur=root;const chain=[root];cur.ids.push(r.id);
  for(const name of r.path.length?r.path:['Ungrouped']){
   if(!cur.children.has(name)){const path=cur.path.concat(name),key=JSON.stringify(path);const child={key,path,label:name,ids:[],children:new Map(),internal:0,incoming:0,outgoing:0};cur.children.set(name,child);nodes.set(key,child)}
   cur=cur.children.get(name);cur.ids.push(r.id);chain.push(cur)
  }
  membership.set(r.id,chain)
 }
 const seen=new Set();
 for(const e of edges){
  if(typeof e.id!=='string'||seen.has(e.id)||!membership.has(e.a)||!membership.has(e.b))throw Error('Invalid relation');seen.add(e.id);
  const a=membership.get(e.a),b=membership.get(e.b),bs=new Set(b),as=new Set(a);
  for(const p of a)if(bs.has(p))p.internal++;else p.outgoing++;
  for(const p of b)if(!as.has(p))p.incoming++;
 }
 function summary(n){return {key:n.key,path:n.path.slice(),label:n.label,count:n.ids.length,groups:n.children.size,internal:n.internal,incoming:n.incoming,outgoing:n.outgoing}}
 function get(key){const n=nodes.get(key);if(!n)throw Error('Unknown group');return n}
 return Object.freeze({root:root.key,read(key){return summary(get(key))},members(key){return get(key).ids.slice()},contains(key,id){return (membership.get(id)||[]).some(n=>n.key===key)},children(key,offset=0,limit=12){
  if(!Number.isSafeInteger(offset)||offset<0||!Number.isSafeInteger(limit)||limit<1||limit>100)throw Error('Invalid page');
  const n=get(key),all=[...n.children.values()].sort((a,b)=>b.ids.length-a.ids.length||a.label.localeCompare(b.label,'en'));
  return {total:all.length,items:all.slice(offset,offset+limit).map(summary)}
 },parent(key){const n=get(key);return n.path.length?JSON.stringify(n.path.slice(0,-1)):root.key}})
}
host.CedarCluster=Object.freeze({build});
})(globalThis);
