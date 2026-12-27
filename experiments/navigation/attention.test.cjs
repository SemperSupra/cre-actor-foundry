const assert=require('node:assert/strict');
require('./attention.js');
const make=(scope='x')=>CedarAttention.create({scope,revision:'1',ids:['a','b','c'],edges:[['ab','a','b'],['bc','b','c']],start:'a'});
const v=make(),other=make('y');
function cmd(op,extra={}){const s=v.read();return {op,scope:s.scope,revision:s.revision,at:s.version,seq:s.sequence+1,...extra}}
const run=(op,p)=>v.apply(cmd(op,p));
if(process.argv[2]!=='stress'){
 const first=cmd('jump',{edge:'ab'});
 for(const p of [{revision:'0'},{scope:'y'},{at:1},{edge:'bc'},{seq:3},{edge:'none'},{op:'delete'}])assert.throws(()=>v.apply({...first,...p}));
 assert.equal(v.read().sequence,0);
 assert.equal(run('peek',{edge:'ab'}).preview,'b');assert.equal(v.read().back,0);
 run('pin');const move=cmd('jump',{edge:'ab'});v.apply(move);
 assert.equal(run('swap').here,'a');assert.equal(v.read().pin,'b');
 run('back');run('forward');run('back');run('back');
 v.apply(move);assert.equal(v.read().here,'a');
 assert.throws(()=>v.apply({...move,edge:'bc'}));
 run('jump',{target:'c'});assert.equal(v.read().forward,0);
 assert.equal(other.read().sequence,0);assert.throws(()=>other.apply(move));
 assert.throws(()=>CedarAttention.create({scope:'x',revision:'1',ids:['a','a'],edges:[],start:'a'}));
}else{
 const old=cmd('jump',{target:'b'});
 for(let i=0;i<10000;i++){const c=cmd('jump',{target:i%2?'a':'b'});v.apply(c);v.apply(c)}
 assert.equal(v.read().version,10000);assert.equal(v.read().back,64);assert.throws(()=>v.apply(old));
 for(let i=0;i<64;i++)run('back');assert.throws(()=>run('back'));
 for(let i=0;i<64;i++)run('forward');assert.equal(v.read().here,'a');
}
console.log('PASS',process.argv[2]||'contract');
