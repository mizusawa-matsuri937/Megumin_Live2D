"""Orthographic proof renders from a reopened .blend. No model or camera is saved.

Blender -b --factory-startup --disable-autoexec -t 8 --python-exit-code 11 \
    Megumin_School_Outfit_1F.blend -P src/photos.py -- 1F
Use --draft for small previews in work/plates, --only <names> for a subset.
"""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


ROOT = Path(__file__).resolve().parents[1]
DEG = (0, 45, 90, 135)
# (width, height, target Z in mm, vertical field of view in mm)
LENSES = {
    'clay':  (1536, 1792, 1320, 364),
    'bare':  (1536, 1792, 1320, 364),
    'head':  (1728, 2376, 1270, 540),
    'close': (2304, 2304, 1350, 366),
    'hat':   (2048, 2048, 1290, 800),
}
VIEWS = {
    'head': [(d, 0) for d in (0, 45, 70, 90, 135, 180)]
            + [(0, 15), (0, 30), (45, 20), (0, -15), (45, -15), (0, 35)],
    'close': [(90, 0), (45, 0)],
    'hat': [(d, 0) for d in DEG] + [(0, 15), (0, 20), (45, 20), (0, 25)],
    'clay': [(d, 0) for d in DEG],
    'bare': [(d, 0) for d in DEG],
}
BASE = ('Face.Head', 'Face.Ear', 'Face.Antihelix', 'Face.Iris.L', 'Face.Iris.R')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def input_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('label', choices=('1E', '1F'))
    parser.add_argument('--draft', action='store_true')
    parser.add_argument('--only', nargs='+', default=[])
    parser.add_argument('--force', action='store_true')
    parser.add_argument('--extend', action='store_true',
                        help='Keep verified frames when only adding views to the camera list.')
    return parser.parse_args(sys.argv[sys.argv.index('--') + 1:])


def camera(scene):
    scene.frame_set(1)
    scene.timeline_markers.clear()
    obj = scene.camera.copy()
    obj.data = scene.camera.data.copy()
    scene.collection.objects.link(obj)
    scene.camera = obj
    obj.data.type = 'ORTHO'
    obj.data.sensor_fit = 'VERTICAL'
    obj.data.shift_x = obj.data.shift_y = 0.
    obj.data.dof.use_dof = False
    obj.data.show_background_images = False
    return obj


def position_camera(scene, style, yaw, pitch, draft):
    w, h, z, span = LENSES[style]
    scene.render.resolution_x = w // 3 if draft else w
    scene.render.resolution_y = h // 3 if draft else h
    obj = scene.camera
    a, b = map(math.radians, (yaw, pitch))
    normal = Vector((math.sin(a) * math.cos(b), -math.cos(a) * math.cos(b), math.sin(b)))
    target = Vector((0., -.015, z / 1000))
    obj.location = target + 4. * normal
    obj.rotation_euler = (-normal).to_track_quat('-Z', 'Y').to_euler()
    obj.data.ortho_scale = span / 1000
    return {
        'style': style, 'yaw': yaw, 'pitch': pitch,
        'pos': list(obj.location), 'angles': list(obj.rotation_euler),
        'target': list(target), 'type': obj.data.type, 'sensor_fit': obj.data.sensor_fit,
        'scale': obj.data.ortho_scale,
        'resolution': [scene.render.resolution_x, scene.render.resolution_y],
    }


def clay_studio(scene):
    """Soft overhead key, frontal fill and rear rim, all stationary in world space."""
    mat = bpy.data.materials.new('Review • neutral clay')
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (.46, .48, .5, 1)
    shader.inputs['Roughness'].default_value = .64
    shader.inputs['Specular IOR Level'].default_value = .28
    world = bpy.data.worlds.new('Review • ambient')
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (.27, .27, .27, 1.)
    lamps = []
    center = Vector((0, -.015, 1.35))
    for offset, energy, size in [
        ((.49, -.81, .63), 88, .87),
        ((-.74, -.46, .34), 32, .98),
        ((-.40, .54, .66), 34, .66),
        ((.68, .44, .22), 25, .72),
    ]:
        light = bpy.data.lights.new('Review • softbox', 'AREA')
        light.shape, light.size, light.energy = 'DISK', size, energy * .128
        lamp = bpy.data.objects.new(light.name, light)
        lamp.location = center + Vector(offset)
        lamp.rotation_euler = (-Vector(offset)).to_track_quat('-Z', 'Y').to_euler()
        scene.collection.objects.link(lamp)
        lamps.append(lamp)
    return mat, world, lamps


def flat_colours(scene):
    """Unlit material base colour, retaining the model's existing silhouette lines."""
    used = {m for o in scene.objects if o.type == 'MESH' for m in o.data.materials if m}
    for m in used:
        if 'base_sRGB' not in m:
            continue
        m.use_nodes = True
        tree = m.node_tree
        tree.nodes.clear()
        emit = tree.nodes.new('ShaderNodeEmission')
        emit.inputs['Color'].default_value = m.diffuse_color
        out = tree.nodes.new('ShaderNodeOutputMaterial')
        tree.links.new(emit.outputs['Emission'], out.inputs['Surface'])


def main():
    args = input_args()
    scene = bpy.context.scene
    src = Path(bpy.data.filepath)
    assert src.name == f'Megumin_School_Outfit_{args.label}.blend'
    folder = ROOT / ('work/plates' if args.draft else 'proof/native') / args.label
    folder.mkdir(exist_ok=True, parents=True)
    manifest = folder / 'cameras.json'
    info = {
        'blend': src.name, 'sha256': digest(src), 'script_sha256': digest(Path(__file__)),
        'blender': bpy.app.version_string, 'device': 'CPU', 'engine': 'CYCLES',
        'packed': sum(bool(x.packed_file) for x in bpy.data.images),
        'unpacked': [x.name for x in bpy.data.images if x.source == 'FILE' and not x.packed_file],
        'linked': [x.name for x in bpy.data.libraries],
        'views': {},
    }
    assert not info['unpacked'] and not info['linked']
    if manifest.is_file():
        old = json.loads(manifest.read_text())
        same_file = all(info[k] == old.get(k) for k in ('sha256', 'blender'))
        same_script = info['script_sha256'] == old.get('script_sha256')
        if same_file and (same_script or args.extend):
            info['views'] = old['views']
            if 'prior_captures' in old:
                info['prior_captures'] = old['prior_captures']
            if not same_script:
                # Preserve the provenance of earlier verified exposures.
                info.setdefault('prior_captures', {})[old['script_sha256']] = sorted(old['views'])
    render = scene.render
    camera(scene)
    render.engine = 'CYCLES'
    render.resolution_percentage = 100
    render.pixel_aspect_x = render.pixel_aspect_y = 1.
    render.image_settings.file_format = 'PNG'
    render.image_settings.color_mode = 'RGBA'
    render.image_settings.color_depth = '8'
    render.film_transparent = True
    render.use_border = render.use_crop_to_border = False
    render.use_compositing = render.use_sequencer = False
    render.use_motion_blur = False
    scene.cycles.device = 'CPU'
    scene.cycles.max_bounces = 1
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.seed = 0
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1.
    layer = scene.view_layers[0]
    world = scene.world
    preset = {o: o.hide_render for o in scene.objects if o.type == "LIGHT"}
    mat, studio, lamps = clay_studio(scene)
    seen = set()
    for style, poses in VIEWS.items():
        neutral = style == 'clay'
        for obj in scene.objects:
            part = obj.get('piece')
            if part == 'hat':
                obj.hide_render = style != 'hat'
            elif part == 'hair':
                obj.hide_render = style in ('bare', 'clay')
            elif part == 'face':
                obj.hide_render = neutral and not obj.name.startswith(BASE)
        if style == 'bare':
            # The unlit pass comes last and only modifies this unsaved in-memory scene.
            flat_colours(scene)
        scene.world = studio if neutral else world
        layer.material_override = mat if neutral else None
        for lamp, hidden in preset.items():
            lamp.hide_render = neutral or hidden
        for lamp in lamps:
            lamp.hide_render = not neutral
        scene.cycles.samples = (6 if args.draft else 24) if neutral else (3 if args.draft else 8)
        scene.cycles.use_denoising = neutral
        render.use_freestyle = not neutral
        if not neutral:
            layer.freestyle_settings.linesets[0].linestyle.thickness = .7 if args.draft else 1.35
        for yaw, pitch in poses:
            name = f'{style}_{yaw}_{pitch}'
            seen.add(name)
            if args.only and name not in args.only and style not in args.only:
                continue
            path = folder / (name + '.png')
            record = position_camera(scene, style, yaw, pitch, args.draft)
            record.update(samples=scene.cycles.samples, denoise=scene.cycles.use_denoising,
                          freestyle=render.use_freestyle)
            prev = info['views'].get(name)
            if (not args.force and prev and path.is_file() and digest(path) == prev['sha256']
                    and all(value == prev.get(key) for key, value in record.items())):
                print('REUSE', path.name, flush=True)
                continue
            for group in info.get('prior_captures', {}).values():
                if name in group:
                    group.remove(name)
            render.filepath = str(path)
            print('CAPTURE', name, flush=True)
            bpy.ops.render.render(write_still=True)
            record['sha256'] = digest(path)
            info['views'][name] = record
            tmp = manifest.with_suffix('.tmp')
            tmp.write_text(json.dumps(info, ensure_ascii=False, sort_keys=True, indent=2) + '\n')
            tmp.replace(manifest)
    invalid = set(args.only) - seen - set(VIEWS)
    assert not invalid, invalid
    assert digest(src) == info['sha256']
    if not args.only:
        assert seen == set(info['views'])
    print('DONE', src.name, len(info['views']), flush=True)


if __name__ == '__main__':
    main()
