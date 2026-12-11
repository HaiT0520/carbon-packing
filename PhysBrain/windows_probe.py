"""Windows PhysBrain check; optional --image PATH --target TEXT sends one image."""
import argparse
import base64
import json
import os
from pathlib import Path
import sys
import winreg
import httpx

URL = 'http://192.168.101.203:8822/mcp'

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image', type=Path)
    p.add_argument('--target')
    args = p.parse_args()
    if bool(args.image) != bool(args.target):
        p.error('--image and --target must be supplied together')
    token = os.environ.get('PHYSBRAIN_TEAM_TOKEN')
    if not token:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment') as key:
            token = winreg.QueryValueEx(key, 'PHYSBRAIN_TEAM_TOKEN')[0]
    with httpx.Client(trust_env=False, timeout=httpx.Timeout(180, connect=5)) as c:
        health = c.get(URL.removesuffix('/mcp') + '/healthz', timeout=5)
        health.raise_for_status()
        print('health:', health.json())
        no_auth = c.post(URL, json={})
        print('without token:', no_auth.status_code)
        if no_auth.status_code != 401:
            raise RuntimeError('Expected 401 without token')
        headers = {'Authorization': 'Bearer ' + token,
                   'Accept': 'application/json, text/event-stream'}
        def rpc(method, params, ident=None):
            payload = {'jsonrpc': '2.0', 'method': method, 'params': params}
            if ident is not None:
                payload['id'] = ident
            with c.stream('POST', URL, headers=headers, json=payload) as r:
                r.raise_for_status()
                if r.headers.get('mcp-session-id'):
                    headers['Mcp-Session-Id'] = r.headers['mcp-session-id']
                if ident is None:
                    r.read()
                    return
                if 'text/event-stream' in r.headers.get('content-type', ''):
                    data = []
                    for line in r.iter_lines():
                        if line.startswith('data:'):
                            data.append(line[5:].lstrip())
                        elif not line and data:
                            msg = json.loads('\n'.join(data)); data = []
                            if msg.get('id') == ident:
                                break
                    else:
                        raise RuntimeError('No matching MCP response')
                else:
                    msg = json.loads(r.read())
                if 'error' in msg:
                    raise RuntimeError(msg['error'])
                return msg['result']
        init = rpc('initialize', {'protocolVersion': '2025-06-18', 'capabilities': {},
                   'clientInfo': {'name': 'carbon-windows-probe', 'version': '1'}}, 1)
        headers['MCP-Protocol-Version'] = init['protocolVersion']
        rpc('notifications/initialized', {})
        print('tools:', [t['name'] for t in rpc('tools/list', {}, 2)['tools']])
        caps = rpc('tools/call', {'name': 'pb_capabilities', 'arguments': {}}, 3)
        print(json.dumps(caps, ensure_ascii=False, indent=2))
        if args.image:
            raw = args.image.read_bytes()
            if len(raw) > 12 * 1024 * 1024:
                raise ValueError('Image exceeds 12 MB')
            result = rpc('tools/call', {'name': 'pb_locate', 'arguments': {
                'image_base64': base64.b64encode(raw).decode(), 'target': args.target}}, 4)
            for block in result.get('content', []):
                if block['type'] == 'text':
                    print(block['text'])
                elif block['type'] == 'image':
                    suffix = '.jpg' if block.get('mimeType') == 'image/jpeg' else '.png'
                    out = args.image.with_name(args.image.stem + '.physbrain' + suffix)
                    out.write_bytes(base64.b64decode(block['data']))
                    print('Annotated image:', out)
        if headers.get('Mcp-Session-Id'):
            c.delete(URL, headers=headers)

if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(type(exc).__name__ + ': ' + str(exc), file=sys.stderr)
        sys.exit(1)
