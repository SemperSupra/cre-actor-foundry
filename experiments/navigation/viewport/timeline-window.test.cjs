const assert=require('node:assert/strict');
require('./timeline-window.js');const C=globalThis.CedarTimelineWindow;
const lanes=Array.from({length:84},(_,i)=>Object.freeze({id:'lane-'+i,label:'WBS '+(i+1),group:i<42?'Planning':'Execution'}));Object.freeze(lanes);
const events=Array.from({length:168},(_,i)=>Object.freeze({id:'m-'+i,label:'Milestone '+(i+1),group:'WBS '+(i%84+1),extra:i%2?'2026-03-01':'2026-03-02',a:i*2,kind:i%2?'decision':'milestone'}));Object.freeze(events);
for(const [w,h,touch] of [[1920,1080,false],[1366,768,false],[390,844,true],[844,390,true],[768,1024,true]]){
 const caps=C.limits(w,h,touch);
 for(const [items,size] of [[lanes,caps.lanes],[events,caps.events]]){
  const traversed=[];
  for(let i=0;i<Math.ceil(items.length/size);i++){
   const p=C.page(items,'',i,size);assert(p.items.length<=size);traversed.push(...p.items);
  }
  assert.deepEqual(traversed,items);
  assert.equal(C.page(items,'NONMATCH',99,size).total,0);
  assert.equal(C.page(items,'',999,size).index,Math.ceil(items.length/size)-1);
 }
}
assert.equal(C.page(lanes,'Execution',0,10).total,42);
assert.equal(C.page(events,'m-167',0,5).items[0].id,'m-167');
assert.equal(C.page(events,'WBS 84 2026-03-01',0,5).total,2);
assert.equal(C.page([{id:'t',label:'ก้าว'}, {id:'u',label:'กาว'}],'ก้าว',0,5).total,1);
for(const cap of [1,8,32,48,100]){
 const buckets=C.markers(events,t=>t.a,400,cap);
 assert(buckets.length<=cap);assert.equal(buckets.reduce((n,x)=>n+x.count,0),events.length);
 assert(buckets.every(x=>x.position===x.first.a&&x.count>0));
}
assert.deepEqual(C.markers([{kind:'decision',a:1}],t=>t.a,5,8)[0].allDecision,true);
assert.throws(()=>C.page(lanes,'',-1));assert.throws(()=>C.markers(events,()=>-1,50));
console.log('PASS 84 lanes / 168 milestones + decisions, 5 embodiments; lossless paging; search; Thai distinction; marker buckets preserve counts; immutable input');
