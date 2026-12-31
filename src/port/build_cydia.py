"""n61: run the 6S's own tools/build_jb_bootstrap.py unmodified on in/debs, against file lists read from the phone.
usage: python3 -B build.py <Skeuse/tools> <out>"""
import os, sys
sys.path.insert(0, sys.argv[1])
import build_jb_bootstrap as j
here = os.path.dirname(os.path.abspath(__file__))
def names(f): return {l.rstrip("\n").removeprefix("./") for l in open(os.path.join(here, "in", f))}
dirs, files = names("phone_dirs.txt"), names("phone_files.txt")
assert "usr/lib" in dirs and "usr/lib/dyld" in files, "phone file lists are broken"
j.DEBS, j.ST, j.OUT = os.path.join(here, "in/debs"), "/PHONE", sys.argv[2]
isdir, lexists, mkfile = os.path.isdir, os.path.lexists, j.mkfile
def rel(p): return p[7:] if p.startswith("/PHONE/") else None
j.os.path.isdir = lambda p: isdir(p) if rel(p) is None else rel(p) in dirs or rel(p) in files   # files: links to directories
j.os.path.lexists = lambda p: lexists(p) if rel(p) is None else rel(p) in dirs or rel(p) in files
def mk(t, name, data, *a, **k):
    if name.endswith("MobileWiFi.debug.plist"): return
    mkfile(t, name, data.replace(b"/usr/lib/libSkeuSECompat.dylib", b"/usr/lib/skeuse_tweaks.dylib"), *a, **k)
j.mkfile = mk
j.main()
