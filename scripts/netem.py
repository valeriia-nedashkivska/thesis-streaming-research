import subprocess
import sys

PROFILES = {
    "lan": {"delay_ms": 0, "jitter_ms": 0, "loss_pct": 0.0},
    "regional": {"delay_ms": 20, "jitter_ms": 5, "loss_pct": 0.1},
    "lossy": {"delay_ms": 40, "jitter_ms": 10, "loss_pct": 1.0},
}


def tc_commands(iface: str, profile: str):
    p = PROFILES[profile]
    clear = ["sudo", "tc", "qdisc", "del", "dev", iface, "root"]
    if profile == "lan" or (p["delay_ms"] == 0 and p["jitter_ms"] == 0 and p["loss_pct"] == 0):
        return [clear]
    netem = ["sudo", "tc", "qdisc", "add", "dev", iface, "root", "netem"]
    if p["delay_ms"] > 0:
        netem += ["delay", f"{p['delay_ms']}ms"]
        if p["jitter_ms"] > 0:
            netem += [f"{p['jitter_ms']}ms", "distribution", "normal"]
    if p["loss_pct"] > 0:
        netem += ["loss", f"{p['loss_pct']}%"]
    return [clear, netem]


def apply_profile(iface: str, profile: str) -> None:
    for cmd in tc_commands(iface, profile):
        subprocess.run(cmd, check=False)


def clear(iface: str) -> None:
    subprocess.run(["sudo", "tc", "qdisc", "del", "dev", iface, "root"], check=False)


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "show"
    iface = sys.argv[2] if len(sys.argv) > 2 else "ens5"
    if action == "apply":
        apply_profile(iface, sys.argv[3])
    elif action == "clear":
        clear(iface)
    else:
        for name in PROFILES:
            print(name, PROFILES[name])
            for cmd in tc_commands(iface, name):
                print("   ", " ".join(cmd))
