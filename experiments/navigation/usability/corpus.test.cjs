const assert=require('node:assert/strict');const fs=require('node:fs');require('./scale.js');
const kind=process.argv[2],d=JSON.parse(fs.readFileSync(process.argv[3]));
const project=kind==='project';
const nodes=project?d.tasks.map(t=>({id:t.id,label:t.name,group:t.lane})):d.nodes.map(id=>({id,label:id,group:d.groups[id]}));
const edges=project?d.links.map(e=>({id:e.id,a:e.from,b:e.to})):d.edges.map(([a,b],i)=>({id:String(i),a,b}));
const n=new Set(nodes.map(x=>x.id));assert.equal(n.size,project?2142:1532);assert.equal(edges.length,project?3066:13667);assert.equal(new Set(edges.map(e=>e.id)).size,edges.length);
assert(edges.every(e=>n.has(e.a)&&n.has(e.b)&&e.a!==e.b));
const ix=CedarScale.index(nodes);
for(const item of [nodes[0],nodes.at(-1),nodes[Math.floor(nodes.length/2)]])assert.equal(ix.query(item.id).items[0].id,item.id);
const deg=new Map(nodes.map(t=>[t.id,0]));for(const e of edges){deg.set(e.a,deg.get(e.a)+1);deg.set(e.b,deg.get(e.b)+1)}
const hub=[...deg].sort((a,b)=>b[1]-a[1])[0],seen=new Set();
for(let offset=0;offset<hub[1];offset+=16){const q=CedarScale.neighborhood(edges,hub[0],null,offset);assert.equal(q.total,hub[1]);for(const e of q.items)seen.add(e.id)}
assert.equal(seen.size,hub[1]);
if(project){const days=d.tasks.map(t=>({a:Date.parse(t.start)/86400000,b:Date.parse(t.end)/86400000+1}));const union=CedarScale.intervals(days);assert(union.length&&union.every(b=>b.b>b.a));}
console.log(JSON.stringify({kind,nodes:n.size,edges:edges.length,hub:hub[0],degree:hub[1],paged:seen.size}));
