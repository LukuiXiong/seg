"""Resume brain-mask prediction and application; never move cached masks."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

import nibabel as nib
import numpy as np

from pipeline_resume_common import patients, readable, quarantine, save_report, publish_copy


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check-only', action='store_true')
    args = parser.parse_args()
    inputs = patients('/input')
    output = Path('/output')
    cache = Path('/nnUNet_trained_models/nnUNet_prediction')
    cache.mkdir(parents=True, exist_ok=True)
    pending = []
    rows = []
    for sub, images in inputs.items():
        mask = output / (sub + '_pred_brainMask.nii.gz')
        outputs = [output / (sub + '_{:04d}_ss.nii.gz'.format(i)) for i in range(4)]
        complete = readable(mask, images[0]) and all(readable(p, r) for p, r in zip(outputs, images))
        cached = cache / (sub + '.nii.gz')
        mask_available = readable(mask, images[0]) or readable(cached, images[0])
        status = 'existing' if complete else ('needs_mask_application' if mask_available else 'needs_prediction')
        rows.append({'patient': sub, 'status': status})
        if not complete:
            pending.append((sub, images, mask, outputs))
        print('[{}] {}'.format(status, sub), flush=True)
    if args.check_only:
        print('CHECK patients={} pending={}'.format(len(inputs), len(pending)), flush=True)
        return 0
    if not pending:
        save_report(output / 'skull_strip_resume_report.json', rows)
        return 0
    # Only expose original four-channel inputs to nnUNet; masks and _ss files
    # sharing /input must never be treated as extra modalities.
    staging = cache / '.pending_inputs'
    staging.mkdir(exist_ok=True)
    for old in staging.iterdir():
        if old.is_symlink():
            old.unlink()
    need_prediction = False
    for sub, images, mask, outputs in pending:
        cached = cache / (sub + '.nii.gz')
        if readable(mask, images[0]):
            if not readable(cached, images[0]):
                publish_copy(mask, cached)
        elif not readable(cached, images[0]):
            quarantine(cached)
            need_prediction = True
        for image in images:
            (staging / image.name).symlink_to(image)
    if need_prediction:
        os.environ['nnUNet_raw_data_base'] = 'nnUNet_raw_data_base'
        os.environ['nnUNet_preprocessed'] = 'nnUNet_preprocessed'
        os.environ['RESULTS_FOLDER'] = 'nnUNet_trained_models'
        command = ['nnUNet_predict', '-i', str(staging), '-o', str(cache), '-t', 'Task070_autosegm', '-m', '3d_fullres']
        code = subprocess.call(command)
        if code:
            print('Prediction exited {}; completed cached masks will still be applied.'.format(code), flush=True)
    row_map = {row['patient']: row for row in rows}
    failures = 0
    for sub, images, mask, outputs in pending:
        row = row_map[sub]
        try:
            cached = cache / (sub + '.nii.gz')
            if not readable(mask, images[0]):
                if not readable(cached, images[0]):
                    raise RuntimeError('No valid brain mask; retry prediction')
                publish_copy(cached, mask)
            brain = np.asanyarray(nib.load(str(mask)).dataobj) > 0
            for source, destination in zip(images, outputs):
                if readable(destination, source):
                    continue
                image = nib.load(str(source))
                data = np.array(image.dataobj, copy=True)
                data[~brain] = 0
                result = nib.Nifti1Image(data, image.affine, image.header.copy())
                temp = destination.with_name('.' + destination.name[:-7] + '.partial.nii.gz')
                nib.save(result, str(temp))
                if not readable(temp, source):
                    raise RuntimeError('Invalid masked image')
                os.replace(str(temp), str(destination))
            row['status'] = 'completed'
            print('[OK] ' + sub, flush=True)
        except Exception as exc:
            failures += 1
            row.update(status='failed', error=str(exc))
            print('[FAILED] {}: {}'.format(sub, exc), flush=True)
        finally:
            save_report(output / 'skull_strip_resume_report.json', rows)
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
