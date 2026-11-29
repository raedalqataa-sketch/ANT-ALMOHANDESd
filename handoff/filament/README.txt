Filament 1.53.4 standalone experiment, not integrated into customer pages.
Run from this directory. Requires Python, Playwright and /usr/bin/chromium.
Fetch the pinned published npm package, retaining its license.
mkdir -p package
curl -fsSL https://registry.npmjs.org/filament/-/filament-1.53.4.tgz | tar xz
python run.py
Blender comparison can be regenerated with:
blender -b -t 6 -P scene.py -- model.json cycles.png
Results were measured using Chromium with software SwiftShader on the development machine.
1920x1080: 5.24 seconds. 3840x2160: 17.02 seconds.
Times include local page loading and image encoding. No physical phone or WAN measurement.
Camera and exported villa are shared with Cycles. Lighting and material implementation differ.
The current reference model ID is front-ground-suite. Verify its correspondence to the
historical reference proposal number 2 before making historical comparison claims.
scene.py is a copy of the existing Cycles scene with GLB and camera export added.
The absolute output paths were made relative to output_path for transfer.
Raw model/camera, exported GLB, runner and result logs are preserved.
