"""Shared validation and atomic output helpers for Docker inference."""
import json
import os
from pathlib import Path
import time

import nibabel as nib
import numpy as np


def readable(path, reference=None):
    try:
        image = nib.load(str(path))
        if len(image.shape) != 3 or min(image.shape) <= 0:
            return False
        data = np.asanyarray(image.dataobj)
        if not np.isfinite(data).all():
            return False
        if reference:
            ref = nib.load(str(reference))
            if image.shape != ref.shape or not np.allclose(image.affine, ref.affine, atol=0.001):
                return False
        return True
    except Exception:
        return False


def patients(root):
    result = {}
    for file in sorted(Path(root).glob('*_0000.nii.gz')):
        sub = file.name[:-12]
        inputs = [Path(root) / (sub + '_{:04d}.nii.gz'.format(i)) for i in range(4)]
        if not all(p.is_file() for p in inputs):
            raise RuntimeError('Missing modality for ' + sub)
        result[sub] = inputs
    if not result:
        raise RuntimeError('No four-channel patient inputs found')
    return result


def quarantine(path):
    path = Path(path)
    if path.exists():
        backup = path.parent / '.resume_rejected'
        backup.mkdir(exist_ok=True)
        os.replace(str(path), str(backup / (str(int(time.time() * 1e9)) + '_' + path.name)))


def save_report(path, rows):
    path = Path(path)
    temp = path.with_suffix('.tmp')
    with temp.open('w') as handle:
        json.dump(rows, handle, indent=2)
    os.replace(str(temp), str(path))


def publish_copy(source, dest):
    import shutil
    dest = Path(dest)
    temp = dest.with_name('.' + dest.name + '.partial')
    shutil.copyfile(str(source), str(temp))
    os.replace(str(temp), str(dest))
