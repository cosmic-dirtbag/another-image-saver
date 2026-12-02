import json, re, threading
from pathlib import Path
from PIL import Image
from PIL.PngImagePlugin import PngInfo

WRITE_LOCK = threading.Lock()

def destination(directory, subfolder, prefix):
    root = Path(directory).expanduser()
    if not root.is_absolute():
        raise ValueError('Save directory must be absolute.')
    sub = Path(subfolder)
    if sub.is_absolute() or '..' in sub.parts:
        raise ValueError('Subfolder must stay beneath Save directory.')
    target = (root / sub).resolve()
    if not target.is_relative_to(root.resolve()):
        raise ValueError('Subfolder escapes Save directory.')
    if not prefix or re.search(r'[<>:"/\\|?*\x00-\x1f]', prefix) or prefix.endswith((' ', '.')):
        raise ValueError('Use a valid Windows filename prefix.')
    if prefix.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]}:
        raise ValueError('This prefix is reserved by Windows.')
    return target

def export(image, metadata, directory, subfolder='', filename_prefix='ComfyUI', png_metadata='None', format='PNG', disabled=False):
    if format not in ('PNG','TIFF'):
        raise ValueError('Unsupported format.')
    target = destination(directory, subfolder, filename_prefix)
    options = {}
    warning = ''
    if format == 'PNG' and png_metadata == 'Full workflow':
        if disabled:
            warning = 'Workflow metadata disabled by ComfyUI server setting.'
        else:
            if metadata.get('workflow') is None or metadata.get('prompt') is None:
                raise ValueError('Captured workflow is unavailable. Select None or generate from the UI again.')
            info = PngInfo()
            for key in ('workflow', 'prompt'):
                info.add_text(key, json.dumps(metadata[key]))
            options['pnginfo'] = info
    if format == 'TIFF':
        target /= 'TIFF'
        options['compression'] = 'tiff_adobe_deflate'
    target.mkdir(parents=True, exist_ok=True)
    suffix = '.png' if format == 'PNG' else '.tif'
    with WRITE_LOCK:
        counter = 1
        while True:
            path = target / f'{filename_prefix}_{counter:05d}{suffix}'
            try:
                stream = path.open('xb')
                break
            except FileExistsError:
                counter += 1
        try:
            with stream:
                clean = Image.frombytes(image.mode, image.size, image.tobytes())
                clean.save(stream, format=format, **options)
        except Exception:
            path.unlink(missing_ok=True)
            raise
    return {'path': str(path), 'warning': warning}
