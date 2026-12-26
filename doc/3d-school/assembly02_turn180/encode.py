"""Loop the 121 Cycles views. No interpolated images, no duplicated end pose."""
import sys,subprocess,tempfile,pathlib,json,hashlib
from PIL import Image
root=pathlib.Path(__file__).resolve().parent
def run(*opts):
 subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-y',*map(str,opts)],check=True)
def make(mode):
 label={'color':'Color','clay':'Clay'}[mode]
 name='Megumin_A02_'+label+'_180'
 frames=root/'frames'/mode
 order=[*range(60,121),*range(119,-1,-1),*range(1,60)]
 assert len(order)==240 and len(set(order))==121
 for j in range(121):
  with Image.open(frames/f'{j:03}.png') as pic:
   assert pic.size==(1080,1920) and pic.info['File'].endswith('Megumin_School_A02.blend')
   pic.verify()
 with tempfile.TemporaryDirectory(dir=root/'frames') as td:
  tmp=pathlib.Path(td)
  for i,j in enumerate(order):
   (tmp/f'{i:03}.png').symlink_to(frames/f'{j:03}.png')
  src=['-framerate','30','-i',tmp/'%03d.png']
  run(*src,'-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:v','libx264','-threads','5','-preset','medium','-crf','14','-movflags','+faststart','-an',tmp/'out.mp4')
  scale='scale=540:960:flags=lanczos'
  run('-framerate','30','-i',frames/'%03d.png','-vf',scale+',palettegen=reserve_transparent=1','-frames:v','1','-update','1',tmp/'palette.png')
  dith='bayer:bayer_scale=4' if mode=='color' else 'none'
  run(*src,'-i',tmp/'palette.png','-filter_complex','[0:v]'+scale+'[v];[v][1:v]paletteuse=dither='+dith+':diff_mode=rectangle','-loop','0','-final_delay','3',tmp/'out.gif')
  for ext in ['mp4','gif']:
   p=tmp/('out.'+ext)
   d=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=width,height,codec_name,nb_read_frames,duration,avg_frame_rate','-of','json',p]))['streams'][0]
   print(name,ext,d,p.stat().st_size,flush=True)
   assert int(d['nb_read_frames'])==240 and abs(float(d['duration'])-8)<.015
   if ext=='gif':
    with Image.open(p) as gif:
     assert gif.info['loop']==0
     for fr in [0,60,120,180,239]:gif.seek(fr);gif.load()
   p.replace(root/(name+'.'+ext))
if __name__=='__main__':
 for m in sys.argv[1:]:make(m)
