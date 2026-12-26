"""Inputs for the independent occipital-clearance parameter scan."""
from fit import part, WORK, LOW, HIGH, normals, smooth
import numpy as np

def init():
    global v,f,vid,mat,u,g,fi,hair
    v,f,vid,_,mat=part('body01',LOW,HIGH)
    u,g,_,fi,_=part('head',[-.008,-.031,.94],[.114,.031,1.020])
    hair=np.load(WORK/'head_hair.npy')[fi]>.5
