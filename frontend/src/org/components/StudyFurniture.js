import { BoxGeometry, Color, CylinderGeometry, Group, InstancedMesh, Matrix4, MeshStandardMaterial, Vector3 } from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";

const oak = "#c19162", walnut = "#855535", steel = "#343e42", chrome = "#aab8ba";
const linen = "#f4e7d1", porcelain = "#fbfaf4", jade = "#49847e", clay = "#c26443", navy = "#30465d";

function bounds({kind, polygon}) {
  const xs = polygon.map(p => p[0]), ys = polygon.map(p => p[1]);
  const x = Math.min(...xs), y = Math.min(...ys);
  const w = Math.max(...xs) - x, d = Math.max(...ys) - y;
  return {kind, x:x+w/2, y:y+d/2, w, d};
}

// The furnishing schedule specifies rectangles. Orient their backs against
// the nearest room edge, except for chairs which face their table or desk.
function orientation(item, items, rooms) {
  const {kind, x, y, w, d} = item;
  const room = rooms.find(r => Math.abs(x-r.x)<r.w/2 && Math.abs(y-r.y)<r.d/2);
  const table = kind==="chair" ? "desk" : kind==="dining_chair" ? "dining_table" : null;
  const target = table && items.find(o => o.kind===table);
  let cross = ["bed","toilet"].includes(kind) ? w>d : d>w;
  if (target) cross = Math.abs(x-target.x)>Math.abs(y-target.y);
  if (kind==="fridge") cross = true;
  if (kind==="washer" || kind==="shower") cross = false;
  const reference = target || room || item;
  const dx = x-reference.x, dy = y-reference.y;
  return cross ? (dx>0 ? -Math.PI/2 : Math.PI/2) : (dy<0 ? Math.PI : 0);
}

// Each stamp uses relative XY within the approved footprint and metres
// above the current floor. Heights and colours are schematic only.
function detail(kind, box, soft, disc, drum, width, height) {
  function legs(h, wood=walnut) {
    for (const x of [.09,.91]) for (const y of [.1,.9]) box(wood,x,y,0,.044/width,.08,h);
  }
  function sink(x, w, z) {
    box(chrome,x,.42,z,w,.62,.012);
    box("#718891",x,.42,z+.012,w*.84,.50,.008);
    box(steel,x,.82,z,.031/width,.05,.25);
    box(steel,x,.685,z+.23,.031/width,.29,.025);
  }
  switch (kind) {
    case "bed":
      box(walnut,.5,.5,0,.88,.90,.18);
      soft(oak,.5,.5,.18,1,1,.16);
      soft(walnut,.5,.975,.31,1,.05,.70);
      soft(porcelain,.5,.48,.32,.974,.91,.23);
      soft(jade,.5,.335,.47,.998,.66,.15);
      soft(linen,.5,.642,.615,.99,.08,.04);
      soft(clay,.5,.14,.615,.997,.16,.04);
      for (const x of [.26,.74]) soft(linen,x,.813,.55,.44,.21,.13);
      break;
    case "sofa":
      legs(.16);
      box(walnut,.5,.5,.15,.98,.94,.07);
      soft(jade,.5,.5,.22,1,1,.17);
      soft(jade,.5,.92,.37,.98,.16,.47);
      for (const x of [.05,.95]) soft(jade,x,.46,.35,.10,.89,.31);
      for (const x of [.302,.698]) {
        soft("#7da29a",x,.36,.38,.39,.70,.11);
        soft("#6d968d",x,.774,.44,.39,.17,.44);
      }
      soft(clay,.201,.6,.49,.18,.21,.33);
      soft(linen,.79,.59,.49,.19,.21,.36);
      break;
    case "chair":
    case "dining_chair":
      legs(.42);
      soft(kind==="chair" ? navy : jade,.5,.47,.415,.98,.92,.09);
      soft(oak,.5,.935,.40,.95,.13,.46);
      break;
    case "desk":
    case "table":
    case "dining_table": {
      const z = kind==="table" ? .42 : .76;
      legs(z-.05);
      soft(oak,.5,.5,z-.05,1,1,.05);
      if (kind==="desk") {
        box(steel,.5,.48,z,.34,.38,.022);
        box(navy,.5,.652,z,.34,.034,.31);
        box(chrome,.5,.446,z+.022,.28,.21,.008);
        box(clay,.178,.36,z,.135,.42,.027);
      } else if (kind==="dining_table") {
        for (const x of [.25,.75]) for (const y of [.21,.79]) {
          disc(linen,x,y,z,.21,.335,.014);
          disc(porcelain,x,y,z+.014,.15,.24,.009);
        }
        disc(clay,.5,.5,z,.105,.17,.16);
      } else {
        box(navy,.40,.5,z,.27,.34,.026);
        box(linen,.40,.5,z+.026,.22,.32,.022);
        disc(clay,.72,.51,z,.17,.28,.14);
      }
      break;
    }
    case "wardrobe":
    case "storage":
    case "counter": {
      const h = kind==="wardrobe" ? 2.08 : kind==="storage" ? 1.24 : .9;
      const n = Math.max(2, Math.round(width/.55));
      box(walnut,.5,.52,0,.97,.90,.12);
      box(walnut,.5,.54,.12,1,.92,h-.17);
      for (let i=0;i<n;i++) {
        box(oak,(i+.5)/n,.053,.12,.968/n,.077,h-.18);
        box(steel,(i+.79)/n,.012,Math.min(h-.30,.94),.018/width,.024,.16);
      }
      box(kind==="counter" ? linen : oak,.5,.5,h-.05,1,1,.05);
      if (kind==="counter") {
        sink(.24,.25,h);
        box(steel,.75,.5,h,.27,.81,.015);
        for (const x of [.69,.81]) for (const y of [.315,.685]) disc("#627072",x,y,h+.015,.075,.27,.005);
      }
      break;
    }
    case "fridge":
      soft(chrome,.5,.53,0,1,.94,1.84);
      box(steel,.5,.053,.62,.97,.016,.024);
      box(steel,.10,.04,.76,.045,.055,.61);
      break;
    case "washer":
      soft(porcelain,.5,.53,0,1,.94,.86);
      drum(steel,.5,.065,.215,.74,.08,.444);
      drum(navy,.5,.04,.26,.59,.08,.354);
      box(chrome,.5,.055,.73,.92,.02,.09);
      break;
    case "basin":
      box(oak,.5,.52,.14,.95,.94,.64);
      soft(porcelain,.5,.5,.78,1,1,.094);
      sink(.5,.80,.874);
      break;
    case "toilet":
      disc(porcelain,.5,.387,0,.78,.68,.38);
      soft(porcelain,.5,.839,0,.98,.32,.79);
      disc(porcelain,.5,.344,.38,1,.68,.07);
      disc("#c2d0cc",.5,.344,.45,.67,.49,.008);
      break;
    case "shower":
      box(porcelain,.5,.5,0,1,1,.081);
      box("#c1d5cf",.5,.5,.081,.94,.94,.006);
      disc(steel,.5,.5,.087,.11,.11,.008);
      box(chrome,.5,.968,.087,.04,.04,1.993);
      box(steel,.5,.93,1.00,.225,.09,.06);
      box(chrome,.5,.805,2.05,.04,.36,.03);
      disc(steel,.5,.626,2.03,.25,.25,.036);
      break;
    case "guardrail": {
      const h = width>1.1 ? height : 1;
      const n = Math.ceil(width/.13);
      box(steel,.5,.5,0,1,.50,.04);
      for (let i=0;i<=n;i++) box(steel,.017+.966*i/n,.5,.04,.022/width,.30,h-.09);
      box(oak,.5,.5,h-.05,1,.84,.05);
      break;
    }
    default: break;
  }
}

export function furnish(objects, cells, floor) {
  const group = new Group();
  const items = objects.map(bounds), rooms = cells.map(bounds);
  // Stop the central stair screen at handrail height on the top landing.
  const screen = floor?.elements?.some(e => e.kind==="stair") ? floor.height_mm/1000 : 1;
  const batches = [[],[],[],[]];
  for (const item of items) {
    const angle = orientation(item, items, rooms);
    const cross = Math.abs(angle)===Math.PI/2;
    const width = (cross ? item.d : item.w)/1000, depth = (cross ? item.w : item.d)/1000;
    const base = new Matrix4().makeRotationZ(angle).setPosition(item.x/1000,item.y/1000,0);
    const stamp = type => (color,x,y,z,w,d,h) => {
      const local = new Matrix4().makeTranslation((x-.5)*width,(y-.5)*depth,z+h/2);
      local.scale(new Vector3(w*width,d*depth,h));
      batches[type].push([local.premultiply(base), color]);
    };
    detail(item.kind,stamp(0),stamp(1),stamp(2),stamp(3),width,screen);
  }
  const shapes = [
    () => new BoxGeometry(),
    () => new RoundedBoxGeometry(1,1,1,1,.098),
    () => new CylinderGeometry(.5,.5,1,20).rotateX(Math.PI/2),
    () => new CylinderGeometry(.5,.5,1,20)
  ];
  batches.forEach((pieces,i)=>{
    if (!pieces.length) return;
    const mesh = new InstancedMesh(shapes[i](),new MeshStandardMaterial({roughness:.72}),pieces.length);
    pieces.forEach(([matrix,color],j)=>{
      mesh.setMatrixAt(j,matrix);
      mesh.setColorAt(j,new Color(color));
    });
    mesh.castShadow = mesh.receiveShadow = true;
    group.add(mesh);
  });
  return group;
}
