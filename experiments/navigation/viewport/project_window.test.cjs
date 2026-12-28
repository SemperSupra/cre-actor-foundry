const assert=require('node:assert/strict');
require('./project_window.js');
const {rowWindow,intersectsRows}=CedarProjectWindow;
let reps=0,crossing=0;
for(const count of [0,1,80,81,2142,12000])
 for(const rowHeight of [24,28,32,44])
  for(const height of [0,200,482,844,1260])
   for(const top of [-1,0,24,500,25000,count*rowHeight+100]) {
    const header=36,overscan=10,win=rowWindow(count,top,height,rowHeight,header,overscan);
    assert(win.first>=0&&win.end<=count&&win.first<=win.end);
    assert(win.end-win.first<=Math.ceil(height/rowHeight)+2+2*overscan);
    assert.equal(win.before+(win.end-win.first)*rowHeight+win.after,count*rowHeight);
    const clampedTop=Math.min(Math.max(0,top),Math.max(0,count*rowHeight+header-height));
    // For ordinary physical viewports all geometrically visible rows are covered.
    for(let i=0;i<count;i++)if(height>0&&header+(i+1)*rowHeight>clampedTop&&header+i*rowHeight<clampedTop+height)
      assert(i>=win.first&&i<win.end,`visible row omitted: ${count},${rowHeight},${height},${top},${i}`);
    reps++;
   }
for(let from=0;from<80;from++)for(let to=0;to<80;to++) {
  for(const [first,end] of [[0,5],[10,20],[40,50],[70,80],[50,50]]) {
    let oracle=false;for(let i=first;i<end;i++) if(i>=Math.min(from,to)&&i<=Math.max(from,to))oracle=true;
    assert.equal(intersectsRows(from,to,first,end),oracle);crossing++;
  }
}
assert(!intersectsRows(undefined,1,0,2));assert.throws(()=>rowWindow(4,0,10,0));assert.throws(()=>rowWindow(-1,0,10,24));
console.log(JSON.stringify({result:'PASS',viewportCases:reps,linkCases:crossing}));
