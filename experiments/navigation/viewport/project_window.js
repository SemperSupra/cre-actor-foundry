/* Cedar fixed-height row viewport contract. Pure, application-independent. */
(function(host){
  'use strict';
  function rowWindow(count,scrollTop,clientHeight,rowHeight,headerHeight=0,overscan=10){
    if(!Number.isSafeInteger(count)||count<0||!Number.isFinite(scrollTop)||!Number.isFinite(clientHeight)||!Number.isFinite(rowHeight)||rowHeight<=0||!Number.isFinite(headerHeight)||headerHeight<0||!Number.isSafeInteger(overscan)||overscan<0)throw new RangeError('Invalid viewport');
    const page=Math.max(1,Math.ceil(Math.max(0,clientHeight)/rowHeight)+2);
    const anchor=Math.min(Math.max(0,count-page),Math.floor(Math.max(0,scrollTop-headerHeight)/rowHeight));
    const first=Math.max(0,anchor-overscan),end=Math.min(count,anchor+page+overscan);
    return Object.freeze({first,end,before:first*rowHeight,after:(count-end)*rowHeight});
  }
  function intersectsRows(from,to,first,end){
    return Number.isSafeInteger(from)&&Number.isSafeInteger(to)&&first<end&&Math.min(from,to)<end&&Math.max(from,to)>=first;
  }
  host.CedarProjectWindow=Object.freeze({rowWindow,intersectsRows});
})(globalThis);
