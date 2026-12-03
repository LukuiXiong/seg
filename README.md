# Pediatric Brain Tumor Segmentation Pipeline

This repository is adapted from the [D3b project](https://github.com/d3b-center/peds-brain-seg-pipeline-public) for personal research use. See [LICENSE](LICENSE) for the original terms and the upstream project for citations.

## Requirements

- Docker with the Compose plugin
- An NVIDIA GPU accessible to Docker
- Internet access for the initial image builds and downloads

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

From the repository root, build the two local images before the first run:

```bash
docker build -f Dockerfile.preproc -t peds-brain-tumor-preproc:patched .
docker build -f Dockerfile.skullstrip -t peds-brain-auto-skull-strip:gpu .
```

Then start the pipeline:

```bash
docker compose up
```

## 3. Find the output or resume a run

- Tumor masks: `output/<subject_id>_pred_brainTumorSeg.nii.gz`.
- Preprocessed images: `preprocessed/`.
- To resume after an interruption, keep `preprocessed/`, `output/`, and `resume-cache/`, then run `docker compose up` again.
