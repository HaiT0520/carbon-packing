"""Build a local import overlay for this trial. Does not launch ROS or a session."""
import argparse
from pathlib import Path


def prepare(destination, *, pin=False):
    source = Path.home() / 'Projects/prime_lite_console/console'
    original = (source/'vendor_stack.py').read_text()
    anchor = '        status = api.call("get_status", {})["status"]'
    profile_check = '        require(read_params() == params, "运行配置与交付不符")'
    if original.count(profile_check) != 1 or original.index(profile_check) > original.index(anchor):
        raise ValueError('Console changed; review parameter service discovery')
    if (source/'__init__.py').read_text().strip() or original.count(anchor) != 1:
        raise ValueError('Console changed; review the standby sequence')
    if not original.index('api = client(base, handoff)') < original.index(anchor) < original.index('move_ready(self.check, enable=True)'):
        raise ValueError('Unexpected startup order')
    before = '''        from .standby import wait_feedback
        self.progress("等待 MCP 16 轴首帧和连续反馈")
        wait_feedback(api, self.check, NAMES, params["gripper_feedback_max_age_s"])
'''
    if pin:
        from trial_affinity import layout, prefix, verify, STAGES
        import json
        data = layout()
        prefixes = {stage:prefix(data,stage) for stage in STAGES}
        command = 'subprocess.Popen(["/bin/bash", str(script)]'
        if original.count(command) != 1:
            raise ValueError('Console changed; review launch affinity')
        original = original.replace(command, 'subprocess.Popen(' + repr(prefixes) +
                                    '[stage]+["/bin/bash", str(script)]')
        proof = dict(layout=data,verified=verify(data))
        (destination/'affinity.json').write_text(json.dumps(proof,indent=2))
    folder = destination / 'console'
    folder.mkdir()
    (folder/'__init__.py').write_text(f'__path__.append({str(source)!r})\n')
    (folder/'standby.py').write_text(Path(__file__).with_name('standby.py').read_text())
    (folder/'startup_profile.py').write_text(Path(__file__).with_name('startup_profile.py').read_text())
    original = original.replace(profile_check, '''        from .gripper import PARAMS
        from .startup_profile import read_startup_params
        require(read_startup_params(PARAMS, self.check) == params, "运行配置与交付不符")''')
    (folder/'vendor_stack.py').write_text(original.replace(anchor, before+anchor))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('new_trial_directory', type=Path)
    parser.add_argument('--pin',action='store_true',help='Use vendor lite-grasp CPU roles')
    args=parser.parse_args()
    prepare(args.new_trial_directory.resolve(strict=True),pin=args.pin)
