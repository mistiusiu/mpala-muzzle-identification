"""Launch a local JupyterLab whose kernels run on a Colab runtime.

Notebook files stay on this machine; every kernel is started on the Colab VM
(GPU and all) through Jupyter Server's gateway mode, using the URL and proxy
token that the `colab` CLI stores for a session.

Usage:
    poetry run colab new -s mpala --gpu T4
    poetry run python tools/colab_lab.py -s mpala [extra jupyter lab options]
"""

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from jupyter_server.gateway.gateway_client import GatewayTokenRenewerBase

SESSIONS_FILE = Path("~/.config/colab-cli/sessions.json").expanduser()
TOKEN_HEADER = "X-Colab-Runtime-Proxy-Token"
REFRESH_MARGIN = timedelta(minutes=10)
SESSION_ENV = "COLAB_LAB_SESSION"
COLAB_BIN = str(Path(sys.executable).with_name("colab"))

# Gateway kernels start in "/", not Colab's usual "/content". An IPython startup
# file on the VM restores the Colab behaviour so relative paths in notebooks work.
VM_STARTUP_CODE = """
from pathlib import Path
from IPython.paths import get_ipython_dir
startup = Path(get_ipython_dir()) / "profile_default" / "startup" / "00-colab-lab-cwd.py"
startup.parent.mkdir(parents=True, exist_ok=True)
startup.write_text("import os\\nos.makedirs('/content', exist_ok=True)\\nos.chdir('/content')\\n")
print("[colab-lab] VM kernels will start in /content")
"""


def read_session(name):
    sessions = json.loads(SESSIONS_FILE.read_text())
    if name not in sessions:
        sys.exit(f"No colab session named '{name}'. Run: colab new -s {name} --gpu T4")
    return sessions[name]


def expires_soon(session):
    expires_at = session.get("token_expires_at")
    if not expires_at:
        return True
    expires_at = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
    return expires_at - datetime.now(timezone.utc) <= REFRESH_MARGIN


def fresh_session(name):
    """Session metadata with a token that is not about to expire.

    `colab status` refreshes the runtime proxy token when it is close to expiry
    and writes it back to sessions.json, so we let the CLI do the renewal.
    """
    session = read_session(name)
    if expires_soon(session):
        subprocess.run([COLAB_BIN, "status", "-s", name], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        session = read_session(name)
    return session


class ColabTokenRenewer(GatewayTokenRenewerBase):
    """Hands Jupyter Server a current Colab proxy token before every gateway request."""

    def get_token(self, auth_header_key, auth_scheme, auth_token, **kwargs):
        return fresh_session(os.environ[SESSION_ENV])["token"]


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-s", "--session", default="mpala", help="colab session name")
    parser.add_argument("--port", type=int, default=8888)
    parser.add_argument("--no-browser", action="store_true")
    args, jupyter_args = parser.parse_known_args()

    session = fresh_session(args.session)
    print(f"[colab-lab] Kernels will run on {session['accelerator'] or 'CPU'} "
          f"runtime '{args.session}' ({session['endpoint']})", flush=True)

    subprocess.run([COLAB_BIN, "exec", "-s", args.session], input=VM_STARTUP_CODE,
                   text=True, check=True)

    env = dict(os.environ)
    env[SESSION_ENV] = args.session
    env["JUPYTER_GATEWAY_AUTH_TOKEN"] = session["token"]  # kept off the command line
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(Path(__file__).parent),
                                                      env.get("PYTHONPATH")]))
    cmd = [
        sys.executable, "-m", "jupyter", "lab",
        f"--port={args.port}",
        f"--gateway-url={session['url']}",
        f"--GatewayClient.auth_header_key={TOKEN_HEADER}",
        "--GatewayClient.auth_scheme=",
        '--GatewayClient.headers={"X-Colab-Client-Agent": "colab-cli"}',
        "--GatewayClient.gateway_token_renewer_class=colab_lab.ColabTokenRenewer",
        "--GatewayClient.request_timeout=120",
    ]
    if args.no_browser:
        cmd.append("--no-browser")
    cmd.extend(jupyter_args)
    os.execvpe(cmd[0], cmd, env)


if __name__ == "__main__":
    main()
