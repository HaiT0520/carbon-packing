#!/usr/bin/env python3
"""Read-only PhysBrain MCP probe. Credentials stay in .private/physbrain.json."""
import argparse
import asyncio
import base64
from datetime import timedelta
import json
from pathlib import Path
import sys
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

ROOT = Path(__file__).resolve().parents[1]

async def check(args):
    config = json.loads((ROOT / '.private/physbrain.json').read_text())
    headers = {'Authorization': 'Bearer ' + config['token']}
    def client_factory(headers=None, timeout=None, auth=None):
        return httpx.AsyncClient(headers=headers, timeout=timeout, auth=auth, trust_env=False)
    async with streamablehttp_client(config['url'], headers=headers, timeout=timedelta(seconds=10),
                                    sse_read_timeout=timedelta(seconds=180), httpx_client_factory=client_factory) as streams:
        async with ClientSession(streams[0], streams[1]) as session:
            await session.initialize()
            listing = await session.list_tools()
            print('MCP initialized; tools:', ', '.join(t.name for t in listing.tools))
            result = await session.call_tool('pb_capabilities', {})
            if result.isError:
                raise RuntimeError('pb_capabilities returned an error')
            for block in result.content:
                if block.type == 'text':
                    data = json.loads(block.text)
                    print(json.dumps({'ok': data.get('ok'), 'model': data.get('model')}, ensure_ascii=False))
            if args.image:
                image = Path(args.image)
                result = await session.call_tool('pb_locate', {
                    'image_base64': base64.b64encode(image.read_bytes()).decode(), 'target': args.target})
                output = ROOT / 'output/physbrain'
                output.mkdir(parents=True, exist_ok=True)
                for n, block in enumerate(result.content):
                    if block.type == 'text':
                        (output / 'last-result.json').write_text(block.text)
                        data = json.loads(block.text)
                        print(json.dumps({'ok': data.get('ok'), 'point_pixels': data.get('point_pixels')}, ensure_ascii=False))
                    elif block.type == 'image':
                        suffix = '.jpg' if block.mimeType == 'image/jpeg' else '.png'
                        (output / ('annotation-' + str(n) + suffix)).write_bytes(base64.b64decode(block.data))
                if result.isError:
                    raise RuntimeError('pb_locate returned an error')
                print('Result directory:', output)

def describe(error):
    if isinstance(error, BaseExceptionGroup):
        return '; '.join(describe(e) for e in error.exceptions)
    return type(error).__name__

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', help='Optional image to send for a location test')
    parser.add_argument('--target', help='Object description, required with --image')
    args = parser.parse_args()
    if args.image and not args.target:
        parser.error('--image requires --target')
    try:
        asyncio.run(check(args))
    except Exception as exc:
        print('PhysBrain check failed:', describe(exc), file=sys.stderr)
        sys.exit(1)
