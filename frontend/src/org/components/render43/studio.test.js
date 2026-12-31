import {PerspectiveCamera,Vector3} from "three";
import {direction,describe,palette} from "./directions";
import {initialStyle,pose} from "./engine";
import {defaultAzimuth,sunPosition} from "./light";
import {restore} from "./memory";
import {webm,vp8} from "./motion";
import {portfolio} from "./portfolio";

test("local commands preview only recognized presentation changes",()=>{
  expect(direction("Ivoire, noyer, zellige, crépuscule")).toEqual({facade:"ivory",wood:"walnut",floor:"zellige",time:"dusk"});
  expect(direction("Golden hour, dry garden, oak, bronze")).toEqual({time:"honey",garden:"dry",floor:"oak",trim:"bronze"});
  expect(direction("Sable, sans jardin et sans mobilier")).toEqual({facade:"sand",garden:"none",furnished:false});
  expect(describe({time:"dawn",wood:"walnut"},true)).toBe("Noyer · Matin");
  expect(direction("Modifier les murs en sable")).toBeNull();
  expect(direction("matin et nuit")).toBeNull();
  expect(direction("ajoute une fenêtre, olive")).toBeNull();
  expect(direction("noir".repeat(90))).toBeNull();
  expect(direction("brique")).toBeNull();
});
test("camera file cannot inject project information or unsafe camera values",()=>{
  const read=o=>restore(JSON.stringify({format:"SMK-CAMERA-43",style:{...initialStyle,...o}}),[{id:"entry"}]);
  expect(read({project:"address",coordinates:[1,2],shell:false})).toEqual(initialStyle);
  for(const item of [{turn:-380},{zoom:9},{tilt:"zero"},{view:"room-1-2"},{garden:"private"},{detail:1}])expect(()=>read(item)).toThrow();
  expect(()=>restore("x".repeat(6145),[])).toThrow();
});
test("sun direction follows azimuth and every lighting preset points down onto the site",()=>{
  for(const [key] of palette.time){
    const p=sunPosition(key,defaultAzimuth(key));
    expect(p.y).toBeGreaterThan(0);
    expect(p.length()).toBeCloseTo(1);
  }
  expect(sunPosition("honey",90).x).toBeGreaterThan(0);
  expect(sunPosition("noon",0).z).toBeLessThan(0);
});
test("reference house corners stay in frame through the exterior tour",()=>{
  for(const top of [5800,8800])for(const id of ["entry","street","sky","back"])for(const delta of [-19,0,19]){
    const camera=new PerspectiveCamera(40,1.6,.045,600);
    const m={W:10600,D:8800,T:200,top,parts:[{kind:"door",index:0,v:8725}]};
    pose(camera,m,{id},initialStyle,delta);
    camera.updateMatrixWorld(true);
    for(const x of [0,10.6])for(const y of [0,top/1000+.64])for(const z of [-8.8,0]){
      const v=new Vector3(x,y,z).project(camera);
      expect(Math.abs(v.x)).toBeLessThan(1);
      expect(Math.abs(v.y)).toBeLessThan(1);
      expect(Math.abs(v.z)).toBeLessThan(1);
    }
  }
});
test("client collection only embeds local JPEGs and escaped text",()=>{
  const shot={style:initialStyle,label:"</main><script>1</script>",url:"data:image/jpeg;base64,ZWZm"};
  const result=portfolio([shot,shot],"<img onerror=alert()>",true);
  expect(result).not.toContain("<script>");
  expect(result).not.toContain("<img onerror");
  expect(result.match(/<section/g)).toHaveLength(2);
  expect(result).toContain("default-src 'none'");
  expect(()=>portfolio([{...shot,url:"https://example.test/"}],"",false)).toThrow();
  expect(()=>portfolio(Array(7).fill(shot),"",false)).toThrow();
});
test("video encoder rejects invalid WebP payloads, limits clip duration, emits WebM",()=>{
  const b=Uint8Array.from(Array.from("RIFF....WEBPVP8 ").map(c=>c.charCodeAt(0)).concat([11,0,0,0],Array(11).fill(3)));
  expect(vp8(b).length).toBe(11);
  expect(()=>vp8(b.slice(0,29))).toThrow();
  expect(()=>vp8(new Uint8Array(0))).toThrow();
  const data=webm([vp8(b)],640,400,15);
  expect(data.type).toBe("video/webm");
  expect(data.size).toBeGreaterThan(100);
  expect(()=>webm([],1,1,1)).toThrow();
});
