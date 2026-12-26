"""Single-leg FK adjustments; hip/knee test amplitudes are preserved.
The foot argument in E03/src/poses.py is a world-space pitch, relative to -Y.
"""
import numpy as np

def clearance(pose,t):
    a=pose.get('a','L')
    x={k:v*t for k,v in pose.items() if k!='a'}
    if 'foot' in pose and 'hip' not in pose:
        # Advance the active ankle first; keep its shin upright. The test angle
        # then equals both the local ankle rotation and absolute foot pitch.
        x['hip']=x['knee']=30.*np.sqrt(t)
    elif 'hip' in pose or 'knee' in pose:
        # Counterrotate at the ankle only near extension. This retains
        # the full prescribed hip or knee movement throughout the trial.
        pitch=x.get('hip',0.)-x.get('knee',0.)
        x['foot']=pitch-float(np.clip(pitch,-16.,16.))
    return a,x

def spread(beta):
    """Fraction of ankle pitch countered by the forefoot, remainder by toes.
    Calibrated on N01 bare and bilinearly interpolated shoe contact heights.
    """
    return float(np.interp(beta,[0.,4.,8.,12.,16.,20.,23.],[.88,.84,.80,.75,.718,.706,.702]))

def roll(beta):
    b=beta*spread(beta)
    return (-beta,b,beta-b)
