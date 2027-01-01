// Applied façade relief only. All dimensions in millimetres. Match the rose
// frame in render43, including the half-pier rule on the observed elevation.
export function roseArch(line, lines, horizon) {
  const {start,span,kind,index}=line;
  const radius=span/2, end=start+span;
  let left=Math.min(140,start),right=Math.min(140,horizon-end);
  for(const other of lines) {
    if(other===line || index!==other.index || !["window","door"].includes(other.kind))continue;
    const a=other.start,b=a+other.span;
    if(b<=start)left=Math.min(left,(start-b)/2);
    if(a>=end)right=Math.min(right,(a-end)/2);
  }
  return {left,right,rise:Math.min(560,radius),cap:680,radius,base:kind==="door"?0:120,depth:380};
}

// Work in elevation coordinates. The north/west observer sees the positive
// model axis on the left. Keep the whole pier clear through every storey.
// No geometry here creates a window or changes the IFC envelope.
export function blindArcades(lines, horizon, crown) {
  if(!Number.isFinite(horizon)||!Number.isFinite(crown)||crown<4600)return [];
  const occupied=[];
  for(const {start,span,kind} of lines) {
    if(kind && !["door","window"].includes(kind))continue;
    if(!Number.isFinite(start)||!Number.isFinite(span)||span<=0)return [];
    occupied.push([Math.max(0,start-220),Math.min(horizon,start+span+220)]);
  }
  occupied.sort((a,b)=>a[0]-b[0]);
  const result=[];
  let cursor=0;
  for(const [a,b] of [...occupied,[horizon,horizon]]) {
    const gap=a-cursor;
    if(gap>=1900) {
      // Split large surfaces into complete modules with a recessed shadow joint.
      const count=Math.max(1,Math.round(gap/3030));
      const joint=24;
      const module=(gap-(count-1)*joint)/count;
      for(let j=0;j<count;j++){
        const i=result.length%3;
        const pad=Math.round(module*[.215,.175,.235][i]);
        const start=cursor+j*(module+joint)+pad;
        const span=module-2*pad;
        const rise=Math.min(1160,span/2);
        const cap=crown-700-[0,Math.min(990,Math.max(0,crown-6750)),175][i];
        const spring=cap-rise-[560,370,610][i];
        const base=Math.max(160,cap-[6030,6530,5950][i]);
        result.push({start,span,base,spring,rise,cap,pad,depth:[860,620,760][i]});
      }
    }
    cursor=Math.max(cursor,b);
  }
  return result;
}

// Screening rule, not a town-planning approval. Setbacks are minimum values,
// so skip projecting details unless the lot can accommodate them in addition.
export function reliefLimits(site,width,depth){
  if(!site)return {};
  const limits={};
  for(const [a,b,size,envelope] of [["east","west","width",width],["north","south","depth",depth]]){
    const free=Number.isFinite(site[size])?Math.max(0,site[size]-envelope-(site[a]||0)-(site[b]||0)):Infinity;
    const available=[a,b].filter(k=>!site.party?.includes(k)&&site[k]!==0);
    for(const k of [a,b])limits[k]=available.includes(k)?Math.floor(free/available.length):0;
  }
  return limits;
}
