import argparse
import json
import os
import subprocess
import sys
import zipfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INFRA = os.path.join(REPO, "infra", "aws")
DIST = os.path.join(REPO, "dist")
ZIP_PATH = os.path.join(DIST, "diploma.zip")

INCLUDE_DIRS = ["servers", "loadgen", "shared", "scripts", "proto", "certs", "broker", "infra"]
INCLUDE_FILES = ["requirements.txt"]
SKIP_PARTS = {"__pycache__", ".venv", "dist", ".terraform"}
SKIP_SUFFIXES = (".pyc", ".tfstate", ".tfstate.backup", ".hcl")


def run(cmd, cwd=None, check=True):
    print("+", " ".join(cmd), flush=True)
    r = subprocess.run(cmd, cwd=cwd, text=True)
    if check and r.returncode != 0:
        sys.exit(f"command failed: {' '.join(cmd)}")
    return r


def tf_output():
    r = subprocess.run(["terraform", "output", "-json"], cwd=INFRA, text=True, capture_output=True)
    if r.returncode != 0:
        sys.exit("terraform output failed; run 'apply' first")
    data = json.loads(r.stdout)
    out = {k: v["value"] for k, v in data.items()}
    if "ssh_key_path" in out:
        out["ssh_key_path"] = os.path.join(INFRA, os.path.basename(out["ssh_key_path"]))
    return out


def ssh_base(key):
    return ["ssh", "-i", key, "-o", "StrictHostKeyChecking=no",
            "-o", "UserKnownHostsFile=/dev/null", "-o", "ConnectTimeout=20"]


def scp_base(key):
    return ["scp", "-i", key, "-o", "StrictHostKeyChecking=no",
            "-o", "UserKnownHostsFile=/dev/null", "-o", "ConnectTimeout=20"]


def fix_key_perms(key):
    if sys.platform == "win32":
        user = os.environ.get("USERNAME", "")
        subprocess.run(["icacls", key, "/inheritance:r"], capture_output=True)
        subprocess.run(["icacls", key, "/grant:r", f"{user}:R"], capture_output=True)


def package():
    os.makedirs(DIST, exist_ok=True)
    if os.path.exists(ZIP_PATH):
        os.remove(ZIP_PATH)
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED) as z:
        for d in INCLUDE_DIRS:
            base = os.path.join(REPO, d)
            if not os.path.isdir(base):
                continue
            for root, dirs, files in os.walk(base):
                dirs[:] = [x for x in dirs if x not in SKIP_PARTS]
                for fn in files:
                    if fn.endswith(SKIP_SUFFIXES):
                        continue
                    full = os.path.join(root, fn)
                    z.write(full, os.path.relpath(full, REPO))
        for f in INCLUDE_FILES:
            p = os.path.join(REPO, f)
            if os.path.exists(p):
                z.write(p, f)
    print("packaged ->", ZIP_PATH)


def deploy(out):
    key = out["ssh_key_path"]
    fix_key_perms(key)
    package()
    for role in ("server", "client"):
        host = f'ubuntu@{out[f"{role}_public_ip"]}'
        run(scp_base(key) + [ZIP_PATH, f"{host}:~/diploma.zip"])
        run(ssh_base(key) + [host, "rm -rf ~/diploma && mkdir -p ~/diploma && "
                                    "unzip -o -q ~/diploma.zip -d ~/diploma && "
                                    "sed -i 's/\\r$//' ~/diploma/infra/aws/*.sh ~/diploma/scripts/*.py && "
                                    "chmod +x ~/diploma/infra/aws/*.sh"])
        run(ssh_base(key) + [host, "bash ~/diploma/infra/aws/bootstrap.sh"])
    print("deploy done")


def run_experiment(out, reps, profiles, background):
    key = out["ssh_key_path"]
    host = f'ubuntu@{out["client_public_ip"]}'
    server_ip = out["server_private_ip"]
    cmd = f"bash ~/diploma/infra/aws/orchestrate.sh {server_ip} ens5 {reps} '{profiles}'"
    if background:
        remote = f"cd ~ && nohup {cmd} > ~/orch.log 2>&1 & echo started_pid $!"
        run(ssh_base(key) + [host, remote])
        print("experiment started in background; use 'status' to monitor")
    else:
        run(ssh_base(key) + [host, cmd])


def status(out):
    key = out["ssh_key_path"]
    host = f'ubuntu@{out["client_public_ip"]}'
    run(ssh_base(key) + [host,
        "echo '--- tail orch.log ---'; tail -n 25 ~/orch.log 2>/dev/null; "
        "echo '--- csv count ---'; ls ~/diploma/analysis/results/full_run_diploma/*.csv 2>/dev/null | wc -l"],
        check=False)


def collect(out):
    key = out["ssh_key_path"]
    host = f'ubuntu@{out["client_public_ip"]}'
    local_tgz = os.path.join(DIST, "results.tgz")
    run(scp_base(key) + [f"{host}:~/results.tgz", local_tgz])
    import tarfile
    with tarfile.open(local_tgz) as t:
        t.extractall(os.path.join(REPO, "analysis", "results"))
    print("results extracted to analysis/results/full_run_diploma")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["apply", "deploy", "run", "status", "collect", "destroy"])
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--profiles", default="lan regional lossy")
    ap.add_argument("--foreground", action="store_true")
    args = ap.parse_args()

    if args.command == "apply":
        run(["terraform", "init", "-input=false"], cwd=INFRA)
        run(["terraform", "apply", "-auto-approve", "-input=false"], cwd=INFRA)
        return
    if args.command == "destroy":
        run(["terraform", "destroy", "-auto-approve", "-input=false"], cwd=INFRA)
        return

    out = tf_output()
    if args.command == "deploy":
        deploy(out)
    elif args.command == "run":
        run_experiment(out, args.reps, args.profiles, background=not args.foreground)
    elif args.command == "status":
        status(out)
    elif args.command == "collect":
        collect(out)


if __name__ == "__main__":
    main()
