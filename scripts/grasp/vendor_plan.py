"""Single-process offline vendor IK comparison. No stack queries or execution."""
from pathlib import Path
import argparse
import json
from unittest.mock import patch

from vendor_flow import preflight
from pepper import estimate
from table import measure, CONFIG


def scene_target(folder):
    fit=estimate(folder)
    shape=fit['best']
    table=measure(folder)
    z=CONFIG['nominal_camera_height_m']-table['table_drop_m']
    # Local estimates use forward positive, base URDF forward is negative Y.
    x,y,h=fit['nominal_base_mm']
    height=shape['body_height_mm']*.001
    a,b=shape['maximum_span_mm']
    return dict(center_world=[x*.001,-y*.001,z+h*.001],z_top=z+height,
                z_table=z,height_m=height,opening_axis_xy=[1,0] if a<b else [0,1],
                extent_short_m=min(a,b)*.001,extent_long_m=max(a,b)*.001)


def compare(target,opening_mm=94.):
    from lite_grasp_agent import pipeline
    # plan() normally queries a running service for an optional IK seed.
    # Force the vendor's offline seed fallback even if a real service exists.
    if not 0 < opening_mm <= 94:
        raise ValueError('Expected net width (mm)')
    from lite_grasp_agent.targets import check_graspable
    original=pipeline.plan
    def top_plan(t, **kwargs):
        # v1.0.0 choose_arm_strategy forgets to pass opening_mm and plan()
        # checks side geometry even when called for the top candidate.
        kwargs['opening_mm']=opening_mm
        candidate=original(t,**kwargs)
        candidate['graspable']=check_graspable(t,opening_mm=opening_mm,mode='top')
        return candidate
    with patch.object(pipeline,'plan',top_plan), patch.object(pipeline,'state',side_effect=ConnectionError('offline')), \
         patch.object(pipeline,'call',side_effect=AssertionError('no service IO')):
        result=pipeline.choose_arm_strategy(target,opening_mm=opening_mm,min_margin=.05)
    return dict(execution_allowed=False,scope='nominal IK only, no collision or return check',
                urdf=preflight.URDF,opening_mm=opening_mm,target=target,comparison=result)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture',type=Path)
    p.add_argument('--opening-mm',type=float,default=94.)
    args=p.parse_args()
    print(json.dumps(compare(scene_target(args.capture),args.opening_mm),indent=2,
                     ensure_ascii=False,allow_nan=False))
