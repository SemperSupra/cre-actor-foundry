const assert=require('node:assert/strict');require('./cluster.js');
const N=12000,rows=Array.from({length:N},(_,i)=>({id:'i'+i,path:['Area '+i%41,'Team '+i%7]}));
const edges=rows.slice(1).map((r,i)=>({id:'e'+i,a:'i0',b:r.id}));const before=JSON.stringify([rows,edges]);
const tree=CedarCluster.build(rows,edges);assert.equal(tree.read(tree.root).count,N);assert.equal(tree.read(tree.root).internal,N-1);
const groups=[];for(let i=0;i<41;i+=12)groups.push(...tree.children(tree.root,i).items);
assert.equal(groups.length,41);assert.equal(groups.reduce((a,b)=>a+b.count,0),N);
let ids=new Set(),cross=0,inside=0;
for(const group of groups){const children=tree.children(group.key).items;assert.equal(children.reduce((a,b)=>a+b.count,0),group.count);for(const child of children){assert.equal(tree.parent(child.key),group.key);for(const id of tree.members(child.key)){assert(!ids.has(id));ids.add(id);assert(tree.contains(group.key,id));}const set=new Set(tree.members(child.key));assert.equal(child.internal,edges.filter(e=>set.has(e.a)&&set.has(e.b)).length);}
 cross+=group.incoming;inside+=group.internal;
}
assert.equal(ids.size,N);assert.equal(cross+inside,N-1);assert.equal(JSON.stringify([rows,edges]),before);
assert.throws(()=>CedarCluster.build([rows[0],rows[0]]));assert.throws(()=>CedarCluster.build(rows,[{id:'bad',a:'i0',b:'missing'}]));assert.throws(()=>tree.children(tree.root,0,101));
console.log(JSON.stringify({result:'PASS',objects:N,edges:edges.length,groups:groups.length,leafMembers:ids.size,external:cross,internal:inside}));
