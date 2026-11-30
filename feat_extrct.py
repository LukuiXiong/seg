# mapping for tumor seg:
# | Image type      | imageID |
# | ----------- | ----------- |
# | T2w-FLAIR      | 000       |
# | T1w   | 001        |
# | T1w post-contrast   | 002        |
# | T2w   | 003        |

import os
import shutil
from glob import glob

from pipeline_modalities import MODALITIES, collect_modalities

CaPTk_dir='/opt/captk/1.8.1/usr' # path to install (in Docker container)

subjects = collect_modalities("input", tuple((mod, f"_{spec['code']}_ss_norm") for mod, spec in MODALITIES.items()))
unique_subs = sorted(subjects)

print(f'{len(unique_subs)} subjects found for processing.')

# run pre-processing on each unique subID in the input dir
# then setup pre-processed files for input into nnUNet tumor seg model
for sub in unique_subs:
    # run the main pipeline
    seg_files = glob(f'input/{sub}_pred_brainTumorSeg*')
    if not seg_files:
        print(f"WARNING: subject {sub} is missing tumor segmentation; skipping feature extraction.")
        continue
    seg_file = seg_files[0]
    image_files = []
    image_types = []
    for modality, spec in MODALITIES.items():
        if modality in subjects[sub]:
            image_files.append(subjects[sub][modality])
            image_types.append(spec["feature_label"])

    if not image_files:
        print(f"WARNING: subject {sub} has no normalized images; skipping feature extraction.")
        continue

    print(f" ========== Running CaPTk BraTSPipeline for subject ID {sub} ==========")

    # binarize the tumor segmentation ROI
    bin_roi_fn = f'{sub}_pred_brainTumorSeg.nii.gz'
    os.system(f'{CaPTk_dir}/bin/Utilities -i {seg_file} -o {bin_roi_fn} -cm')

    # run feature extraction
    feat_file = 'radiomic_feature_params_20230725.csv'
    os.system(f'{CaPTk_dir}/bin/FeatureExtraction \
        -n {sub} \
        -i {",".join(image_files)} \
        -t {",".join(image_types)} \
        -m {bin_roi_fn} \
        -r 1 \
        -l "tumor_core" \
        -p {feat_file} \
        -o "output/"')

one_csv = glob(f'output/results_*.csv')[0]
os.system(f'cat {one_csv} | head -n1 > radiomic_features.csv')
os.system('for f in output/results_*.csv; do cat "`pwd`/$f" | tail -n +2 >> output/radiomic_features.csv; done ')
