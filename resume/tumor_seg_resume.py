"""Resume wrapper around the original encrypted model, without modifying it."""
import argparse
import inspect
import os
from pathlib import Path
import runpy
import sys

from pipeline_resume_common import patients, readable, quarantine, save_report, publish_copy


def clean_input_folder(inputs):
    """Expose exactly four numbered channels, excluding masks and _ss data."""
    import tempfile
    folder = Path(tempfile.mkdtemp(prefix='tumor_channels_'))
    for images in inputs.values():
        for image in images:
            os.symlink(str(image.resolve()), str(folder / image.name))
    return folder


def segmentation_path(sub, reference):
    final = Path('/output') / (sub + '_pred_brainTumorSeg.nii.gz')
    if readable(final, reference):
        return final
    return Path('/output') / (sub + '.nii.gz')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check-only', action='store_true')
    args = parser.parse_args()
    inputs = patients('/input')
    rows = []
    pending = []
    for sub, images in inputs.items():
        target = segmentation_path(sub, images[0])
        good = readable(target, images[0])
        rows.append({'patient': sub, 'status': 'existing' if good else 'needs_prediction'})
        if not good:
            pending.append((target, images[0]))
        print('[{}] {}'.format(rows[-1]['status'], sub), flush=True)
    if args.check_only:
        print('CHECK patients={} pending={}'.format(len(inputs), len(pending)), flush=True)
        return 0
    report = Path('/output/tumor_seg_resume_report.json')
    save_report(report, rows)
    if not pending:
        return 0
    for path, ref in pending:
        quarantine(path)
    # The encrypted launcher publishes predictions under a final suffix.
    # Seed nnUNet's plain-name outputs so completed final masks also skip
    # prediction when some other patients still need processing.
    for sub, images in inputs.items():
        final = Path('/output') / (sub + '_pred_brainTumorSeg.nii.gz')
        plain = Path('/output') / (sub + '.nii.gz')
        if readable(final, images[0]) and not readable(plain, images[0]):
            publish_copy(final, plain)
    import nnunet.inference.predict as predict
    clean_inputs = clean_input_folder(inputs)
    # Enforce skip behavior even if the encrypted launcher requests overwrite.
    # Do not alter model loading, weights, preprocessing, or predictions.
    def wrap(function):
        signature = inspect.signature(function)
        def resumed(*args, **kwargs):
            bound = signature.bind_partial(*args, **kwargs)
            bound.arguments['overwrite_existing'] = False
            if 'input_folder' in signature.parameters:
                bound.arguments['input_folder'] = str(clean_inputs)
            return function(*bound.args, **bound.kwargs)
        return resumed
    for name in ('predict_from_folder', 'predict_cases', 'predict_cases_fast', 'predict_cases_fastest'):
        setattr(predict, name, wrap(getattr(predict, name)))
    sys.path.insert(0, '/dist')
    sys.argv = ['/dist/nnunet-encrypted.py']
    error = ''
    # The encrypted launcher contains its own folder-scanning implementation,
    # so patching nnUNet's public entry point alone is insufficient. Redirect
    # enumeration of /input only; actual file reads remain on the original
    # four-channel images. Other directories and the model are unaffected.
    original_listdir = os.listdir
    original_scandir = os.scandir
    def scan_target(path):
        try:
            if os.path.abspath(os.fsdecode(path)) == '/input':
                return str(clean_inputs)
        except (TypeError, ValueError):
            pass
        return path
    os.listdir = lambda path='.': original_listdir(scan_target(path))
    os.scandir = lambda path='.': original_scandir(scan_target(path))
    try:
        runpy.run_path('/dist/nnunet-encrypted.py', run_name='__main__')
    except SystemExit as exc:
        if exc.code:
            error = 'Model exit {}'.format(exc.code)
    except Exception as exc:
        error = str(exc)
    finally:
        os.listdir = original_listdir
        os.scandir = original_scandir
        import shutil
        shutil.rmtree(str(clean_inputs))
    failures = 0
    for row in rows:
        target = segmentation_path(row['patient'], inputs[row['patient']][0])
        if readable(target, inputs[row['patient']][0]):
            if row['status'] != 'existing':
                row['status'] = 'completed'
        else:
            row.update(status='failed', error=error or 'Missing/invalid segmentation')
            failures += 1
    save_report(report, rows)
    print('SUMMARY patients={} failed={}'.format(len(rows), failures), flush=True)
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
