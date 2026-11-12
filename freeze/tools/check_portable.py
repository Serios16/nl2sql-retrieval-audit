"""
freeze/tools/check_portable.py — prove freeze/expected.json carries nothing machine-specific.

    python3 freeze/tools/check_portable.py [file ...]     scan; exit 1 on any hit
    python3 freeze/tools/check_portable.py --self-test    planted violations must be caught,
                                                          benign look-alikes must not be

A hit is any of:
  * an absolute path (POSIX, rooted at any directory) or a Windows drive path
  * the current user name, every local login account (uid 1000-65533 in /etc/passwd), the
    home directory, the host name and fully-qualified host name
  * the contents of /etc/machine-id and /var/lib/dbus/machine-id
  * git's configured user.name and user.email, and anything shaped like an email address
  * anything shaped like an IPv4 or MAC address

The identifiers are READ AT RUN TIME from the machine doing the check and never written into
this file, so the checker itself publishes none of them. Default target: freeze/expected.json.
"""
import getpass
import os
import re
import socket
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _identifiers():
    ids = {getpass.getuser(), os.path.expanduser("~"), socket.gethostname(), socket.getfqdn()}
    try:
        for line in open("/etc/passwd"):
            f = line.split(":")
            if len(f) > 2 and f[2].isdigit() and 1000 <= int(f[2]) < 65534:
                ids.add(f[0])
    except OSError:
        pass
    for p in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        try:
            ids.add(open(p).read().strip())
        except OSError:
            pass
    for key in ("user.name", "user.email"):
        v = subprocess.run(["git", "-C", ROOT, "config", key], capture_output=True, text=True).stdout
        ids.add(v.strip())
    return sorted(i for i in ids if i and len(i) >= 3)


def _kinded():
    """(kind, pattern). A hit is reported by KIND only, never by the text it matched, so a
    scan of a planted copy cannot itself publish the identifier it caught."""
    pats = [
        ("absolute-path", re.compile(r"(?<![\w.~/-])/(?:[\w.-]+/)+[\w.-]*")),
        ("absolute-path", re.compile(r"(?<![\w.~/-])/(?:home|root|tmp|Users|usr|var|etc|opt|mnt|"
                                     r"srv|proc|private|Volumes|nix|data|run)\b")),
        ("windows-path", re.compile(r"\b[A-Za-z]:\\")),
        ("email", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
        ("ipv4", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
        ("mac", re.compile(r"\b(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}\b")),
    ]
    for ident in _identifiers():
        pats.append(("machine-identifier",
                     re.compile(r"(?<![\w-])" + re.escape(ident) + r"(?![\w-])", re.I)))
    return pats


def leak_patterns():
    return [p for _, p in _kinded()]


def scan(text):
    hits = []
    pats = _kinded()
    for n, line in enumerate(text.splitlines(), 1):
        for kind, p in pats:
            if p.search(line):
                hits.append((n, kind))
    return hits


def self_test():
    """Every planted violation must be caught and every benign look-alike must pass."""
    planted = {
        "absolute repo path": ROOT + "/eval/stage5/manifests/C0R.json",
        "bare /tmp": "written to /tmp",
        "user name": f"run by {getpass.getuser()}",
        "host name": f"host {socket.gethostname()}",
        "home dir": os.path.expanduser("~"),
        "windows path": r"C:\Users\x",
        "email": "someone@example.org",
        "ipv4": "10.0.0.12",
        "mac": "aa:bb:cc:dd:ee:ff",
    }
    try:
        planted["machine-id"] = open("/etc/machine-id").read().strip()
    except OSError:
        pass
    benign = ["97/190 = 51.1%", "C0 0 / C1 53 / C2 20", "eval/runs/stage4/C0_raw.jsonl",
              "avg pass/5", "duckdb 1.5.5", "[-27.4, -8.6]", "1.2-30x", "n/a", "~/wine-notes/",
              "f8f97ef80d95314acbe461458bece08c", "2026-07-24", "gemini-3.5-flash-lite"]
    bad = 0
    for label, s in planted.items():
        caught = bool(scan(s))
        print(f"  planted {label:20} {'CAUGHT' if caught else 'MISSED'}")
        bad += not caught
    for s in benign:
        clean = not scan(s)
        print(f"  benign  {s:34} {'passes' if clean else 'FLAGGED'}")
        bad += not clean
    print(f"\nSELF-TEST {'PASS' if bad == 0 else f'FAIL ({bad})'}")
    return 1 if bad else 0


def main():
    if sys.argv[1:] == ["--self-test"]:
        sys.exit(self_test())
    targets = sys.argv[1:] or [os.path.join(ROOT, "freeze", "expected.json")]
    total = 0
    for t in targets:
        hits = scan(open(t, encoding="utf-8").read())
        total += len(hits)
        print(f"{os.path.relpath(t, ROOT)}: {len(hits)} hit(s)")
        for n, kind in hits[:50]:
            print(f"  line {n}: {kind}")
    print(f"\nPORTABLE {'YES' if total == 0 else 'NO'} ({total} hit(s))")
    sys.exit(1 if total else 0)


if __name__ == "__main__":
    main()
