// Export .glb glTF 2.0 + KHR_gaussian_splatting (ratifié Khronos, vérifié
// 2026-12-19) avec repli COLOR_0 : un lecteur classique voit un nuage de
// points coloré, un moteur compatible voit les ellipses. 100 % local.
export const SH_C0 = 0.2820947917738781;
const clamp01 = v => v < 0 ? 0 : v > 1 ? 1 : v;
const align4 = n => (n + 3) & ~3;

export function exportGaussianSplattingGlb(input, options = {}) {
  const { sceneName = 'Creation_PRISME', taille = 0.02 } = options;
  const count = input.count;
  if (!count) throw new RangeError('Scène vide');
  const pos = new Float32Array(count*3), col = new Float32Array(count*3),
    rot = new Float32Array(count*4), sca = new Float32Array(count*3),
    opa = new Float32Array(count), sh0 = new Float32Array(count*3);
  const min=[1e9,1e9,1e9], max=[-1e9,-1e9,-1e9];
  for (let i=0;i<count;i++){
    const i3=i*3, i4=i*4;
    for(let a=0;a<3;a++){ const v=input.positions[i3+a]||0; pos[i3+a]=v;
      if(v<min[a])min[a]=v; if(v>max[a])max[a]=v;
      const c=clamp01(input.colors?input.colors[i3+a]:0.8); col[i3+a]=c;
      sh0[i3+a]=(c-0.5)/SH_C0; sca[i3+a]=taille; }
    rot[i4+3]=1; opa[i]=input.opacities?clamp01(input.opacities[i]):1;
  }
  const sections=[pos,col,rot,sca,opa,sh0]; const views=[]; let off=0;
  for(const s of sections){views.push({buffer:0,byteOffset:off,byteLength:s.byteLength});off+=align4(s.byteLength);}
  const bin=new Uint8Array(align4(off));
  sections.forEach((s,i)=>bin.set(new Uint8Array(s.buffer,s.byteOffset,s.byteLength),views[i].byteOffset));
  const acc=(v,t,extra={})=>({bufferView:v,componentType:5126,count,type:t,...extra});
  const doc={asset:{version:'2.0',generator:'PRISME Studio (local)'},
    extensionsUsed:['KHR_gaussian_splatting'],scene:0,
    scenes:[{name:sceneName,nodes:[0]}],nodes:[{name:'SceneSpatiale',mesh:0}],
    meshes:[{name:'VolumeSpatial',primitives:[{mode:0,attributes:{
      POSITION:0,COLOR_0:1,'KHR_gaussian_splatting:ROTATION':2,
      'KHR_gaussian_splatting:SCALE':3,'KHR_gaussian_splatting:OPACITY':4,
      'KHR_gaussian_splatting:SH_DEGREE_0_COEF_0':5},
      extensions:{KHR_gaussian_splatting:{kernel:'ellipse',
        colorSpace:'srgb_rec709_display',projection:'perspective',
        sortingMethod:'cameraDistance'}}}]}],
    buffers:[{byteLength:bin.byteLength}],bufferViews:views,
    accessors:[acc(0,'VEC3',{min,max}),acc(1,'VEC3'),acc(2,'VEC4'),
      acc(3,'VEC3'),acc(4,'SCALAR'),acc(5,'VEC3')]};
  const raw=new TextEncoder().encode(JSON.stringify(doc));
  const jsonLen=align4(raw.byteLength), json=new Uint8Array(jsonLen);
  json.set(raw); json.fill(0x20,raw.byteLength);
  const total=12+8+jsonLen+8+bin.byteLength, glb=new Uint8Array(total);
  const dv=new DataView(glb.buffer);
  dv.setUint32(0,0x46546c67,true); dv.setUint32(4,2,true); dv.setUint32(8,total,true);
  dv.setUint32(12,jsonLen,true); dv.setUint32(16,0x4e4f534a,true); glb.set(json,20);
  const b=20+jsonLen; dv.setUint32(b,bin.byteLength,true); dv.setUint32(b+4,0x004e4942,true);
  glb.set(bin,b+8);
  return {bytes:glb,stats:{splatCount:count,byteLength:total,octetsParPoint:68}};
}

export function validerGlb(bytes){
  const dv=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
  if(dv.getUint32(0,true)!==0x46546c67) throw new Error('magic');
  if(dv.getUint32(8,true)!==bytes.byteLength) throw new Error('longueur');
  const jl=dv.getUint32(12,true);
  const doc=JSON.parse(new TextDecoder().decode(bytes.subarray(20,20+jl)));
  if(!doc.extensionsUsed.includes('KHR_gaussian_splatting')) throw new Error('extension');
  if(doc.extensionsRequired) throw new Error('repli COLOR_0 bloqué');
  const prim=doc.meshes[0].primitives[0];
  if(prim.mode!==0||prim.attributes.COLOR_0===undefined) throw new Error('primitive');
  return {ok:true,points:doc.accessors[0].count};
}
