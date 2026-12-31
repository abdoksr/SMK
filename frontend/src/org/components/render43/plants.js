// Procedural botanical study. Coordinates and lengths are in metres.
// All vegetation shares a single vertex-coloured mesh, including leaflets.
const {sin,cos,sqrt,PI}=Math;
const circle=2*PI;
const shade=(color,scale)=>[color[0]*scale,color[1]*scale,color[2]*scale];
const vec=(p,x,y,z)=>[p[0]+x,p[1]+y,p[2]+z];
const polar=(p,r,a,h)=>vec(p,r*cos(a),h,r*sin(a));

export function nursery(mesh,random,detail,dry){
  const {tri,quad,tube,paint,contact}=mesh;
  const wave=()=>random()-.5;
  const pick=list=>paint(list[Math.floor(random()*list.length)]);
  function palm(x,y,z,height,tilt,small=false){
    contact?.(x,y,z,.95);
    const base=[x,y,z],a=random()*circle,scale=small?.66:Math.min(1.13,height*.17);
    const trunk=t=>polar(base,tilt*t*(2-t),a,t*height);
    const rings=Math.round(height/(small?.63:detail?.18:.245));
    const radius=t=>scale*(.184+.12*Math.pow(1-t,6)+.08*Math.pow(t,6));
    for(let i=0;i<rings;i++){
      const t=i/rings, next=(i+1)/rings;
      tube(trunk(t),trunk(next),radius(t),radius(next)*1.12,
        shade(pick(["#846247","#785a42","#916e50","#74523d"]),.92+random()*.2),small?5:8);
    }
    const crown=trunk(1);
    // Alternate arcs leave a lacy outline rather than a solid disc.
    const count=small?9:detail?24:17;
    for(let i=0;i<count;i++){
      const leafAngle=i*2.39996+.19*wave(),layer=(i+.45*wave())/count;
      const length=(2.76+wave()*.76)*scale, rise=1.48+layer*2.35;
      const leaf=shade(pick(["#48623b","#738344","#617738","#4b6328","#8e994e"]),.62+layer*.55);
      const rib=shade(leaf,1.58);
      const arc=t=>polar(crown,(1-.65*layer**4)*length*t,leafAngle,
        (rise*t-(3.1-layer*1.52)*t*t-.15)*scale);
      const n=small?6:detail?19:13;
      let p=arc(0);
      for(let j=1;j<=n;j++){
        const s=j/n,q=arc(s);
        const mid=polar(p,.027*scale,leafAngle+PI/2,-.01);
        const tip=polar(q,.027*scale,leafAngle+PI/2,-.01);
        quad(p,q,tip,mid,rib);
        const spread=(.088+.301*sin(Math.pow(s,.84)*PI))*scale;
        for(const sign of [-1,1]){
          const out=polar(q,spread*(.91+.25*random()),leafAngle+sign*(1.18-.48*s),-.21*scale+wave()*.18*scale);
          const end=polar(out,.085*scale,leafAngle,-.05*scale);
          const c=shade(leaf,.77+.48*random());
          if(small||!detail)tri(p,q,out,c);
          else quad(p,q,end,out,c,shade(c,1.2));
        }
        p=q;
      }
    }
  }

  function aloe(x,y,z,r,grass=false){
    contact?.(x,y,z,r*.73);
    const count=grass?(detail?32:17):(detail?20:14);
    const base=[x,y,z],tint=grass?pick(["#99904d","#a9925e","#aea457"]):
      pick(["#84936f","#769070","#759591","#77854f"]);
    for(let i=0;i<count;i++){
      const a=i*2.4+.12*wave(),t=i/count;
      const s=r*(1+wave()*.48);
      const tip=polar(base,s*(1-t)*.87,a,s*(grass?.7+t:.23+1.12*t));
      const center=polar(base,.37*s*(1-t),a,s*(grass?.67:.35+.18*t));
      const w=s*(grass?.035:.145);
      const left=polar(center,w,a+PI/2,-.06*s);
      const right=polar(center,-w,a+PI/2,-.06*s);
      const c=shade(tint,.52+.53*t+.14*wave());
      tri(base,left,tip,c,shade(c,1.52));
      if(!grass)tri(base,right,tip,shade(c,.74),shade(c,1.24));
    }
  }

  function cloud(center,r,flower,olive=false){
    const n=olive?(detail?69:35):detail?53:28;
    const leaf=olive?pick(["#65753e","#728353","#697749"]):
      pick(["#475e2d","#4f6c26","#315229"]);
    const blossom=flower?pick(["#bd3660","#b32955","#cd4564","#c64169"]):null;
    for(let j=0;j<n;j++){
      const a=circle*random(),h=random()*1.85-.92,rad=sqrt(1-h*h);
      const p=polar(center,rad*r*(.43+.58*random()),a,h*r*.79);
      const size=r*(.265+random()*.19),d=circle*random();
      const pink=flower&&random()<(h>-.25?.44:.12);
      const color=shade(pink?blossom:leaf,(.68+.46*random())*(1+h*.45));
      const b=polar(p,size,d+PI/2,size*.5);
      const e=polar(p,-size,d+PI/2,-size*.46);
      const tip=polar(p,size*.81,d,size*(.3+wave()));
      tri(b,e,tip,color,shade(color,1.3));
      tri(b,e,polar(p,-size*.71,d,size*.36),shade(color,.74),color);
    }
  }

  function olive(x,y,z,s){
    contact?.(x,y,z,s*.92);
    const base=[x,y,z],c=paint("#705842");
    let p=base;
    for(let j=0;j<4;j++){
      const q=vec(p,(j===0?.025:wave()*.38)*s,.3*s,.15*s*wave());
      tube(p,q,s*(.17-.022*j),s*(.15-.022*j),c,7);
      p=q;
    }
    for(let j=0;j<(detail?8:6);j++){
      const a=j*2.4;
      const q=polar(p,s*(.6+.32*wave()),a,s*(.72+wave()*.6));
      tube(p,q,.072*s,.035*s,c);
      for(let k=0;k<3;k++){
        const tip=polar(q,s*(.4+random()*.35),a+(k-1)*1.23,s*(.42+.45*random()));
        tube(q,tip,.035*s,.012*s,c);
        cloud(tip,(.43+random()*.35)*s,false,true);
      }
    }
  }

  function shrub(x,y,z,r){
    contact?.(x,y,z,r*1.35);
    const center=[x,y+r*.4,z];
    cloud(center,r*.73,!dry);
    for(let i=0;i<4;i++){
      cloud(polar(center,.57*r,i*PI/2,r*wave()*.46),.54*r,!dry);
    }
  }
  function urn(x,y,z,r){
    contact?.(x,y,z,r*1.35);
    const base=[x,y,z],clay=pick(["#b66d49","#ad5936","#d18b62"]);
    const profile=[[0,.56],[.19,.66],[.82,.97],[1.24,1],[1.7,.76],[1.74,.81],[1.88,.8],[1.91,.69]];
    for(let i=1;i<profile.length;i++){
      const [a,u]=profile[i-1],[b,v]=profile[i];
      tube(vec(base,0,a*r,0),vec(base,0,b*r,0),u*r,v*r,shade(clay,i===6?.82:1),16);
    }
    tube(vec(base,0,1.85*r,0),vec(base,0,1.87*r,0),.7*r,0,paint("#392c21"),16);
    aloe(x,y+1.86*r,z,r*1.55);
  }
  return {palm,aloe,olive,shrub,urn};
}
