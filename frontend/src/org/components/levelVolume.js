// Orthogonal, approved multi-storey studies only. All positions are in mm.
// +X is east, +Y north, +Z up. Never use a bounding box in place of a
// non-rectangular solid, e.g. for a different family of guided studies.
function rectangle(points) {
  if (!Array.isArray(points) || points.length<4 || !points.every(p=>
    Array.isArray(p) && p.length===2 && p.every(Number.isFinite))) return null;
  const xs=points.map(p=>p[0]), ys=points.map(p=>p[1]);
  const x=Math.min(...xs), y=Math.min(...ys), u=Math.max(...xs), v=Math.max(...ys);
  if (x>=u || y>=v) return null;
  let area=0;
  for (let i=0;i<points.length;i++) {
    const [a,b]=points[i], [c,d]=points[(i+1)%points.length];
    if (a!==c && b!==d) return null;
    area+=a*d-b*c;
  }
  return Math.abs(area)===2*(u-x)*(v-y) ? {x,y,u,v} : null;
}

export function volumeModel(floors,scene) {
  if (![2,3].includes(floors?.length) || scene?.quantities?.storeys!==floors.length ||
      !scene.elements?.length || !floors[0]?.envelope) return null;
  const {width,depth,wall}=floors[0].envelope;
  const W=Math.round(width*1000), D=Math.round(depth*1000), T=Math.round(wall*1000);
  const stair=floors[0].level?.stairs;
  if (![W,D,T,stair?.floor_height_mm,stair?.box?.[0],stair?.flight_width_mm].every(n=>Number.isFinite(n)&&n>0)) return null;
  const H=stair.floor_height_mm;
  const parts=[];
  for (const [i,f] of floors.entries()) {
    if (f.level?.index!==i || f.level.elevation_mm!==i*H || f.level.stairs?.floor_height_mm!==H ||
        f.envelope?.width!==width || f.envelope.depth!==depth || f.envelope.wall!==wall) return null;
  }
  for(const e of scene.elements) {
    const r=rectangle(e.polygon);
    if(!r || r.x<0 || r.u>W || r.y<0 || r.v>D || !Number.isInteger(e.index) ||
       !floors[e.index] || !Number.isFinite(e.z) || !Number.isFinite(e.height) || e.height<=0 ||
       !["wall","partition","window","door","slab","stair","roof","parapet"].includes(e.kind)) return null;
    parts.push({...r,index:e.index,kind:e.kind,z:e.z,w:e.z+e.height,tag:e.tag});
  }
  if (floors.some((_,i)=>!parts.some(p=>p.index===i&&p.kind==="slab"&&p.w===i*H) ||
      !parts.some(p=>p.index===i&&p.kind==="wall"&&p.w===(i+1)*H-200))) return null;
  const top=floors.length*H-200;
  const firstFlight=Math.round(stair.box[0]+stair.flight_width_mm/2);
  // Historical studies have no roof. Never fabricate it on an old section.
  const roofs=parts.filter(p=>p.kind==="roof");
  const parapets=parts.filter(p=>p.kind==="parapet");
  const roof=roofs[0];
  if (roofs.length>1 || (parapets.length && !roof) ||
      (roof && (roof.index!==floors.length-1 || roof.z!==top || roof.w!==top+200 ||
       roof.x!==0 || roof.y!==0 || roof.u!==W || roof.v!==D ||
       parapets.some(p=>p.index!==roof.index || p.z<roof.w)))) return null;
  const crown=Math.max(top,roof?.w||0,...parapets.map(p=>p.w));
  // The drawing service supplies a placement only when access and pull-back fit.
  // Keep the approved floors immutable. Old studies may have no overlay.
  const ground=floors[0], objects=ground.objects||[], group=scene.meal;
  const include=Array.isArray(group)&&[5,7].includes(group.length)&&
    group.filter(o=>o?.kind==="dining_table").length===1&&
    group.every(o=>o&&["dining_table","dining_chair"].includes(o.kind)&&
      o.cell===group[0].cell&&rectangle(o.polygon))&&
    !objects.some(o=>o.kind==="dining_table");
  const display=include?[{...ground,objects:objects.concat(group)},...floors.slice(1)]:floors;
  return {W,D,T,H,top,crown,firstFlight,floors:display,parts};
}

// View from outside. Looking at the north face, east is on the left.
// Section A looks east, B looks north. Objects exactly on the plane
// are included on the retained side only.
export function projection(model,side,axis,offset) {
  const section=side==="section";
  const direction=section?(axis==="x"?"west":"south"):side;
  const alongY=direction==="east" || direction==="west";
  const horizon=alongY?model.D:model.W;
  const reverse=direction==="north" || direction==="west";
  const forward=direction==="south" || direction==="west";
  const lines=[];
  for(const p of model.parts) {
    const a=alongY?p.x:p.y, b=alongY?p.u:p.v;
    const start=alongY?p.y:p.x, end=alongY?p.v:p.u;
    const gap=forward?a:(alongY?model.W:model.D)-b;
    if (section) {
      if(b<=offset) continue;
    } else {
      // Only panel infills embedded in this external wall. Piers and
      // lintels between them form one continuous façade in elevation.
      if ((p.kind!=="door" && p.kind!=="window") || gap>=model.T ||
          (forward?b:(alongY?model.W:model.D)-a)>model.T) continue;
    }
    lines.push({kind:p.kind,index:p.index,tag:p.tag,start:reverse?horizon-end:start,
      span:end-start,z:p.z,height:p.w-p.z,depth:gap,cut:section&&a<offset});
  }
  lines.sort((a,b)=>b.depth-a.depth);
  return {lines,horizon};
}

function furnish(floors) {
  // Indicative extrusions of verified object footprints for the viewer.
  // Never write these into the IFC model, dimensioned views or quantities.
  const heights={sofa:440,table:400,desk:740,chair:440,dining_table:752,dining_chair:440,storage:1950,
    counter:880,wardrobe:2230,bed:450,shower:85,toilet:460,basin:830};
  const items=[];
  for (const [index,f] of floors.entries()) {
    const z=f.level.elevation_mm;
    for (const obj of f.objects||[]) {
      const r=rectangle(obj.polygon);
      const h=heights[obj.kind];
      if (!r || !Number.isFinite(h)) continue;
      const {x,y,u,v}=r;
      const kind=["sofa","bed","chair","dining_chair"].includes(obj.kind)?"linen":
        ["shower","toilet","basin"].includes(obj.kind)?"ceramic":"wood";
      const topOnly=["desk","table","dining_table"].includes(obj.kind) && Math.min(u-x,v-y)>180;
      items.push({...r,index,z:topOnly?z+h-65:z,w:z+h,kind});
      if (topOnly) for(const a of [x+25,u-75])for(const b of [y+25,v-75]) {
        items.push({index,x:a,y:b,u:a+50,v:b+50,z,w:z+h-65,kind});
      }
      // Upholstery and fitting relief stays inside each plan footprint.
      // Choose the bed head closest to its room boundary.
      const room=rectangle(f.cells?.find(c=>c.number===obj.cell)?.polygon) ||
        {x:0,y:0,u:f.width*1000,v:f.depth*1000};
      const along=["bed","toilet"].includes(obj.kind)?u-x<v-y:u-x>=v-y;
      const nearest=along?y-room.y<=room.v-v:x-room.x<=room.u-u;
      const width=along?u-x:v-y, depth=along?v-y:u-x;
      function detail(a,b,l,d,height,material) {
        if(width<a+l||depth<b+d||l<=0||d<=0)return;
        const near=nearest?b:depth-b-d;
        const left=x+(along?a:near),base=y+(along?near:a);
        items.push({index,x:left,y:base,u:left+(along?l:d),v:base+(along?d:l),
          z:z+h,w:z+height,kind:material});
      }
      if(obj.kind==="sofa"){
        detail(0,0,width,150,795,"linen");
        detail(0,150,135,depth-150,620,"linen");
        detail(width-135,150,135,depth-150,620,"linen");
        const size=(width-270)/3;
        for(let i=0;i<3;i++)detail(139+size*i,157,size-8,depth-165,490,"cushion");
      }else if(obj.kind==="bed"){
        const count=width>=1290?2:1, span=width/count;
        detail(0,0,width,65,880,"wood");
        for(let i=0;i<count;i++)detail(i*span+span*.1,130,span*.8,375,575,"ceramic");
        detail(0,590,width,depth-590,520,"cushion");
        detail(0,depth-350,width,245,535,"linen");
      }else if(obj.kind==="chair")detail(0,0,width,42,780,"linen");
      else if(obj.kind==="toilet")detail(0,0,width,170,800,"ceramic");
      else if(obj.kind==="counter") {
        detail(0,0,width,depth,910,"ceramic");
        detail(80,65,510,depth-130,920,"linen");
        for(let cut=0;cut<4;cut++)detail(width-610+285*(cut%2),55+230*Math.floor(cut/2),200,190,920,"frame");
      }
    }
  }
  return items;
}

function frames(part) {
  if (!["door","window"].includes(part.kind)) return [part];
  const {x,y,u,v,z,w}=part;
  const along=u-x>v-y;
  const span=along?u-x:v-y;
  if(span<200) return [part];
  const trim=(start,end,lo,hi)=>({
    ...part,kind:"frame",z:lo,w:hi,
    ...(along?{x:x+start,u:x+end,y:y-8,v:v+8}:{y:y+start,v:y+end,x:x-8,u:u+8})
  });
  const result=[part,trim(0,55,z,w),trim(span-55,span,z,w),trim(55,span-55,w-55,w)];
  if(part.kind==="window"){
    result.push(trim(55,span-55,z,z+55));
    const panes=Math.ceil(span/1300);
    for(let i=1;i<panes;i++)result.push(trim(span*i/panes-19,span*i/panes+19,z+55,w-55));
  }
  return result;
}

export function displayBoxes(model,{mode,axis,offset,storey,furnished}) {
  const all=model.parts.flatMap(frames);
  if (furnished) all.push(...furnish(model.floors));
  const result=[];
  for (const p of all) {
    if(storey>=0 && storey!==p.index) continue;
    let {x,y,z,u,v,w}=p;
    const cap=p.index*model.H+1250;
    let edge="";
    if (mode==="slice") {
      if(axis==="x" && x<offset){x=offset;edge="x";}
      if(axis==="y" && y<offset){y=offset;edge="y";}
    } else if(mode==="plan") {
      if(w>cap){w=cap;edge="z";}
      if(["door","window","frame"].includes(p.kind)) continue;
    } else if(mode==="explode" && storey<0) {
      z+=p.index*2100;
      w+=p.index*2100;
    }
    if(x>=u||y>=v||z>=w)continue;
    result.push({x,y,z,u,v,w,kind:p.kind,edge});
  }
  return result;
}

// Intersect each room polygon with the selected section. A label is placed
// only inside the widest interval. This also handles a non-convex room.
export function sectionSpaces(model,axis,offset) {
  const alongY=axis==="x";
  const labels=[];
  for(const floor of model.floors){
    for(const c of floor.cells||[]){
      const points=c.polygon;
      if(c.role==="stairs"||!points?.length||!c.name)continue;
      const crossings=[];
      for(let j=0;j<points.length;j++){
        const a=points[j],b=points[(j+1)%points.length];
        const i=alongY?0:1;
        if((a[i]<=offset)===(b[i]<=offset))continue;
        const t=(offset-a[i])/(b[i]-a[i]);
        const pos=a[1-i]+t*(b[1-i]-a[1-i]);
        crossings.push(alongY?model.D-pos:pos);
      }
      crossings.sort((a,b)=>a-b);
      let best=0,x=0;
      for(let j=0;j+1<crossings.length;j+=2){
        const span=crossings[j+1]-crossings[j];
        if(span>best){best=span;x=(crossings[j+1]+crossings[j])/2;}
      }
      if(best>0)labels.push({x,span:best,name:c.name,number:c.number,z:floor.level.elevation_mm});
    }
  }
  return labels;
}
