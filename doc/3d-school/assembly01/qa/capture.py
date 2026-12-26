"""Blender background entrypoint. No file is saved or changed in Blender.

    Blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P qa/capture.py -- source
    Blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P qa/capture.py -- reopened
"""
import sys
from pathlib import Path

import bpy

Q = Path(__file__).resolve().parent
A = Q.parent
sys.path.insert(0, str(Q))
from snapshot import snapshot


def capture(path, out, scene_name=None):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    scene = bpy.data.scenes[scene_name] if scene_name else bpy.context.scene
    bpy.context.window.scene = scene
    scene.frame_set(1)
    bpy.context.view_layer.update()
    snapshot(scene, Q / f'{out}.json')


if __name__ == '__main__':
    action = sys.argv[sys.argv.index('--') + 1]
    if action == 'source':
        capture(A.parent / 'stage1g/blender_d02/model/Megumin_04_D02.blend',
                'source_head', 'D02   |   Chin transition')
        capture(A.parent / 'body01/stageC2-6b/model/Megumin_School_C26B.blend',
                'source_body', '01  全身 · Live2D 材质')
    elif action == 'reopened':
        capture(A / 'model/Megumin_School_A01.blend', 'reopened')
    else:
        raise ValueError('Choose source or reopened.')
