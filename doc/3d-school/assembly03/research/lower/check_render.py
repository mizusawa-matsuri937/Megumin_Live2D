"""Read the paired enlarged 83rd view and quantify the local colour transition."""
from scan import *

def measure(a,t):
    v=a[280:780,300:405,0].astype(float)
    x=(v<t).argmax(axis=1);y=np.arange(len(v))
    assert np.all((x>1)&(x<104))
    pos=x+299+(v[y,x-1]-t)/(v[y,x-1]-v[y,x])
    pos=np.median(np.lib.stride_tricks.sliding_window_view(pos,5),1)
    j=pos[10:-10]
    # Half-width 10 pixels (~1.25 px in the standard image).
    residual=j-(pos[:-20]+pos[20:])*.5
    return dict(chord_rms_px=float(np.sqrt(np.mean(residual**2))),chord_peak_px=float(abs(residual).max()),
                span_10_px=float(abs(pos[10:]-pos[:-10]).max())),pos

def main():
    out={}
    before=None
    for name in ['before','candidate']:
        path=D.parent/'boundary'/(name+'.png')
        a=rgb(path)
        assert a.shape[:2]==(1040,680)
        r={}
        for t in [135,150,165]:
            r[str(t)],x=measure(a,t)
        out[name]=dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),stats=r)
        if name=='before':before=a
    d=np.max(abs(a.astype(int)-before.astype(int)),axis=2)
    out['outside_edge_strip']={'widths_x':[0,299,405,679],
       'p95':float(np.quantile(np.hstack([d[:,:300],d[:,405:]]),.95)),
       'max':int(np.max(np.hstack([d[:,:300],d[:,405:]])))}
    out['method']='Rows y=280..779 of the 680 x 1040 closeup. Subpixel red-channel crossing at 135, 150, 165, 5-row median, x minus the mean x 10 rows above and below. Unit = enlarged render pixel. Same camera, no retouch, no gamma transforms.'
    (D/'render_check.json').write_text(json.dumps(out,indent=2)+'\n')
    print(json.dumps(out,indent=1))
if __name__=='__main__':main()
