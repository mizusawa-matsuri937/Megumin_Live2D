// The same cross-section coefficients that generated model/H02-S.glb, evaluated once.
export function taper(position,normal,w){
 const p=position.slice(),n=normal.slice(),v=new Float64Array(8)
 const size=2048;
 for(let i=0;i<p.length;i+=3){
  const x=p[i],z=p[i+1],u=-p[i+2];
  if(z>=.558)continue
  const b=(u<-.118?0:u<-.048?1:u<.020?2:u<.094?3:4)
  const t=z*size,lo=t|0,r=t-lo,off=(b*(size+1)+lo)*8
  for(let j=0;j<8;j++)v[j]=(1-r)*w[off+j]+r*w[off+8+j]
  p[i]=v[0]*x+v[1];p[i+2]=-(v[2]*u+v[3])
  const nx=n[i]/v[0],nm=n[i+2]/v[2]
  const nz=n[i+1]+(nm*(v[6]*u+v[7])-nx*(v[4]*x+v[5]))
  const length=Math.sqrt(nx*nx+nz*nz+nm*nm)
  n[i]=nx/length;n[i+1]=nz/length;n[i+2]=nm/length
 }
 return [p,n]
}
