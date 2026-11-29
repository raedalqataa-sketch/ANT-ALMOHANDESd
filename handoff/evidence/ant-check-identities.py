from pathlib import Path
from tempfile import TemporaryDirectory
import json
from assl.strategies.regional_identity import catalog,apply_identity
from backend.design import plan_editor_api as editor
from backend.design.general_api import PlanSource, concept_facades, MassingRequest, concept_massing, _checked_plan,_build_massing
from backend.design.blender_render import render_image
with TemporaryDirectory() as tmp:
 editor.STORE=Path(tmp)
 plan=json.loads(Path('frontend/composition/clustered-sample.json').read_text())['proposals'][0]
 first=editor.create_session(editor.Create(proposal=plan))
 saved=editor.save_revision(first['session_id'],editor.Edit(base_version=0,operations=[]))
 ref={'session_id':first['session_id'],'version':1}
 facades=concept_facades(PlanSource(editor_revision=ref))
 assert len(facades['options'])==3 and all(len(o['views'])==4 for o in facades['options'])
 plan=_checked_plan(saved['proposal'])
 base=_build_massing(plan,style_ids=('modern',))['styles'][0]
 digests=set()
 for key in catalog():
  applied=apply_identity(base,plan,key)
  assert len(applied['faces'])>len(base['faces'])
  digests.add(applied['mesh_revision'])
 assert len(digests)==22
 print('22 distinct identity meshes verified',flush=True)
 option=facades['options'][0]
 choice=dict(style=option['id'],revision=facades['revision'],mesh_revision=option['mesh_revision'],proposal_id=plan['id'])
 model=concept_massing(MassingRequest(editor_revision=ref,facade_choice=choice,regional_identity='sanaa'))
 assert model['geometry_fingerprint']==saved['geometry_fingerprint']
 result=render_image(model,'sanaa',dict(mode='elevation',side='south',yaw=0,pitch=0,zoom=1),lambda *_:None)
 assert result['width']==3840 and result['height']==2160 and result['camera']['side']=='south'
 print('3840 x 2160 Cycles south Sanaa verified',flush=True)
