"""Compare a fresh A03 snapshot to the approved A02 archive and pre-edit rig.
Run after the Blender main process has recorded qa/reopened.json. This script
reads the .blend files as bytes and never loads or modifies them in Blender.
"""
import hashlib
import json
from pathlib import Path

from snapshot import (A, BASE, HEAD, HOST, Q, REFERENCE_HASH, SOURCE_HASH, _digest,
                      _reference, _write)


SOURCE = BASE / 'model/Megumin_School_A02.blend'
TARGET = A / 'model/Megumin_School_A03.blend'
SHOTS_HASH = '8ead99775fe7dea5cbda4934e0636743911e1713f75a0af6cbb1935f1f25a492'
SIZES = dict(materials=64, mesh_objects=24, packed=8, triangles=25057798,
             unique_meshes=22, vertices=12689811, zero_area=114)


def load(p):
    return json.loads(p.read_bytes())


def delta(before, after):
    return sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k)
                  or k not in before or k not in after)


def fingerprint(d):
    return hashlib.sha256(json.dumps(d, ensure_ascii=False, sort_keys=True,
                                     allow_nan=False).encode()).hexdigest()


def compare(old, source, new, edits, shots, source_sha256, actual_sha256, actual_size):
    """Pure comparison, with failure details useful even when a render should not proceed."""
    checks, issues = {}, {}
    evidence = dict(model=dict(file=TARGET.name,sha256=actual_sha256,bytes=actual_size),
                    source=dict(file=SOURCE.name,sha256=source_sha256,qa_sha256=REFERENCE_HASH),
                    summary=new['summary'])

    def check(key, condition, reason=None):
        if key in checks:
            raise ValueError('Repeated check '+key)
        checks[key] = bool(condition)
        if not condition and reason is not None:
            issues[key] = reason

    check('input / approved A02 model', source_sha256 == source['sha256'] == SOURCE_HASH)
    check('input / approved A02 rig source',
          all(old[k]==source[k] for k in ('file','scene','frame','version')))
    check('output / saved file and snapshot', new['file']==TARGET.name and
          actual_sha256==new['sha256'] and actual_sha256!=SOURCE_HASH and actual_size>0)
    check('output / main scene', new['scene']==old['scene'].replace('A02','A03'))
    check('output / A02 and A03 totals', new['summary']==old['summary']==SIZES)
    for name in ('frame','version','engine','view','gamma','exposure','camera'):
        check('output / '+name,new[name]==old[name],[old[name],new[name]])
    for part in ('images','meshes','objects','materials','cameras','markers'):
        check('inventory / '+part,new[part].keys()==old[part].keys(),
              sorted(new[part].keys() ^ old[part].keys()))
    check('output / no linked assets',all(not x['linked'] for p in ('images','materials','objects')
                                          for x in new[p].values()))

    # The A02 scene names are replaced only in the version token. Camera names,
    # material overrides, worlds, markers and the scene object relationships stay fixed.
    expected = {k.replace('A02','A03'):v for k,v in old['scenes'].items()}
    check('scenes / color and clay',new['scenes']==expected,delta(expected,new['scenes']))
    check('scenes / same high-resolution models',all(x['same_mesh_objects'] and x['meshes']==24
                                                   for x in new['scenes'].values()))
    original = source['rig']
    current = new['rig']
    check('rig / inventory', original.keys()==current.keys())
    for k in ('camera_ids','camera_settings','visibility','mesh_settings'):
        check('rig / '+k,current[k]==original[k],delta(original[k],current[k]))
    check('rig / no libraries',current['libraries']==original['libraries']==0)
    check('rig / both scenes',original['scenes'].keys()==current['scenes'].keys()=={'01','02'})
    for key,rig in original['scenes'].items():
        now=current['scenes'].get(key,{})
        check('rig / fields '+key,rig.keys()==now.keys())
        for k,prev in rig.items():
            next_value=now.get(k)
            detail=delta(prev,next_value) if isinstance(prev,dict) and isinstance(next_value,dict) else None
            check('rig / '+key+' / '+k,next_value==prev,detail)
        check('rig / six lights '+key,len(now.get('lights',()))==6)
    evidence['lighting'] = {k:dict(before=fingerprint(v),after=fingerprint(current['scenes'].get(k)))
                            for k,v in original['scenes'].items()}

    check('camera / front frame and full coverage',len(shots)==95 and
          set(new['markers'])=={str(i) for i in range(1,96)} and
          new['markers']==old['markers'] and new['camera']==new['markers']['1'])
    for s in shots:
        name=s['camera']
        meta=current['camera_settings'].get(name,{})
        cam=new['cameras'].get(name,{})
        check('camera / '+s['id'], cam==old['cameras'][name] and
              new['markers'].get(str(s['frame']))==name and
              current['camera_ids'].get(name)==s['id'] and
              (s['w'],s['h'])==(meta.get('width'),meta.get('height')) and
              cam.get('type')=='ORTHO')
    evidence['cameras'] = dict(checked=len(shots),original_shot_list_sha256=SHOTS_HASH,
                               before=fingerprint(old['cameras']),after=fingerprint(new['cameras']))

    for name,previous in old['images'].items():
        after=new['images'].get(name,{})
        check('packed map / '+name,previous==after and after.get('packed') and
              after.get('size')==[4096,4096] and len(after.get('sha256',''))==64,delta(previous,after))
    evidence['packed_maps'] = {k:v['sha256'] for k,v in new['images'].items()}
    check('materials / packed references', all(
        im in new['images'] and new['images'][im]['packed']
        for v in new['materials'].values() for im in v['images']))

    head=old['objects'][HEAD]; head_mesh=head['mesh']; head_slots=set(head['slots'])
    groups = {
        'topology': ('vertices','triangles','faces','edges','loops','edge_vertices',
                     'loop_starts','loop_vertices','triangle_indices','invalid_indices'),
        'geometry': ('xyz','local_bounds','finite','shape_keys'),
        'smoothing and normals': ('smooth','custom_normals','vertex_normals','corner_normals'),
        'UV and material domains': ('uv','material_histogram','material_indices'),
        'area and degeneracy': ('nonfinite_area','area_below_1e_14_nonzero','zero_area','zero_area_ids'),
    }
    additions={}
    for name,previous in old['meshes'].items():
        after=new['meshes'].get(name,{})
        check('mesh fields / '+name,previous.keys()==after.keys())
        for label,fields in groups.items():
            different=[f for f in fields if after.get(f)!=previous[f]]
            check(label+' / '+name,not different,different)
        a,b=previous['attributes'],after.get('attributes',{})
        unmatched=[k for k,v in a.items() if b.get(k)!=v or 'sha256' not in v]
        check('all previous attributes / '+name,not unmatched,unmatched)
        if after.get('custom_normals'):
            check('raw normals / '+name,b.get('custom_normal')==a['custom_normal'])
        for k in sorted(b.keys()-a.keys()):
            additions.setdefault(name,{})[k]=b[k]
        check('finite data / '+name,after.get('finite') and after.get('invalid_indices')==0 and
              after.get('nonfinite_area')==0 and all(
                   after[n]['bad']==after[n]['zero']==0 for n in ('vertex_normals','corner_normals')))
    for name,before in old['objects'].items():
        after=new['objects'].get(name,{})
        check('objects, pose and slots / '+name,after==before,delta(before,after))
    check('geometry / no new zero-area faces', all(
           v['zero_area_ids']==new['meshes'].get(k,{}).get('zero_area_ids') for k,v in old['meshes'].items()))
    check('geometry / head including both locks', new['meshes'].get(head_mesh)==old['meshes'][head_mesh]
          and new['objects'].get(HEAD)==head)
    check('geometry / body including neck',HOST in new['objects'] and
          new['objects'][HOST]==old['objects'][HOST] and
          all(new['meshes'].get(old['objects'][HOST]['mesh'],{}).get(k)==v
              for k,v in old['meshes'][old['objects'][HOST]['mesh']].items() if k!='attributes'))
    host=new['objects'][HOST]
    side=host['leg_material_min_mean_max_y']
    check('geometry / right bandage left stocking', side['wrap'][2]<0<side['stocking'][0])
    check('geometry / exact z=0 contact on both boots', min(host['z0_exact_triangles_right_left'])>0 and
          min(o['bounds'][0][2] for o in new['objects'].values())==0)
    p=new['objects'][HEAD]['proportions']
    ratio=p['crown']/p['scaled_H']
    check('geometry / proportions',p==head['proportions'] and abs(ratio-5.6365854)<1e-5)
    evidence['proportions']=dict(**p,head_heights=ratio)
    evidence['floor_triangles_R_L']=host['z0_exact_triangles_right_left']
    evidence['legging_Y']=side
    evidence['mesh_counts_once_per_datablock']={
        k:sum(m[k] for m in new['meshes'].values()) for k in ('vertices','triangles','loops','zero_area')}
    evidence['existing_issues']={k:{n:v[n] for n in ('zero_area','area_below_1e_14_nonzero')} |
                                 {'nonunit_corners':v['corner_normals']['nonunit'],
                                  'nonunit_vertices':v['vertex_normals']['nonunit']}
                                 for k,v in new['meshes'].items()
                                 if v['zero_area'] or v['area_below_1e_14_nonzero'] or
                                 v['corner_normals']['nonunit'] or v['vertex_normals']['nonunit']}

    # The edit declaration only permits changing graph internals on the named
    # body materials. Texture inputs and viewport material properties stay intact.
    for label in ('materials','attributes'):
        items=edits[label]
        check('declared / '+label,isinstance(items,list) and len(items)==len(set(items)) and
              all(isinstance(v,str) and v for v in items))
    allowed=set(edits['materials'])
    check('materials / excludes head and unknown names', bool(allowed) and not (allowed & head_slots)
          and allowed.issubset(old['materials']))
    check('materials / detailed inventory', original['materials'].keys()==old['materials'].keys() and
          current['materials'].keys()==old['materials'].keys())
    changed=sorted(set(delta(old['materials'],new['materials'])) |
                   set(delta(original['materials'],current['materials'])))
    check('materials / declared vs measured',set(changed)==allowed,
          dict(undeclared=sorted(set(changed)-allowed),unused=sorted(allowed-set(changed))))
    for name,before in old['materials'].items():
        after=new['materials'].get(name,{})
        base=original['materials'][name]
        detail=current['materials'].get(name,{})
        if name in allowed and name not in head_slots:
            check('preserved appearance settings / '+name,set(delta(before,after)) <= {'graph'} and
                  detail.get('references')==base['references'] and after.get('graph') and
                  detail.get('graph') and detail!=base,delta(before,after))
        else:
            check('untouched graph / '+name,after==before and detail==base,delta(base,detail))
    evidence['changed_materials']=changed
    base_ao={k:v['ao'] for k,v in original['materials'].items()}
    now_ao={k:v['ao'] for k,v in current['materials'].items()}
    check('ambient occlusion / node, thresholds, downstream links',base_ao==now_ao,
          delta(base_ao,now_ao))
    check('ambient occlusion / reference contains contact terms',
          any(d['count']>0 for d in base_ao.values()))
    evidence['ambient_occlusion'] = dict(materials_with_ao=sum(d['count']>0 for d in base_ao.values()),
          before=fingerprint(base_ao),after=fingerprint(now_ao),changed=delta(base_ao,now_ao))
    evidence['graph_delta']={k:dict(before=original['materials'].get(k),after=current['materials'].get(k))
                             for k in changed}
    evidence['head_material_exact']=all(old['materials'][k]==new['materials'].get(k) and
          original['materials'][k]==current['materials'].get(k) for k in head_slots)
    check('materials / locked head',evidence['head_material_exact'])

    actual={k for v in additions.values() for k in v}
    check('attributes / declared vs measured',actual==set(edits['attributes']),sorted(actual^set(edits['attributes'])))
    measured=new['new_attributes']
    check('attributes / complete summaries', {k:set(v) for k,v in additions.items()}==
          {k:set(v) for k,v in measured.items()})
    check('attributes / head untouched',head_mesh not in additions)
    construction = edits.get('attribute_records')
    if construction is not None:
        reference={(d['mesh'],d['name']):d for d in construction}
        check('attributes / supplied build records',len(reference)==len(construction) and
              set(reference)=={(m,k) for m,a in additions.items() for k in a})
    evidence['new_attributes']={}
    for name,attrs in additions.items():
        mesh=new['meshes'][name]
        for k,record in attrs.items():
            info=measured.get(name,{}).get(k,{})
            prefix='attribute / '+name+' / '+k
            size={'POINT':mesh['vertices'],'FACE':mesh['faces'],'CORNER':mesh['loops']}.get(record['domain'])
            check(prefix+' / values',record['type']=='FLOAT' and record['n']==size and
                  info.get('finite') and info.get('sha256')==record.get('sha256') and
                  info.get('nonzero',0)>0 and info.get('incident_triangles',0)>0 and
                  all(info.get(field)==record[field] for field in ('type','domain','n')))
            if construction is not None:
                row=reference.get((name,k),{})
                check(prefix+' / build vs reopen',
                      all(row.get(x)==info.get(y) for x,y in [('sha256','sha256'),
                          ('nonzero','nonzero'),('min','minimum'),('max','maximum')]))
            readers=sorted({mat for o in new['objects'].values() if o['mesh']==name
                            for slot in info.get('incident_slots',{})
                            for mat in [o['slots'][int(slot)]] if mat in allowed and
                            k in current['materials'].get(mat,{}).get('attributes',[]) and
                            k in new['connected_attributes'].get(mat,[])})
            check(prefix+' / bound to edited material',bool(readers))
            evidence['new_attributes'].setdefault(name,{})[k]=dict(**info,readers=readers)
    failed=[k for k,v in checks.items() if not v]
    return dict(pass_all=not failed,passed=sum(checks.values()),count=len(checks),failed=failed,
                issues=issues,checks=checks,evidence=evidence)


def main():
    old=_reference()
    shots=BASE/'records/shots.json'
    if _digest(shots)!=SHOTS_HASH:
        raise ValueError('A02 shot list does not match the delivered baseline.')
    new=Q/'reopened.json'
    rig=Q/'source_rig.json'
    edits=A/'records/edits.json'
    report=compare(old,load(rig),load(new),load(edits),load(shots),
                   _digest(SOURCE),_digest(TARGET),TARGET.stat().st_size)
    report['evidence']['input_digests']={str(p.relative_to(A)):_digest(p) for p in (new,rig,edits)}
    _write(Q/'proof.json',report)
    print('A03 technical verification',report['passed'],'/',report['count'])
    print('Changed materials',report['evidence']['changed_materials'])
    print('Added attributes',{k:list(v) for k,v in report['evidence']['new_attributes'].items()})
    if not report['pass_all']:
        print('Failed',report['failed'][:20],str(report['issues'])[:1200])
        raise SystemExit(1)


if __name__=='__main__':
    main()
