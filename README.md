# Pediatric Brain Tumor Segmentation Pipeline

This repository is adapted from the [D3b project](https://github.com/d3b-center/peds-brain-seg-pipeline-public) for personal research use. See [LICENSE](LICENSE) for the original terms and the upstream project for citations.

## Pipeline overview

This pipeline uses four MRI sequences per patient to segment pediatric brain tumors. The upstream segmentation model was trained with nnU-Net on data from multiple institutions.

1. Preprocess the MRI scans with the [CaPTk BraTS pipeline](https://cbica.github.io/CaPTk/preprocessing_brats.html).
2. Generate a brain mask for skull stripping.
3. Generate a tumor segmentation from the preprocessed MRI scans.
4. Normalize the intensities of the skull-stripped images.
5. Extract radiomic features.

One label map is saved per patient. It may contain up to four tumor subregions:

| Label | Tumor subregion |
| --- | --- |
| 1 | Enhancing tumor (ET) |
| 2 | Non-enhancing tumor (NET) |
| 3 | Cyst (CC) |
| 4 | Edema (ED) |

## Changes from upstream

- Added per-subject resume support for preprocessing, skull stripping, and tumor segmentation, so completed cases can be skipped on reruns.
- Updated the Docker setup to use the resume scripts and a CUDA 12.1 PyTorch build for GPU skull stripping.

## 1. Prepare the input

In the repository root, create an `input/` directory. For each subject, provide one 3D NIfTI file for each sequence: T2-FLAIR (`FL`), T1-weighted (`T1`), post-contrast T1-weighted (`T1CE`), and T2-weighted (`T2`). Use a consistent subject ID and the exact suffixes shown below. Both `.nii` and `.nii.gz` are accepted.

```text
input/
  sub001_FL.nii.gz
  sub001_T1.nii.gz
  sub001_T1CE.nii.gz
  sub001_T2.nii.gz
```

Missing or duplicate sequence files for a new subject cause preprocessing to fail and prevent downstream segmentation for the batch. The pipeline does not fill in missing sequences.

## 2. Run the pipeline

1. [Install Docker](https://docs.docker.com/engine/install/).

2. Build the two images from the repository root before the first run:

   ```bash
   docker build -f Dockerfile.preproc -t peds-brain-tumor-preproc:patched .
   docker build -f Dockerfile.skullstrip -t peds-brain-auto-skull-strip:gpu .
   ```

3. Start the pipeline:

   ```bash
   docker compose up
   ```

## 3. Outputs and resuming

- Tumor masks: `output/<subject_id>_pred_brainTumorSeg.nii.gz`.
- Preprocessed images: `preprocessed/`.

```bash
docker compose up
```

If you want to resume from where you left off, do not delete `preprocessed/`, `output/`, or `resume-cache/`.

## 4. Run one stage at a time

Run these commands from the repository root after building the images in Step 2. Each command uses the main `docker-compose.yml` and runs only the named service. The `--no-deps` flag skips automatic startup of prerequisite services, so make sure the required files already exist.

| Stage | Required input | Command |
| --- | --- | --- |
| Preprocess | Four raw scans per subject in `input/` | `docker compose run --rm --no-deps preproc` |
| Prepare nnU-Net channels | Four registered scans per subject in `preprocessed/` | `docker compose run --rm --no-deps prepare-channels` |
| Skull stripping | Numbered nnU-Net channels (`0000`–`0003`) in `preprocessed/` | `docker compose run --rm --no-deps skull-strip` |
| Tumor segmentation | Numbered nnU-Net channels (`0000`–`0003`) in `preprocessed/` | `docker compose run --rm --no-deps tumor-segmentation` |
| Intensity normalization | Skull-stripped images in `preprocessed/` | `docker compose run --rm --no-deps normalization` |
| Radiomic feature extraction | Normalized images and tumor masks in `output/` | `docker compose run --rm --no-deps feature-extraction` |

After channel preparation, skull stripping and tumor segmentation can run independently. Normalization follows skull stripping. Feature extraction requires both normalization and tumor segmentation to finish.

The separate `docker-compose-*.yml` files use the upstream images and may use different input paths. Use the commands above to keep the same paths and resume scripts as the full pipeline. See [Docker Compose run](https://docs.docker.com/reference/cli/docker/compose/run/) for command options.
