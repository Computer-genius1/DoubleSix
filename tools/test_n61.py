#!/usr/bin/env python3
# DoubleSix. GPL-2.0-or-later, see LICENSE.
"""Self-test of n61.py's downloads: no network, the servers are faked in memory. Run: python3 tools/test_n61.py"""
import contextlib, io, json, os, plistlib, re, subprocess, sys, tempfile, types, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import n61

site = {}


def urlopen(r, timeout=0):
    d = site[r.full_url]; h = r.get_header("Range")
    a, b = map(int, re.findall(r"\d+", h)) if h else (0, len(d) - 1)
    f = io.BytesIO(b"" if r.get_method() == "HEAD" else d[a:b + 1]); f.status = 206 if h else 200; f.headers = {"Content-Length": str(len(d))}
    return f


n61.urllib.request.urlopen = urlopen
with tempfile.TemporaryDirectory() as t:
    # an IPSW: where the boot files are, then one of them
    names = {"iBSS": "a", "iBEC": "b", "DeviceTree": "c", "KernelCache": "d", "OS": "e"}
    ident = lambda c, x: {"Info": {"DeviceClass": c, "RestoreBehavior": "Erase"}, "Manifest": {k: {"Info": {"Path": x + v}} for k, v in names.items()}}
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as f:
        f.writestr("BuildManifest.plist", plistlib.dumps({"BuildIdentities": [ident("n56ap", "plus/"), ident("n61ap", "six/")]})); f.writestr("six/c", b"tree" * 50000); f.writestr("pad", os.urandom(70000))
    site["http://x/i"] = z.getvalue(); o = io.StringIO()
    with contextlib.redirect_stdout(o): n61.manifest("http://x/i", "n61ap", "10")
    assert json.loads(o.getvalue()) == {k: "six/" + v for k, v in names.items()}
    n61.fetch("http://x/i", "six/c", t + "/c"); assert open(t + "/c", "rb").read() == b"tree" * 50000
    site.clear(); n61.fetch("http://x/i", "six/c", t + "/c")          # already there: no download
    # a file on its way to the phone: every byte arrives, the count ends at the total, and a broken connection is an error
    big = os.urandom(5 << 20); open(t + "/r", "wb").write(big); cmd = [sys.executable, "-I", n61.__file__, "read", t + "/r", "Writing"]
    r = subprocess.run(cmd, capture_output=True); assert r.returncode == 0 and r.stdout == big and r.stderr.endswith(b"\rWriting: 5 of 5 MB\n")
    assert subprocess.run(["bash", "-c", 'set -o pipefail; "$@" 2>/dev/null | head -c 9 >/dev/null', "x", *cmd]).returncode == 1
# the hardware description: one entry renamed in place, anything unexpected stops the build
entry = lambda n, v=1: n.ljust(32, b"\0") + bytes([4, 0, 0, 0, v, 0, 0, 0]); tree = b"head" + entry(b"watch-companion") + b"tail"
assert n61.panorama(tree) == b"head" + entry(b"camera-panorama") + b"tail"
for bad in (b"none", tree * 2, b"head" + entry(b"watch-companion", 0)):
    try: n61.panorama(bad)
    except SystemExit: continue
    raise AssertionError("accepted a wrong file")
print("n61 tests ok")
