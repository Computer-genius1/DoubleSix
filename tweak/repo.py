#!/usr/bin/env python3
"""Puts the package made by build.sh into the Cydia repo in ../repo: static files that GitHub Pages serves at the address in doublesix.list.
New version: raise Version in control, run build.sh, write the news in ../repo/depiction (both pages), run this, then push. Older .debs stay: phones may still have the old list."""
import bz2, gzip, hashlib, os, re, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "..", "repo"); DEBS = os.path.join(OUT, "debs")
version = re.search(r"^Version: (\S+)$", open(os.path.join(HERE, "control"), encoding="utf-8").read(), re.M).group(1)
deb = f"com.doublesix.appsize_{version}_iphoneos-arm.deb"; new = os.path.join(HERE, "out", deb)
if not os.path.exists(new): sys.exit(f"out/{deb} is missing: run build.sh")
pages = {n: open(os.path.join(OUT, "depiction", n), encoding="utf-8").read() for n in ("index.html", "changelog.html")}
for n, want in (("index.html", f"What's new in {version}<"), ("changelog.html", f"<label>{version}<")):
    if want not in pages[n]: sys.exit(f"repo/depiction/{n} has nothing about {version} yet")
# Cydia keeps pages it has seen: a new address whenever they change makes it load them again
tag = hashlib.sha1((re.sub(r"changelog\.html\?\w+", "changelog.html", pages["index.html"]) + pages["changelog.html"]).encode()).hexdigest()[:8]
site = open(os.path.join(HERE, "doublesix.list"), encoding="utf-8").read().split()[1]
os.makedirs(DEBS, exist_ok=True); shutil.copyfile(new, os.path.join(DEBS, deb))


def read(p):
    with open(p, "rb") as f: return f.read()


def write(n, b):
    with open(os.path.join(OUT, n), "wb") as f: f.write(b)


write("depiction/index.html", re.sub(r"changelog\.html(\?\w+)?", f"changelog.html?{tag}", pages["index.html"]).encode())
index = []
for n in sorted(os.listdir(DEBS)):
    if not n.endswith(".deb"): continue
    p = os.path.join(DEBS, n); b = read(p); fields = subprocess.check_output(["dpkg-deb", "-f", p], text=True).strip()
    page = f"\nDepiction: {site}depiction/index.html?{tag}" if n.startswith("com.doublesix.") else ""   # the pages are about DoubleSix only
    index.append(f"{fields}{page}\nFilename: ./debs/{n}\nSize: {len(b)}\nMD5sum: {hashlib.md5(b).hexdigest()}\nSHA1: {hashlib.sha1(b).hexdigest()}\nSHA256: {hashlib.sha256(b).hexdigest()}\n")
packages = "\n".join(index).encode()
files = {"Packages": packages, "Packages.gz": gzip.compress(packages, 9, mtime=0), "Packages.bz2": bz2.compress(packages)}
for n, b in files.items(): write(n, b)
sums = "".join(f"{k}:\n" + "".join(f" {hashlib.new(h, b).hexdigest()} {len(b)} {n}\n" for n, b in files.items()) for k, h in (("MD5Sum", "md5"), ("SHA256", "sha256")))
write("Release", f"Origin: DoubleSix\nLabel: DoubleSix\nSuite: stable\nVersion: 1.0\nCodename: ios\nArchitectures: iphoneos-arm\nComponents: main\nDescription: Updates for DoubleSix, iOS 6 on the iPhone 6\n{sums}".encode())
print(f"repo/ has DoubleSix {version}: push it to publish")
