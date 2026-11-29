// Render only the selected mesh supplied by the server, in a separate WebGL context.
let runtime;
function filamentRuntime() {
  if (!runtime) {
    runtime = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "/massing/filament/filament.js";
      const fail = () => {
        clearTimeout(timeout);
        script.remove();
        reject(Error("تعذّر تحميل مصيّر Filament. أعد المحاولة."));
      };
      const timeout = setTimeout(fail, 30000);
      script.onload = () => window.Filament.init([], () => {
        clearTimeout(timeout);
        resolve(window.Filament);
      });
      script.onerror = fail;
      document.head.append(script);
    }).catch(error => { runtime = undefined; throw error; });
  }
  return runtime;
}

const yUp = ([x, y, z]) => [x, z, -y];
const linear = value => value <= .04045 ? value / 12.92 : ((value + .055) / 1.055) ** 2.4;

function encodeMesh(faces) {
  const positions = [], normals = [], colors = [];
  const min = [Infinity, Infinity, Infinity], max = [-Infinity, -Infinity, -Infinity];
  for (const [vertices, hex] of faces) {
    const rgb = [1, 3, 5].map(i => linear(parseInt(hex.slice(i, i + 2), 16) / 255));
    for (let index = 1; index < vertices.length - 1; index++) {
      const points = [vertices[0], vertices[index], vertices[index + 1]].map(yUp);
      const [a, b, c] = points;
      const u = b.map((v, axis) => v - a[axis]), v = c.map((w, axis) => w - a[axis]);
      const normal = [u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0]];
      const length = Math.hypot(...normal);
      if (!length) continue;
      for (const point of points) {
        positions.push(...point);
        normals.push(...normal.map(value => value / length));
        colors.push(...rgb);
        point.forEach((value, axis) => {
          min[axis] = Math.min(min[axis], value);
          max[axis] = Math.max(max[axis], value);
        });
      }
    }
  }
  const count = positions.length / 3;
  if (!count) throw Error("لا توجد أسطح صالحة للرندر.");
  const arrays = [positions, normals, colors].map(values => Float32Array.from(values));
  const length = arrays.reduce((sum, values) => sum + values.byteLength, 0);
  const document = {
    asset: {version: "2.0"}, scene: 0, scenes: [{nodes: [0]}], nodes: [{mesh: 0}],
    meshes: [{primitives:[{attributes:{POSITION:0,NORMAL:1,COLOR_0:2},material:0}]}],
    materials:[{doubleSided:true,pbrMetallicRoughness:{metallicFactor:0,roughnessFactor:.82}}],
    buffers:[{byteLength:length}],
    bufferViews:arrays.map((values,index)=>({buffer:0,byteOffset:index*values.byteLength,byteLength:values.byteLength})),
    accessors:arrays.map((_,index)=>({bufferView:index,componentType:5126,count,type:"VEC3",
      ...(index===0?{min,max}:{})})),
  };
  const json = new TextEncoder().encode(JSON.stringify(document));
  const padded = Math.ceil(json.length / 4) * 4;
  const glb = new Uint8Array(28 + padded + length);
  const header = new DataView(glb.buffer);
  [0x46546c67,2,glb.length,padded,0x4e4f534a].forEach((v,i)=>header.setUint32(i*4,v,true));
  glb.fill(32,20,20+padded);glb.set(json,20);
  header.setUint32(20+padded,length,true);header.setUint32(24+padded,0x004e4942,true);
  arrays.forEach((values,index)=>glb.set(new Uint8Array(values.buffer),28+padded+index*values.byteLength));
  return glb;
}

function configureCamera(F, camera, shot, center, diameter, aspect) {
  const {yaw,pitch,zoom,side} = shot;
  const distance=diameter*1.18/zoom;
  const offset=[-Math.sin(yaw)*Math.cos(pitch),-Math.cos(yaw)*Math.cos(pitch),Math.sin(pitch)];
  camera.lookAt(yUp(center.map((value,index)=>value+offset[index]*distance)),yUp(center),[0,1,0]);
  if (side) {
    const halfWidth=diameter*1.14/(2*zoom);
    camera.setProjection(F.Camera$Projection.ORTHO,-halfWidth,halfWidth,-halfWidth/aspect,halfWidth/aspect,.01,diameter*10);
  } else {
    camera.setProjectionFov(2*Math.atan(18/43)*180/Math.PI,aspect,.01,diameter*10,F.Camera$Fov.HORIZONTAL);
  }
}

export async function captureFilament(faces, shot, center, diameter, progress) {
  progress({percent:10,detail:"تحميل مصيّر Filament"});
  const F=await filamentRuntime();
  const canvas=document.createElement("canvas");
  canvas.width=1920;canvas.height=1080;
  const engine=F.Engine.create(canvas);
  const entities=F.EntityManager.get();
  const cameraEntity=entities.create(), key=entities.create(), fill=entities.create();
  try {
    const scene=engine.createScene(), view=engine.createView(), renderer=engine.createRenderer();
    const swap=engine.createSwapChain(), camera=engine.createCamera(cameraEntity);
    view.setViewport([0,0,canvas.width,canvas.height]);view.setScene(scene);view.setCamera(camera);
    configureCamera(F,camera,shot,center,diameter,canvas.width/canvas.height);
    renderer.setClearOptions({clear:true,clearColor:[.90,.89,.86,1]});
    for (const [entity,direction,intensity,shadows] of [
      [key,[-.5,-1,-.6],95000,true],[fill,[.5,-1,.9],35000,false],
    ]) {
      F.LightManager.Builder(F.LightManager$Type.DIRECTIONAL).direction(direction)
        .intensity(intensity).castShadows(shadows).build(engine,entity);
      scene.addEntity(entity);
    }
    const ambient=F.IndirectLight.Builder().irradianceSh(1,[.26,.27,.30])
      .intensity(26000).build(engine);
    scene.setIndirectLight(ambient);
    progress({percent:40,detail:"تهيئة هندسة الكتلة المختارة"});
    const loader=engine.createAssetLoader(), asset=loader.createAsset(encodeMesh(faces));
    if (!asset) throw Error("تعذّر تجهيز الكتلة للرندر في المتصفح.");
    await new Promise(resolve=>asset.loadResources(resolve,null,location.href));
    for (const entity of asset.getEntities()) scene.addEntity(entity);
    progress({percent:75,detail:"حساب الإضاءة والتقاط الصورة"});
    await new Promise(requestAnimationFrame);
    renderer.render(swap,view);
    engine.execute();
    const blob=await new Promise(resolve=>canvas.toBlob(resolve,"image/png"));
    if (!blob) throw Error("تعذّر حفظ صورة الرندر.");
    return {blob,width:canvas.width,height:canvas.height};
  } finally {
    F.Engine.destroy(engine);
    [cameraEntity,key,fill].forEach(entity=>entities.destroy(entity));
  }
}
