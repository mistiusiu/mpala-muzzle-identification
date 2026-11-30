# MPALA Muzzle Identification (DSA4050)

Notebooks are kept and edited locally and run on a Google Colab T4 GPU through the
official [Colab CLI](https://github.com/googlecolab/google-colab-cli) (`google-colab-cli`).
Each week has its own self-contained notebook, all kept in `notebooks/`:

| Notebook | Content |
|---|---|
| `(DSA4050_FS26)_MPALA_EDA_and_Data_Partitioning` | Week 1: EDA and the animal-level train/test split |
| `(DSA4050_FS26)_Roboflow_Setup_and_Validation` | Week 1: Roboflow annotation project setup |
| `(DSA4050_FS26)_Preprocessing,_YOLO_ROI_Detection_&_Model_Development` | Week 2: CLAHE preprocessing, ROI crops, ResNet50 / VGG16_BN baselines |
| `(DSA4050_FS26)_YOLOv8_Muzzle_Detector_Training` | YOLOv8s muzzle detector, 15% holdout split on `animal_id`, IoU evaluation |
| `(DSA4050_FS26)_Class_Imbalance_&_Deep_Embedding_Learning` | Week 3: class imbalance, Triplet / SimCLR / SimCLR → Triplet embedders |
| `(DSA4050_FS26)_Robustness_Testing,_Latency_&_Final_Evaluation` | Week 4: robustness, latency, open-set enrollment, deploy bundle |

The Week 4 notebook writes the deployable bundle (detector, embedder, `muzzle_id.py`,
`muzzle_pipeline.json`) to `MyDrive/MPALA_CLAHE/deploy`; a local copy is kept in the
gitignored `models/deploy/`.

The live demo (detect, identify, enroll, reject an unknown cow) is a Django + React app in
[`demo/`](demo/README.md), shipped as a single Docker image.

## Setup

```bash
poetry env use python3.14   # 3.12–3.14 supported
poetry install
```

The first `colab` command opens an OAuth flow: visit the printed URL, approve, and paste
the code back. The token is cached in the OS keyring.

```bash
poetry run colab sessions
```

## Start a GPU session

```bash
poetry run colab new -s mpala --gpu T4
poetry run colab drivemount -s mpala      # interactive Drive consent, once per VM
```

Always release the VM when done — idle sessions burn compute units:

```bash
poetry run colab stop -s mpala
```

## Option A — JupyterLab locally, kernels on the T4

```bash
poetry run python tools/colab_lab.py -s mpala
```

Notebooks open from this folder, but every kernel runs on the Colab VM (GPU, `/content`
working directory, mounted Drive). Run cells as usual and watch outputs live.
`tools/colab_lab.py` renews the hourly runtime token automatically.

Colab Secrets (`google.colab.userdata`) need the Colab web UI, so cells that read
`ROBOFLOW_API_KEY` from them won't work here; skip them or set the variable in a cell.

## Option B — headless run with a live log

```bash
mkdir -p logs
poetry run colab exec -s mpala --timeout 0 -f "notebooks/<notebook>.ipynb" > logs/run.log 2>&1 &
tail -f logs/run.log
```

Outputs are written to `notebooks/<notebook>_output.ipynb` when the run finishes.

## Other useful commands

`colab status`, `colab ls /content`, `colab download`, `colab log -s mpala -o log.md`,
`colab url -s mpala --open` (opens the session in the Colab web UI).
