import asyncio, copy, io, secrets, threading, time, os, subprocess, base64
from collections import OrderedDict
from pathlib import Path
import numpy as np
from PIL import Image
from aiohttp import web
import folder_paths
from server import PromptServer
from comfy.cli_args import args
from .core import export

CACHE = OrderedDict()
LOCK = threading.Lock()
MAX_BYTES = 512 * 1024 * 1024
TTL = 24 * 3600

def prune():
    now = time.monotonic()
    for key in list(CACHE):
        if now - CACHE[key]['time'] > TTL:
            del CACHE[key]
    while len(CACHE) > 1 and sum(r['size'] for r in CACHE.values()) > MAX_BYTES:
        CACHE.popitem(last=False)

def get_result(token):
    with LOCK:
        prune()
        result = CACHE.get(token)
        if result is None:
            raise ValueError('Image expired or server restarted. Generate again.')
        return result

class SavePreview:
    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'images': ('IMAGE',), 'save_image': (['Off','On'],),
            'png_metadata': (['None','Full workflow'],),
            'save_directory': ('STRING', {'default': folder_paths.get_output_directory()}),
            'subfolder': ('STRING', {'default': ''}), 'filename_prefix': ('STRING', {'default':'ComfyUI'})},
            'hidden': {'prompt':'PROMPT', 'extra_pnginfo':'EXTRA_PNGINFO', 'unique_id':'UNIQUE_ID'}}
    RETURN_TYPES = ()
    FUNCTION = 'execute'
    OUTPUT_NODE = True
    CATEGORY = 'image'
    @classmethod
    def IS_CHANGED(cls, **kwargs):
        return float('nan')
    def execute(self, images, save_image, png_metadata, save_directory, subfolder, filename_prefix, prompt=None, extra_pnginfo=None, unique_id=None):
        if len(images.shape) != 4 or images.shape[0] != 1 or images.shape[-1] not in (3,4):
            raise ValueError('Connect one RGB or RGBA image. Batches are unsupported.')
        pixels = np.clip(images[0].detach().cpu().numpy() * 255, 0, 255).astype(np.uint8)
        image = Image.fromarray(pixels)
        token = secrets.token_urlsafe(32)
        record = {'image':image, 'metadata':copy.deepcopy({'prompt':prompt,'workflow':(extra_pnginfo or {}).get('workflow')}),
                  'time':time.monotonic(), 'size':pixels.nbytes, 'node':str(unique_id)}
        with LOCK:
            CACHE[token] = record
            prune()
        status, error = {}, ''
        if save_image == 'On':
            try:
                status = export(image, record['metadata'], save_directory, subfolder, filename_prefix, png_metadata, disabled=args.disable_metadata)
            except Exception as exc:
                error = str(exc)
        return {'ui': {'jeff_result':[{'token':token,'png':status,'error':error,'metadata_disabled':args.disable_metadata}]}}

routes = PromptServer.instance.routes

def local_request(request):
    # Native dialogs and arbitrary local destinations are local-machine features.
    if request.remote not in ('127.0.0.1','::1'):
        raise web.HTTPForbidden(text='This saver supports local access only.')
    origin = request.headers.get('Origin')
    if origin:
        from urllib.parse import urlsplit
        if urlsplit(origin).netloc != request.host:
            raise web.HTTPForbidden(text='Origin mismatch.')

@routes.get('/jeff-save/preview/{token}')
async def preview(request):
    local_request(request)
    try:
        result = get_result(request.match_info['token'])
        def encode():
            buffer = io.BytesIO()
            result['image'].save(buffer, format='PNG')
            return buffer.getvalue()
        return web.Response(body=await asyncio.to_thread(encode), content_type='image/png', headers={'Cache-Control':'no-store'})
    except ValueError as exc:
        return web.json_response({'error':str(exc)}, status=404)

@routes.post('/jeff-save/export')
async def save(request):
    local_request(request)
    try:
        data = await request.json()
        result = get_result(data['token'])
        if str(data.get('node')) != result['node']:
            raise ValueError('Image does not belong to this node.')
        answer = await asyncio.to_thread(export, result['image'], result['metadata'],
            data['save_directory'], data.get('subfolder',''), data.get('filename_prefix','ComfyUI'),
            data.get('png_metadata','None'), data['format'], args.disable_metadata)
        return web.json_response(answer)
    except Exception as exc:
        return web.json_response({'error':str(exc)}, status=400)

PICK_LOCK = threading.Lock()
def choose_folder(initial):
    if os.name != 'nt':
        raise ValueError('Native folder browsing requires Windows. Enter a path manually.')
    if not PICK_LOCK.acquire(blocking=False):
        raise ValueError('A folder chooser is already open.')
    try:
        # PowerShell ships with Windows; avoids tkinter dependency in Portable Python.
        script = '''Add-Type -AssemblyName System.Windows.Forms
$d = New-Object System.Windows.Forms.FolderBrowserDialog
$d.Description = 'Choose image save directory'
$d.SelectedPath = $env:JEFF_SAVE_INITIAL
if ($d.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
[Console]::Write([Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($d.SelectedPath)))
}
$d.Dispose()
'''
        env = os.environ.copy()
        env['JEFF_SAVE_INITIAL'] = str(initial)
        executable = str(Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe')
        run = subprocess.run([executable,'-NoProfile','-STA','-EncodedCommand',base64.b64encode(script.encode('utf-16le')).decode()],
            capture_output=True, env=env, timeout=300, creationflags=0x08000000)
        if run.returncode:
            raise ValueError('Folder dialog failed. Enter a path manually.')
        return base64.b64decode(run.stdout.strip()).decode('utf-8') if run.stdout.strip() else None
    finally:
        PICK_LOCK.release()

@routes.post('/jeff-save/browse')
async def browse(request):
    local_request(request)
    try:
        data = await request.json()
        path = await asyncio.to_thread(choose_folder, data.get('initial',''))
        return web.json_response({'path':path})
    except Exception as exc:
        return web.json_response({'error':str(exc)}, status=400)
