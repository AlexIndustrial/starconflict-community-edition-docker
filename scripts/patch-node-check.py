#!/usr/bin/env python3
"""Skip Hub's \"my node\" self-check in Hub.exe.

Hub matches its cloud node via gethostbyname(gethostname()). Under Wine
this resolver ignores /etc/hosts and Docker extra_hosts, so on a host that
doesn't own SERVER_HOST the Hub logs

    there is no my node in xml
    Failed to m_hub.Init()

and restarts forever (every ~10 s).

Fix: the lookup routine (VA 0x417f20 in Hub.exe 1.99.0.167293) is replaced
with \"mov al,1; ret\", so the check always reports success. The node entry
in cloud.xml is still used (address + port), only the local-interface match
is skipped. Single strict match, idempotent. Same fix family as
patch-addr-assert.py / patch-security-check.py / patch-ssh-check.py.
"""
import os
import sys


# Hub.exe 1.99.0.167293, .text VA 0x417f20: sub esp,0x50 / push esi /
# push 0x7f000001 / mov esi,ecx / call [getaddrinfo-family]
LOOKUP_PATTERN = bytes([
    0x83, 0xEC, 0x50,                # sub esp, 0x50
    0x56,                            # push esi
    0x68, 0x01, 0x00, 0x00, 0x7f,    # push 0x7f000001
    0x8B, 0xF1,                      # mov esi, ecx
    0xFF, 0x15, 0x00, 0x13, 0x4F, 0x00,  # call dword ptr [0x4f1300]
])
LOOKUP_PATCHED = bytes([
    0xB0, 0x01,                      # mov al, 1   (lookup succeeded)
    0xC3,                            # ret
    0x90, 0x90, 0x90, 0x90, 0x90,    # NOP padding (dead code, never reached)
    0x90, 0x90, 0x90, 0x90, 0x90,
    0x90,
])

PAIRS = [
    ("node-lookup", LOOKUP_PATTERN, LOOKUP_PATCHED),
]


def patch_file(path: str) -> str:
    with open(path, "rb") as f:
        data = bytearray(f.read())
    states = [(n, (p in data), (q in data)) for n, p, q in PAIRS]
    if all(d for _, _, d in states):
        return "already-patched"
    if not all(c for _, c, _ in states):
        done = sorted(n for n, _, d in states if d)
        if done:
            return "PARTIAL(" + ",".join(done) + ")"
        return "no-pattern"
    bad = [(n, data.count(p)) for n, p, _ in PAIRS if data.count(p) != 1]
    if bad:
        return "COUNT(" + ",".join(f"{n}:{c}" for n, c in bad) + ")"
    for _, p, q in PAIRS:
        data[:] = data.replace(p, q)
    with open(path, "wb") as f:
        f.write(data)
    return "patched"


def main() -> int:
    cloud_dir = sys.argv[1] if len(sys.argv) > 1 else "cloud"
    path = os.path.join(cloud_dir, "Hub.exe")
    if not os.path.isfile(path):
        print(f"no {path}", file=sys.stderr)
        return 1
    try:
        res = patch_file(path)
    except OSError as e:
        res = f"ERROR: {e}"
    print(f"Hub.exe {res}")
    return 1 if res.startswith(("UNEXPECTED", "ERROR", "PARTIAL", "no-pattern", "COUNT")) else 0


if __name__ == "__main__":
    sys.exit(main())
