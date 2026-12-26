from pathlib import Path
p=Path('src/form.py')
s=p.read_text().replace('ry*u\n   xx','ry*u\n   xx')
s=s.replace('zz=z+dz*(abs(u)**2)','zz=z+dz*(abs(u)**2) - (1.7 if not slim else .4)*ease((z-876)/28)*ease((926-z)/10)*abs(u)**2')
s=s.replace('zz=z+dz*u*sl+3.25','zz=z+dz*u*sl+3.25')
s=s.replace('if n<3:', '''if not slim:zz-=1.8*ease((z-836)/27)*max(0,u)**1.5
    if n<3:''')
s=s.replace('(30.24,156.77,703,18.53,17.83,16.63,6.31)','(30.24,156.77,703,18.93,18.23,17.33,6.41)').replace('(33.64,164.35,686,18.10,17.32,16.25,6.1)','(33.8,164.65,686,18.95,18.1,17.83,6.25)').replace('(37.51,171.86,669,17.04,16.21,15.38,5.65)','(37.65,172.75,669,18.38,18.21,17.99,6.01)').replace('(40.54,177.78,655,16.02,15.36,14.28,5.15)','(40.23,178.75,655,17.29,18.12,17.87,5.89)').replace('(41.74,180.77,648,15.53,14.81,13.9,4.93)','(41.45,181.59,648,16.68,17.8,17.63,5.72)')
s=s.replace('sl=1-.087*slim*ease((z-646)/50)','sl=1-.068*slim*ease((z-650)/60)')
s=s.replace('if z<=686:xx-=1.75*u*ease((686-z)/42); yy-=1.3*c*ease((686-z)/42)', '''if z<715:
     v=ease((715-z)/76)
     xx-=.42*u*v;yy-=.02*c*v
     xx-=3.29*u*c*c*v;yy-=3.27*c*u*u*v
     zz-=1.2*c*v''')
p.write_text(s)
p=Path('src/outfit.py')
s=p.read_text().replace('(244,237,225),.30,.39','(195,188,183),.35,.17').replace('(255,219,161),.30,.37','(222,177,117),.35,.22')
s=s.replace('if z<566:', '''loose=ease((604-z)/84)*ease((u-13)/38)
    dr[1]+=sg*loose*(3.9+1.1*math.sin(x*.15));dr[0]+=loose*2.1*fn[0]
    if z<566:''')
s=s.replace('if typ==\'A\' and z>=789:slot=2 if z!=797 else 5',"""if typ=='A' and z>=789:slot=1 if z>=805 else (2 if z!=797 else 5)""")
s=s.replace('d.location=(230,300);', '''if 'Warm white' in name:
  # Raglan band follows a diagonal from the neck to the underarm.
  split=node('SeparateXYZ',-1160,-320);t.links.new(geo.outputs['Position'],split.inputs[0])
  absY=node('Math',-920,-400);absY.operation='ABSOLUTE';t.links.new(split.outputs[1],absY.inputs[0])
  slope=node('Math',-700,-470);slope.operation='MULTIPLY_ADD';t.links.new(split.outputs[2],slope.inputs[0]);slope.inputs[1].default_value=.51;t.links.new(absY.outputs[0],slope.inputs[2])
  fac=node('MapRange',-530,-465);fac.inputs[1].default_value=.504;fac.inputs[2].default_value=.50435;t.links.new(slope.outputs[0],fac.inputs[0])
  red=node('MixRGB',-30,32);red.blend_type='MULTIPLY';red.inputs[2].default_value=(.62,.087,.144,1.);t.links.new(fac.outputs[0],red.inputs[0]);t.links.new(cm.outputs[0],red.inputs[1]);cm=red
 d.location=(230,300);''')
p.write_text(s)
