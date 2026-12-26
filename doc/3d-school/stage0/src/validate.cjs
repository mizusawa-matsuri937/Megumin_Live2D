const fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto"),validator=require("gltf-validator");
const dir=path.join(__dirname,'../probe/'),raw=fs.readFileSync(dir+'Relay.vrm');
const g=JSON.parse(raw.subarray(20,20+raw.readUInt32LE(12)).toString());
const digest=crypto.createHash('sha256').update(raw).digest('hex');
const tris=g.meshes.flatMap(m=>m.primitives.map(p=>g.accessors[p.indices].count)).reduce((a,b)=>a+b)/3;
if(g.meshes.length!==47||g.nodes.some(n=>n.name==='Cube')||!g.extensions.VRMC_vrm||!g.extensions.VRMC_springBone) throw Error('Unexpected export')
validator.validateBytes(new Uint8Array(raw),{maxIssues:2000}).then(r=>{
  delete r.validatedAt;r.sha256=digest;r.triangles=tris;
  fs.writeFileSync(dir+'validator.json',JSON.stringify(r,null,2)+'\n');
  let c={};for(const x of r.issues.messages)c[x.code]=(c[x.code]||0)+1;
  console.log('triangles',tris,'messages',c);
  if(r.issues.numErrors||r.issues.truncated)process.exitCode=1
})
