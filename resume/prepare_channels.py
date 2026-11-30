"""Rename CaPTk registration outputs to nnUNet channels once, before inference."""
import argparse
import os
from pathlib import Path
import re

from pipeline_resume_common import readable

MODALITIES = ('FL', 'T1', 'T1CE', 'T2')


def prepare(root, check_only=False):
    root = Path(root)
    ids = set()
    for path in root.glob('*.nii.gz'):
        match = re.fullmatch(r'(.+)_(?:FL|T1|T1CE|T2)_to_SRI\.nii\.gz', path.name)
        if match:
            ids.add(match[1])
        match = re.fullmatch(r'(.+)_000[0-3]\.nii\.gz', path.name)
        if match:
            ids.add(match[1])
    if not ids:
        raise RuntimeError('No registered patient images in {}'.format(root))
    moves = []
    # Validate the entire plan before touching names. An interrupted rename is
    # resumable because each modality may be present under either name.
    for sub in sorted(ids):
        for index, modality in enumerate(MODALITIES):
            source = root / (sub + '_' + modality + '_to_SRI.nii.gz')
            target = root / (sub + '_{:04d}.nii.gz'.format(index))
            if source.exists() and target.exists():
                raise RuntimeError('Both names exist; refusing to overwrite: {} and {}'.format(source, target))
            image = target if target.exists() else source
            if not readable(image):
                raise RuntimeError('Missing or unreadable 3D registered image: {}'.format(image))
            if image == source:
                moves.append((source, target))
    for source, target in moves:
        if check_only:
            print('[PLAN] {} -> {}'.format(source.name, target.name), flush=True)
        else:
            if target.exists():
                raise RuntimeError('Destination appeared unexpectedly: {}'.format(target))
            os.rename(str(source), str(target))
            print('[RENAMED] {} -> {}'.format(source.name, target.name), flush=True)
    print('patients={} renamed={} check_only={}'.format(len(ids), 0 if check_only else len(moves), check_only), flush=True)
    return len(ids), len(moves)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', default='/input')
    parser.add_argument('--check-only', action='store_true')
    args = parser.parse_args()
    prepare(args.input, args.check_only)
