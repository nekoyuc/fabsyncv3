#!/usr/bin/env python3
"""Render a binary STL with a portable CPU rasterizer; preserve source geometry."""
import argparse
import ctypes
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import numpy as np
from PIL import Image


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input', required=True, type=Path)
    ap.add_argument('--work-dir', required=True, type=Path)
    ap.add_argument('--up-axis', choices=['X', 'Y', 'Z'], default='Z')
    ap.add_argument('--front-angle', type=float, default=0)
    ap.add_argument('--size', type=int, default=1200)
    ap.add_argument('--view-mode', choices=['hero', 'all'], default='all')
    args = ap.parse_args()
    if args.size < 128 or args.size > 6000:
        ap.error('--size must be between 128 and 6000')
    if not math.isfinite(args.front_angle):
        ap.error('--front-angle must be finite')
    source = args.input.resolve()
    root = args.work_dir.resolve()
    if args.view_mode == 'hero':
        root = root / 'hero-preview'
    root.mkdir(parents=True, exist_ok=True)
    (root / 'renders').mkdir(exist_ok=True)
    if args.view_mode == 'all':
        # A failed or interrupted batch must not appear complete to the PDF builder.
        (root / 'views.json').unlink(missing_ok=True)
    with source.open('rb') as f:
        header = f.read(84)
        if len(header) != 84:
            raise ValueError('Not a valid binary STL; use a native importer for ASCII STL.')
        n = int.from_bytes(header[80:84], 'little')
        if n == 0 or source.stat().st_size != 84 + n * 50:
            raise ValueError('Binary STL length/count mismatch; ASCII STL is not supported.')
        dtype = np.dtype([('normal', '<f4', 3), ('v', '<f4', (3, 3)), ('attr', '<u2')])
        data = np.fromfile(f, dtype=dtype, count=n)
    vertices = np.array(data['v'], dtype=np.float32)
    del data
    if not np.isfinite(vertices).all():
        raise ValueError('STL has non-finite vertex coordinates.')
    mn = vertices.min((0, 1)); mx = vertices.max((0, 1))
    meta = {'source': source.name, 'bounds_min': mn.tolist(), 'bounds_max': mx.tolist(),
            'size': (mx - mn).tolist(), 'triangles': n, 'up_axis': args.up_axis,
            'front_angle': args.front_angle, 'units': 'unspecified by STL'}
    vertices -= (mn + mx) / 2
    # Right-handed axis permutations put the selected original axis upright.
    if args.up_axis == 'X':
        vertices = np.ascontiguousarray(vertices[:, :, [1, 2, 0]])
    elif args.up_axis == 'Y':
        vertices = np.ascontiguousarray(vertices[:, :, [2, 0, 1]])
    diameter = 2 * float(np.max(np.linalg.norm(vertices.reshape(-1, 3), axis=1)))
    if not math.isfinite(diameter) or diameter <= 0:
        raise ValueError('STL has no renderable spatial extent.')
    # Uniform in-memory normalization makes lighting/cavity thresholds unit independent.
    vertices /= diameter
    normals = np.cross(vertices[:, 1] - vertices[:, 0], vertices[:, 2] - vertices[:, 0])
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-15)
    (root / 'metadata.json').write_text(json.dumps(meta, indent=2))
    compiler = os.environ.get('CXX') or shutil.which('clang++') or shutil.which('g++')
    if not compiler:
        raise RuntimeError('A C++ compiler is required; set CXX to its executable path.')
    if sys.platform == 'darwin':
        suffix, flags = '.dylib', ['-dynamiclib']
    elif sys.platform.startswith('linux'):
        suffix, flags = '.so', ['-shared', '-fPIC']
    else:
        raise RuntimeError('CPU helper supports macOS/Linux; use a native renderer here.')
    libpath = root / ('preview-raster' + suffix)
    subprocess.run([compiler, '-std=c++11', '-O3', *flags,
                    str(Path(__file__).with_name('raster.cpp')), '-o', str(libpath)], check=True)
    lib = ctypes.CDLL(str(libpath))
    ptr = np.ctypeslib.ndpointer(dtype=np.float32, flags='C_CONTIGUOUS')
    lib.raster.argtypes = [ptr, ptr, ctypes.c_int, ctypes.c_int, ctypes.c_int, ptr, ptr]
    lib.raster.restype = None
    w = round(args.size * 4 / 3)
    scale = w * .90
    views = [{'name': 'hero', 'azimuth': 30, 'elevation': 20, 'group': 'hero'}]
    for group, elevation, step in [('level', 0, 30), ('upper', 45, 60), ('lower', -45, 60)]:
        for azimuth in range(0, 360, step):
            views.append({'name': f'{group}_{azimuth:03d}', 'azimuth': azimuth,
                          'elevation': elevation, 'group': group})
    views += [{'name': 'top', 'azimuth': 0, 'elevation': 90, 'group': 'axial'},
              {'name': 'bottom', 'azimuth': 0, 'elevation': -90, 'group': 'axial'}]
    if args.view_mode == 'hero':
        views = views[:1]
    for view in views:
        a = math.radians(view['azimuth'] + args.front_angle)
        e = math.radians(view['elevation'])
        direction = np.array([math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)])
        right = np.array([math.cos(a), math.sin(a), 0])
        up = np.cross(direction, right)
        basis = np.stack([right, up, direction], axis=1).astype(np.float32)
        projected = np.ascontiguousarray(vertices @ basis)
        projected[:, :, 0] = projected[:, :, 0] * scale + w / 2
        projected[:, :, 1] = -projected[:, :, 1] * scale + w / 2
        camera_normals = np.ascontiguousarray(normals @ basis)
        z = np.full((w, w), -1e10, dtype=np.float32)
        shade = np.zeros((w, w), dtype=np.float32)
        lib.raster(projected, camera_normals, n, w, w, z, shade)
        mask = z > -1e9
        if not mask.any():
            raise ValueError(f"No visible surface in {view['name']}; inspect source geometry.")
        occ = np.zeros_like(z)
        offsets = [(0, 3), (0, -3), (3, 0), (-3, 0), (4, 4), (-4, 4),
                   (4, -4), (-4, -4), (0, 9), (9, 0), (0, -9), (-9, 0)]
        for dy, dx in offsets:
            dy = round(dy * w / 1600); dx = round(dx * w / 1600)
            delta = np.roll(z, (dy, dx), (0, 1)) - z
            occ += ((delta > .0015) & (delta < .04) & mask).astype(np.float32) * np.clip(delta / .014, 0, 1)
        shade *= 1 - .38 * occ / len(offsets)
        rgb = np.full((w, w, 3), 255, dtype=np.float32)
        linear = np.clip(shade[mask, None] * np.array([.85, .85, .83])[None, :], 0, 1)
        rgb[mask] = 255 * np.where(linear <= .0031308, 12.92 * linear, 1.055 * linear ** (1 / 2.4) - .055)
        image = Image.fromarray(rgb.astype('uint8')).resize((args.size, args.size), Image.Resampling.LANCZOS)
        image.save(root / 'renders' / f"{view['name']}.png")
        print('Rendered', view['name'], flush=True)
    manifest = 'view.json' if args.view_mode == 'hero' else 'views.json'
    pending = root / (manifest + '.tmp')
    pending.write_text(json.dumps(views, indent=2))
    pending.replace(root / manifest)


if __name__ == '__main__':
    main()
