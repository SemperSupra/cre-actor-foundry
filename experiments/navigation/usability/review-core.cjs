/* Independent deterministic property oracles against CedarScale. */
const assert=require('node:assert/strict');require('./scale.js');
const {index,neighborhood,intervals,spatial}=CedarScale;
let state=0x5EED;
const next=()=>{state=(1664525*state+1013904223)>>>0;return state;};
let projects=0,queries=0,intervalChecks=0,relations=0;
for(let run=0;run<30;run++){
 const n=257+next()%512, rows=Array.from({length:n},(_,i)=>({id:`item-${i}`,label:i%7===0?'Duplicate':i%11===0?'Überprüfung':`Task ${i}`,group:`Group ${i%9}`,x:next()%1000,y:next()%500,w:10,h:8}));
 const ix=index(rows), before=JSON.stringify(rows), rebuilt=[];
 for(let offset=0;offset<n;offset+=23){const q=ix.query('',offset,23);assert.equal(q.total,n);rebuilt.push(...q.items.map(o=>o.id));}
 assert.deepEqual(rebuilt,rows.map(o=>o.id));
 for(const row of [rows[0],rows[Math.floor(n/2)],rows[n-1]]){const q=ix.query(row.id);assert.equal(q.items[0].id,row.id);queries++;}
 const duplicate=ix.query('duplicate',0,100);assert.equal(duplicate.total,rows.filter(o=>o.label==='Duplicate').length);
 const actual=spatial(rows,1000,500);assert(actual.length<=96);assert.equal(actual.reduce((s,b)=>s+b.count,0),n);
 const edges=Array.from({length:n*3},(_,i)=>({id:'edge'+i,a:rows[next()%n].id,b:rows[next()%n].id}));
 const here=rows[0].id, expected=edges.filter(e=>e.a===here||e.b===here).map(e=>e.id).sort(), seen=[];
 for(let offset=0;offset<Math.max(1,expected.length);offset+=7){const q=neighborhood(edges,here,rows[1].id,offset,7);assert.equal(q.total,expected.length);seen.push(...q.items.map(e=>e.id));}
 assert.deepEqual(seen.sort(),expected);relations+=seen.length;
 const input=Array.from({length:n},()=>{const a=next()%1000;return {a,b:a+1+next()%20}}), merged=intervals(input);
 // Exact integer-day coverage oracle, independent of merge implementation.
 const coverage=(spans)=>{const s=new Set();for(const t of spans)for(let i=t.a;i<t.b;i++)s.add(i);return [...s].sort((a,b)=>a-b)};
 assert.deepEqual(coverage(input),coverage(merged));for(let i=1;i<merged.length;i++)assert(merged[i-1].b<merged[i].a);
 assert.equal(JSON.stringify(rows),before);intervalChecks+=input.length;projects++;
}
console.log(JSON.stringify({result:'PASS',projects,queries,intervalChecks,relations,seed:'0x5EED'}));
