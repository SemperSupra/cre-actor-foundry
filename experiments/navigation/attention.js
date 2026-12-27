/* A view owns its history. Supply only authorized IDs and edges from one immutable revision. */
(function(host){
'use strict';
function create({scope,revision,ids,edges,start}){
 const valid=x=>typeof x==='string'&&x.length>0;
 const known=new Set(ids), graph=new Map();
 if(!valid(scope)||!valid(revision)||ids.length!==known.size||!ids.every(valid)||!known.has(start))throw Error('Invalid view');
 for(const [id,a,b] of edges){
  if(graph.has(id)||!valid(id)||!known.has(a)||!known.has(b))throw Error('Invalid relationship');
  graph.set(id,[a,b]);
 }
 let here=start,pin=null,version=0,sequence=0;
 const past=[],future=[],seen=new Map();
 const read=()=>Object.freeze({scope,revision,here,pin,version,sequence,back:past.length,forward:future.length});
 function apply(c){
  const {op,target=null,edge=null,seq,at}=c;
  if(c.scope!==scope||c.revision!==revision)throw Error('Stale view');
  if(![op,target,edge].every(x=>x===null||valid(x))||!Number.isSafeInteger(seq)||seq<1)throw Error('Invalid request');
  const signature=JSON.stringify([op,target,edge,at]);
  if(seen.has(seq)){
   const r=seen.get(seq);
   if(r.signature!==signature)throw Error('Conflicting retry');
   return r.result;
  }
  if(seq!==sequence+1||at!==version)throw Error('Stale command');
  let dest=target;
  if(edge!==null){
   const ends=graph.get(edge);
   if(!ends?.includes(here)||target!==null||!['peek','jump'].includes(op))throw Error('Unrelated');
   dest=ends[0]===here?ends[1]:ends[0];
  }
  if(['peek','jump'].includes(op)?!known.has(dest):dest!==null)throw Error('Unknown target');
  let next=here,ref=pin;
  if(op==='back'||op==='forward'){
   const [from,to]=op==='back'?[past,future]:[future,past];
   if(!from.length)throw Error('Empty history');
   to.push([here,pin]);[next,ref]=from.pop();
  }else{
   switch(op){
    case 'peek':break;
    case 'jump':next=dest;break;
    case 'pin':ref=here;break;
    case 'unpin':ref=null;break;
    case 'swap':if(!pin)throw Error('No pin');next=pin;ref=here;break;
    case 'reset':next=start;ref=null;break;
    default:throw Error('Unknown command');
   }
   if(next!==here||ref!==pin){
    past.push([here,pin]);if(past.length>64)past.shift();future.length=0;
   }
  }
  if(next!==here||ref!==pin)version++;
  here=next;pin=ref;sequence=seq;
  const result=Object.freeze({...read(),preview:op==='peek'?dest:null});
  seen.set(seq,{signature,result});if(seen.size>128)seen.delete(seen.keys().next().value);
  return result;
 }
 return Object.freeze({read,apply});
}
host.CedarAttention=Object.freeze({create});
})(globalThis);
