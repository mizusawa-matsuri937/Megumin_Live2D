'use strict';
// Run in a disposable folder holding RGB24 files exported from the listed images.
// Read only narrow bands below the pupil midline, avoid lids, skin, and ears.
// The measured coloured portions are a visual diagnostic, never an anatomical dimension.
const fs=require('node:fs');
const bands=[
 ['ref3',1344,366,376,[869,906],[978,1024]],
 ['ref5',1344,358,366,[339,366],[408,444]],
 ['yaw-p30',960,499,516,[244,299],[416,510]],
 ['yaw-p45',960,499,516,[226,258],[350,445]],
 ['yaw-m45',960,499,516,[700,739],[520,607]],
 ['yaw-p60',960,499,516,[218,241],[291,380]]
];
const median=a=>a.sort((x,y)=>x-y)[Math.floor(a.length/2)];
for (const [name,w,ymin,ymax,far,near] of bands){
 const buf=fs.readFileSync(name+'.rgb');
 const spans=[];
 for (const delta of [35,45,55]){
  function measure([a,b]){
   let widths=[];
   for(let y=ymin;y<ymax;y++){
    let row=[];
    for(let x=a;x<=b;x++){
     const j=3*(w*y+x),r=buf[j],g=buf[j+1],bl=buf[j+2];
     if (r>=80 && r-g>delta && r-bl>delta*.76 && g<166 && bl>=g*.92 && r/bl>1.40)row.push(x);
    }
    widths.push(row.length<2 ? 0:row.at(-1)-row[0]+1);
   }
   return median(widths);
  }
  const u=measure(far),v=measure(near);
  spans.push({delta,far:u,near:v,ratio:+(u/v).toFixed(3)});
 }
 console.log(name,JSON.stringify(spans));
}
