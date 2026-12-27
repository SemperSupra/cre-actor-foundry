const assert=require('node:assert/strict');require('./scale.js');
const N=12000,items=Array.from({length:N},(_,i)=>({id:'i'+i,label:i===11999?'Überprüfung':i===11998?'Duplicate':i===11997?'Duplicate':'Task '+i,group:'Lane '+i%9,x:i%120,y:i%99,w:1,h:1}));
const ix=CedarScale.index(items);
assert.equal(ix.query().total,N);assert.equal(ix.query().items.length,20);
assert.equal(ix.query('uberprufung').items[0].id,'i11999');
assert.equal(ix.query('duplicate').total,2);
assert.equal(ix.query('i11998').items[0].id,'i11998');
assert.equal(ix.query('missing').total,0);
assert.equal(ix.query('task 42 lane 6').items[0].id,'i42');
assert.equal(ix.query('',11999).items[0].id,'i11999');
assert.throws(()=>ix.query('',-1));assert.throws(()=>ix.query('',0,101));
assert.throws(()=>CedarScale.index([items[0],items[0]]));
const edges=items.slice(1).map(t=>({a:'i0',b:t.id,id:t.id})), before=JSON.stringify(edges);
let seen=new Set();for(let i=0;i<edges.length;i+=100){const p=CedarScale.neighborhood(edges,'i0','i11999',i,100);assert.equal(p.total,N-1);p.items.forEach(e=>seen.add(e.id));}
assert.equal(seen.size,N-1);assert.equal(CedarScale.neighborhood(edges,'i0','i11999').items[0].id,'i11999');assert.equal(JSON.stringify(edges),before);
const bins=CedarScale.spatial(items,120,99);assert(bins.length<=96);assert.equal(bins.reduce((s,b)=>s+b.count,0),N);
assert.deepEqual(CedarScale.intervals([{a:4,b:6},{a:0,b:2},{a:1,b:4},{a:8,b:9}]),[{a:0,b:6},{a:8,b:9}]);
assert.throws(()=>CedarScale.intervals([{a:1,b:0}]));
console.log('PASS 12000 objects; 11999 relationships; complete paging, diacritics, duplicate names, no mutation, exact interval union, bounded map');
