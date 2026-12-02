# another-image-saver

**Preview/Save Image** is a ComfyUI output node that previews a single image and lets you save it as PNG or TIFF. You can also save a PNG automatically on each run.

## Installation

From your ComfyUI directory, run:

```sh
git clone https://github.com/cosmic-dirtbag/another-image-saver.git custom_nodes/another-image-saver
```

Restart ComfyUI and refresh the frontend. Open ComfyUI on the same machine as the server using `localhost` or `127.0.0.1`. The node uses dependencies already installed with ComfyUI.

## Usage

1. Add **Preview/Save Image** and connect a single RGB or RGBA `IMAGE` output.
2. Set **save_directory** to an absolute path or use **Browse** on Windows. Optionally set **subfolder** and **filename_prefix**.
3. Queue the workflow. Click the preview to open the image at full resolution.

- **Save current PNG** saves the displayed image. Set **save_image** to **On** to save a PNG automatically when the node runs.
- **Save TIFF** writes an 8-bit, losslessly compressed TIFF in a `TIFF` subfolder of the PNG destination.
- **png_metadata** controls whether PNGs embed the workflow. Choose **Full workflow** to include it. ComfyUI's global metadata setting takes precedence.

Files are numbered automatically. Manual saves use the current destination and filename settings without rerunning the workflow. If the preview expires or the server restarts, run the workflow again to restore the manual save buttons.
