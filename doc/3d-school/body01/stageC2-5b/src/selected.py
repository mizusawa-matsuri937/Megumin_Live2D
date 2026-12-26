"""Production surface choice. Keep the same C25 lighting, unify dye across the entire garment."""
import palette,silver,hashlib,json
from pathlib import Path
D=Path(__file__).resolve().parents[1]
custom={
 'neck':('颈部肤色','FAD9CB',.575,.303,.64,.135,0.,.19,0.,.009,'neck'),
 'skin':('腿部肤色','F5C1B0',.488,.378,.79,.070,0.,.29,0.,.015,'leg'),
}
palette.SHADOW['leg']=(.97,.895,.86)
palette.SHADOW['neck']=(.97,.865,.855)
settings={**palette.PALETTE,**silver.FINISH,**custom}
def make(k):
 if k not in custom:return silver.make(k)
 fp=hashlib.sha256(repr((k,custom[k],palette.SHADOW[custom[k][-1]])).encode()).hexdigest()[:16]
 m=next((m for m in palette.bpy.data.materials if m.get('c25b_palette')==fp),None)
 if m is None:
  m=palette._create(k,custom[k],fp)
  for n in m.node_tree.nodes:
   if n.type=='AMBIENT_OCCLUSION':n.samples=8
 return m
def realtime():
 pick=D/'materials'
 a={**json.loads((pick/'realtime.json').read_text()),**json.loads((pick/'silver_realtime.json').read_text())}
 for k,tone,em,rough in [('skin','#ECB8A6',.074,.80),('neck','#F9D3C1',.066,.64)]:
  a[k]=dict(a['skin'],color=tone,roughness=rough,emissive=tone,emissiveIntensity=em)
 (pick/'selected.json').write_text(json.dumps(a,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':realtime()
