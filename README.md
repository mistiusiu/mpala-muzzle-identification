# MPALA Muzzle Identification (DSA4050)

Notebooks are kept and edited locally and run on a Google Colab T4 GPU through the
official [Colab CLI](https://github.com/googlecolab/google-colab-cli) (`google-colab-cli`).
Each week has its own self-contained notebook.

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
poetry run colab exec -s mpala --timeout 0 -f "<notebook>.ipynb" > logs/run.log 2>&1 &
tail -f logs/run.log
```

Outputs are written to `<notebook>_output.ipynb` when the run finishes.

## Other useful commands

`colab status`, `colab ls /content`, `colab download`, `colab log -s mpala -o log.md`,
`colab url -s mpala --open` (opens the session in the Colab web UI).
