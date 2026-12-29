"""Find the sq binary to test: SQ_BIN if set, or else the pinned release, downloaded and verified."""
import hashlib
import io
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import requests

from .config import ROOT, repo_path, setting
from .progress import log

RELEASES = "https://github.com/neilotoole/sq/releases/download"
OS_NAMES = {"Darwin": "macos", "Linux": "linux"}
ARCH_NAMES = {"x86_64": "amd64", "amd64": "amd64", "arm64": "arm64", "aarch64": "arm64"}


def asset_name(version, system, machine):
    if system not in OS_NAMES or machine not in ARCH_NAMES:
        sys.exit("ERROR: no sq release for %s %s here. Set SQ_BIN." % (system, machine))
    return "sq-%s-%s-%s.tar.gz" % (version, OS_NAMES[system], ARCH_NAMES[machine])


def expected_sha256(checksums, asset):
    for line in checksums.splitlines():
        digest, _, name = line.strip().partition("  ")
        if name == asset:
            return digest
    sys.exit("ERROR: the release's checksums.txt doesn't list %s" % asset)


def get(url):
    r = requests.get(url, timeout=(15, 120))
    if r.status_code != 200:
        sys.exit("ERROR: HTTP %d from %s" % (r.status_code, url))
    return r.content


def download(version, allowed=True):
    dest = ROOT / "bin" / ("sq-" + version)
    if dest.exists():
        return dest
    if not allowed:
        sys.exit("ERROR: sq v%s hasn't been downloaded. Run: make deps" % version)
    asset = asset_name(version, platform.system(), platform.machine())
    base = "%s/v%s/" % (RELEASES, version)
    want = expected_sha256(get(base + "checksums.txt").decode(), asset)
    log("Downloading %s%s" % (base, asset))
    blob = get(base + asset)
    got = hashlib.sha256(blob).hexdigest()
    if got != want:
        sys.exit("ERROR: %s has sha256 %s, but the release says %s" % (asset, got, want))
    dest.parent.mkdir(exist_ok=True)
    # In a directory of its own, because another run may be downloading it too.
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=dest.name + ".") as tmp:
        part = Path(tmp) / "sq"
        with tarfile.open(fileobj=io.BytesIO(blob)) as tar, open(part, "wb") as fh:
            shutil.copyfileobj(tar.extractfile("sq"), fh)
        part.chmod(0o755)
        part.replace(dest)
    log("Checksum OK: %s" % dest)
    return dest


def locate(may_download=True):
    if setting("SQ_BIN"):
        path = repo_path(setting("SQ_BIN"))
        if not (path.is_file() and os.access(path, os.X_OK)):
            sys.exit("ERROR: SQ_BIN isn't an executable file: %s" % path)
        return path
    return download(setting("SQ_VERSION").removeprefix("v"), may_download)


def version_of(sq_bin):
    p = subprocess.run([str(sq_bin), "version"], capture_output=True, text=True)
    if p.returncode != 0:
        sys.exit("ERROR: `%s version` failed: %s" % (sq_bin, p.stderr.strip()))
    return p.stdout.split()[-1]
