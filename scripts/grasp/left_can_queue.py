"""Inspect or set this workstation's stationary left CAN queue without bringing a link up.

Default: inspect only. --apply sets the tested length; --restore restores the
original length. Recheck mapping after any USB or wiring changes. No CAN frames.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

PROFILE = Path.home() / '.calib/dsh_calib_2/can-identity.json'
IP = '/usr/sbin/ip'
TC = '/usr/sbin/tc'
ORIGINAL = 10
TESTED = 32


def validate(links, profile, serials, queues, registrations):
    if registrations != 0:
        raise ValueError('CAN 有接收注册，停止操作')
    for name in ('can0', 'can1', 'can2'):
        link = links[name]
        device = profile[name]
        if (link['parentdev'].split(':')[0] != device['port']
                or not device['serial'] or serials[name] != device['serial']):
            raise ValueError(name + ' 适配器或接口映射已变')
        if ('UP' in link['flags'] or link['operstate'] != 'DOWN'
                or link['linkinfo']['info_data']['state'] != 'STOPPED'):
            raise ValueError(name + ' 未关闭')
    for name in ('can1', 'can2'):
        q = queues[name]
        if q['kind'] != 'pfifo_fast' or q['qlen'] or q['backlog']:
            raise ValueError(name + ' 队列类型变化或仍有积压')
    if links['can2']['txqlen'] not in (ORIGINAL, TESTED):
        raise ValueError('can2 队列已有其他设置，保留原值')


def snapshot():
    links = {i['ifname']: i for i in json.loads(subprocess.check_output(
        [IP, '-j', '-d', 'link', 'show', 'type', 'can']))}
    queues = {}
    for name in ('can1', 'can2'):
        queues[name], = json.loads(subprocess.check_output(
            [TC, '-s', '-j', 'qdisc', 'show', 'dev', name]))
    serials = {k: (Path('/sys/class/net') / k / 'device/../serial').read_text().strip()
               for k in ('can0', 'can1', 'can2')}
    match = re.search(r'(\d+) current receive list entries', Path('/proc/net/can/stats').read_text())
    validate(links, json.loads(PROFILE.read_text()), serials, queues, int(match[1]) if match else None)
    return {n: dict(ifindex=links[n]['ifindex'], txqlen=links[n]['txqlen'],
                    drops=q['drops'], packets=q['packets']) for n,q in queues.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument('--apply', action='store_true')
    actions.add_argument('--restore', action='store_true')
    args = parser.parse_args()
    before = snapshot()
    print(json.dumps(before), flush=True)
    if not (args.apply or args.restore):
        return
    if os.getuid() == 0:
        raise SystemExit('请用本机普通用户运行')
    desired = TESTED if args.apply else ORIGINAL
    if before['can2']['txqlen'] == desired:
        print('队列长度已符合要求，未修改')
        return
    subprocess.run(['/usr/bin/sudo','-v'], check=True)
    if snapshot() != before:
        raise SystemExit('接口状态已变，未修改')
    subprocess.run(['/usr/bin/sudo','-n',IP,'link','set','dev','can2','txqueuelen',str(desired)],check=True)
    after = snapshot()
    print(json.dumps(after))
    if after['can2']['txqlen'] != desired or after['can1'] != before['can1']:
        raise SystemExit('修改后校验失败，保持停机')
    print('can2 发送队列已复核，接口保持关闭')


if __name__ == '__main__':
    main()
