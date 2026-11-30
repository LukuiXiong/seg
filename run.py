"""CaPTk preprocessing with persistent patient-level resume (Python 3.6+)."""
import argparse
import gzip
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

MODALITIES = ('FL', 'T1', 'T1CE', 'T2')
ROOT = Path('/preprocessed')
INPUT = Path('/input')


def shape(path):
    opener = gzip.open if str(path).endswith('.gz') else open
    with opener(str(path), 'rb') as stream:
        header = stream.read(348)
    if len(header) < 348:
        raise ValueError('truncated NIfTI header')
    endian = '<' if struct.unpack('<i', header[:4])[0] == 348 else '>'
    if struct.unpack(endian + 'i', header[:4])[0] != 348:
        raise ValueError('expected NIfTI-1 header')
    dims = struct.unpack(endian + '8h', header[40:56])
    return tuple(dims[1:1 + dims[0]])


def valid(path):
    try:
        dims = shape(path)
        return len(dims) == 3 and all(n > 0 for n in dims) and path.stat().st_size > 348
    except Exception:
        return False


def discover():
    patients = {}
    for file in sorted(INPUT.glob('*.nii*')):
        match = re.fullmatch(r'(.+)_(FL|T1|T1CE|T2)\.nii(?:\.gz)?', file.name)
        if match:
            patients.setdefault(match[1], {}).setdefault(match[2], []).append(file)
    return patients


def save_report(rows):
    target = ROOT / 'preproc_resume_report.json'
    temp = target.with_suffix('.json.tmp')
    with temp.open('w') as handle:
        json.dump(rows, handle, indent=2)
    os.replace(str(temp), str(target))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check-only', action='store_true')
    args = parser.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True)
    patients = discover()
    rows = []
    print('Found {} patients. check_only={}'.format(len(patients), args.check_only), flush=True)
    for sub, inputs in sorted(patients.items()):
        final = {m: ROOT / (sub + '_' + m + '_to_SRI.nii.gz') for m in MODALITIES}
        row = {'patient': sub, 'status': 'pending'}
        rows.append(row)
        try:
            numbered = [ROOT / (sub + '_{:04d}.nii.gz'.format(i)) for i in range(4)]
            if all(valid(p) for p in final.values()) or all(valid(p) for p in numbered):
                row['status'] = 'existing'
                print('[SKIP complete] ' + sub, flush=True)
                continue
            work = ROOT / '.preproc_work' / sub
            # Recover a finished computation interrupted during publication.
            recoverable = all(valid(final[m]) or valid(work / (m + '_to_SRI.nii.gz')) for m in MODALITIES)
            if not recoverable:
                issues = []
                for m in MODALITIES:
                    files = inputs.get(m, [])
                    if len(files) != 1:
                        issues.append('{}: expected one file, found {}'.format(m, len(files)))
                    else:
                        dims = shape(files[0])
                        if len(dims) != 3:
                            issues.append('{}: shape={}'.format(m, dims))
                if issues:
                    raise ValueError('; '.join(issues))
            if args.check_only:
                row['status'] = 'recoverable' if recoverable else 'needs_processing'
                print('[{}] {}'.format(row['status'], sub), flush=True)
                continue
            if not recoverable:
                work.mkdir(parents=True, exist_ok=True)
                command = ['/opt/captk/1.8.1/usr/bin/BraTSPipeline']
                for flag, modality in (('-t1', 'T1'), ('-t1c', 'T1CE'), ('-t2', 'T2'), ('-fl', 'FL')):
                    command.extend([flag, str(inputs[modality][0])])
                command.extend(['--skullStrip', '0', '--brainTumor', '0', '--interFiles', '0', '-o', str(work)])
                print('[RUN] ' + sub, flush=True)
                with (work / 'pipeline.log').open('a') as log:
                    result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
                if result.returncode:
                    raise RuntimeError('CaPTk exit={}; see {}'.format(result.returncode, work / 'pipeline.log'))
                if not all(valid(work / (m + '_to_SRI.nii.gz')) for m in MODALITIES):
                    raise RuntimeError('CaPTk did not produce four readable 3D outputs; see {}'.format(work / 'pipeline.log'))
            # Publish through temporary files; never expose partial copied NIfTI.
            for m in MODALITIES:
                source = work / (m + '_to_SRI.nii.gz')
                if recoverable and valid(final[m]):
                    continue
                temp = final[m].with_name(final[m].name + '.partial')
                shutil.copyfile(str(source), str(temp))
                os.replace(str(temp), str(final[m]))
            if not all(valid(p) for p in final.values()):
                raise RuntimeError('Final output validation failed')
            row['status'] = 'recovered' if recoverable else 'completed'
            print('[OK] ' + sub, flush=True)
        except Exception as exc:
            row['status'] = 'failed'
            row['error'] = '{}: {}'.format(type(exc).__name__, exc)
            print('[FAILED] {}: {}'.format(sub, row['error']), flush=True)
        finally:
            if not args.check_only:
                save_report(rows)
    from collections import Counter
    print('SUMMARY ' + json.dumps(dict(Counter(r['status'] for r in rows))), flush=True)
    # Gate downstream services if any patient remains unresolved.
    return 1 if any(r['status'] == 'failed' for r in rows) else 0


if __name__ == '__main__':
    sys.exit(main())
