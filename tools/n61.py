#!/usr/bin/env python3
# DoubleSix: iOS 6 for the iPhone 6 (iPhone7,2), based on Skeuse. GPL-2.0-or-later, see LICENSE.
"""Host-side helper of doublesix.sh.
  n61.py fetch URL MEMBER OUT SHA256      one file out of an IPSW on Apple's server (resumes)
  n61.py boot  FW FILES IM4M OUT          the four boot images: Apple's 10.2.1 files plus DoubleSix's patches
  n61.py linen IOS6 STAGE OWNERS          the linen pictures at the iPhone 6's size, stitched from the iPhone 5's
  n61.py manifest URL n61ap 10            where the boot files are in an IPSW
  n61.py read  FILE LABEL                 the file to stdout, and how far it is to stderr
"""
import hashlib, json, os, plistlib, struct, subprocess, sys, tempfile, time, urllib.error, urllib.request, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def rng(url, a, b):
    r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "curl/8", "Range": f"bytes={a}-{b}"}), timeout=60)
    if r.status != 206: raise OSError("the server ignored the byte range")
    return r


def member(url, want):
    """(data offset, compressed size, method, crc32, uncompressed size) of one file in a zip on a server"""
    n = int(urllib.request.urlopen(urllib.request.Request(url, method="HEAD", headers={"User-Agent": "curl/8"}), timeout=60).headers["Content-Length"])
    t = rng(url, n - 65600, n - 1).read(); e = t.rfind(b"PK\5\6"); size, off = struct.unpack_from("<II", t, e + 12)
    c = rng(url, off, off + size - 1).read(); p = 0
    while c[p:p + 4] == b"PK\1\2":
        method, = struct.unpack_from("<H", c, p + 10); crc, cs, us = struct.unpack_from("<III", c, p + 16); nl, xl, cl = struct.unpack_from("<HHH", c, p + 28)
        lo, = struct.unpack_from("<I", c, p + 42)
        if c[p + 46:p + 46 + nl].decode() == want:
            a, b = struct.unpack("<HH", rng(url, lo + 26, lo + 29).read()); return lo + 30 + a + b, cs, method, crc, us
        p += 46 + nl + xl + cl
    sys.exit(f"{want} is not in {url}")


def fetch(url, name, out, digest="-"):
    """Download one IPSW member, resuming the raw bytes; verify the zip CRC-32 (+ size) always, and sha256 if given."""
    if os.path.exists(out) and (digest in ("", "-") or sha(out) == digest): print("have", os.path.basename(out)); return
    start, size, method, crc, usize = member(url, name); part = out + ".part"; tries = 0
    while (have := os.path.getsize(part) if os.path.exists(part) else 0) < size:
        try:
            with rng(url, start + have, start + size - 1) as r, open(part, "ab") as f:
                while b := r.read(1 << 20):
                    f.write(b); have += len(b); tries = 0
                    print(f"\r{os.path.basename(out)}: {have >> 20} of {size >> 20} MB", end="", flush=True)
        except (OSError, urllib.error.URLError) as e:
            tries += 1; print(f"\n{e}; trying again")
            if tries > 9: sys.exit("error: The download keeps failing. Check the internet connection. The next try continues where this one stopped.")
            time.sleep(5)
    print(); z = zlib.decompressobj(-15) if method == 8 else None; got = 0; crc_acc = 0
    with open(part, "rb") as f, open(out + ".new", "wb") as g:
        for b in iter(lambda: f.read(1 << 20), b""):
            d = z.decompress(b) if z else b; g.write(d); got += len(d); crc_acc = zlib.crc32(d, crc_acc)
        if z:
            d = z.flush(); g.write(d); got += len(d); crc_acc = zlib.crc32(d, crc_acc)
    os.remove(part)
    if got != usize or crc_acc != crc:
        os.remove(out + ".new"); sys.exit(f"{name}: download is corrupt (CRC/size). Run the script again; it continues where it stopped.")
    if digest not in ("", "-") and sha(out + ".new") != digest:
        os.remove(out + ".new"); sys.exit(f"{name}: not the expected file (sha256).")
    os.replace(out + ".new", out)


def read(path, label):
    size, have, shown = os.path.getsize(path), 0, -1
    try:
        with open(path, "rb") as f:
            while b := f.read(1 << 18):
                have += len(b); b = memoryview(b)
                while b: b = b[os.write(1, b):]   # a pipe can take less than it is given
                if have >> 20 != shown: shown = have >> 20; print(f"\r{label}: {shown} of {size >> 20} MB", end="", file=sys.stderr, flush=True)
    except BrokenPipeError: sys.exit(1)   # the other side is gone and says why itself
    print(file=sys.stderr)


def panorama(dt):
    """iOS 6 looks for "camera-panorama" in /product, iOS 10 moved it to /product/camera. The Apple Watch entry beside it (also 1) means nothing to iOS 6: it gets the name."""
    old, new = (n.ljust(32, b"\0") + b"\4\0\0\0\1\0\0\0" for n in (b"watch-companion", b"camera-panorama"))
    if dt.count(old) != 1 or new in dt: sys.exit("DeviceTree: not the expected file")
    return dt.replace(old, new)


def boot(fw, files, im4m, out):
    import pyimg4
    from Crypto.Cipher import AES
    from overlay import apply_runs
    os.makedirs(out, exist_ok=True); ticket = pyimg4.IM4M(open(im4m, "rb").read()); rd = lambda p: open(p, "rb").read()
    want = json.load(open(files + "/boot.json"))
    def check(name, d):
        if hashlib.sha256(d).hexdigest() != want[name]["sha256"]: sys.exit(f"{name}: the patched file is not the tested one")
        return d
    def pack(name, im4p):
        i = pyimg4.IMG4(im4p=im4p, im4m=ticket); open(f"{out}/{name}.img4", "wb").write(i.output())
    for c in ("iBSS", "iBEC"):
        d = pyimg4.IM4P(rd(f"{fw}/{c}.im4p")).payload.output().data; k = bytes.fromhex(want[c]["key"])   # the same for every iPhone 6
        d = AES.new(k[16:], AES.MODE_CBC, k[:16]).decrypt(d)
        pack(c, pyimg4.IM4P(fourcc=c.lower(), description="Unknown", payload=check(c, apply_runs(d, rd(f"{files}/{c}.delta")))))
    d = pyimg4.IM4P(rd(fw + "/DeviceTree.im4p")); pack("DeviceTree", pyimg4.IM4P(fourcc="rdtr", description=d.description, payload=panorama(d.payload.output().data)))
    k = pyimg4.IM4P(rd(fw + "/kernelcache.im4p")); extra = k.payload.extra; k.payload.decompress(); stock = k.payload.output().data[:want["kernel"]["size"]]
    p = pyimg4.IM4PData(check("kernel", apply_runs(stock, rd(files + "/kernel.delta"))), extra=extra); p.compress(pyimg4.Compression.LZSS)
    pack("kernelcache", pyimg4.IM4P(fourcc="rkrn", description=k.description, payload=p))
    print("boot files ready")


def linen(ios6, stage, owners):
    """Two overlapping copies of Apple's own picture, moved apart and joined where their threads differ least (40 pixel fade). Nothing is generated."""
    import numpy as np
    from PIL import Image
    g = np.exp(-.5 * (np.arange(-48, 49) / 12) ** 2); g /= g.sum(); smooth = lambda v: np.convolve(np.pad(v, 48, mode="edge"), g, "valid")
    def join(x, n):
        H, N, _ = x.shape; d = n - N; m = N - d
        if d == 0: return x
        p = smooth(x[..., :3].mean((0, 2))); assert p.min() > 1
        y = x.copy(); y[..., :3] /= p[None, :, None]; scale = np.array([p.mean()] * 3 + [1])
        lo, hi = n // 2 - m // 4, n // 2 + m // 4; s = np.arange(lo, hi); assert d <= lo and hi <= N
        c = (((y[:, s] - y[:, s - d]) * scale) ** 2).sum(-1); acc = c.copy()
        for r in range(1, H): q = np.pad(acc[r - 1], 1, constant_values=np.inf); acc[r] += np.minimum(np.minimum(q[:-2], q[1:-1]), q[2:])
        j = int(acc[-1].argmin()); o = np.empty((H, n, 4)); X = np.arange(n); L, Rt = y[:, X.clip(0, N - 1)], y[:, (X - d).clip(0, N - 1)]
        for r in range(H - 1, -1, -1):
            w = ((X - lo - j) / 40 + .5).clip(0, 1)[:, None]; w[X < d] = 0; w[X >= N] = 1
            o[r] = L[r] * (1 - w) + Rt[r] * w
            if r: k = max(j - 1, 0); j = k + int(acc[r - 1, k:j + 2].argmin())
        o[..., :3] *= np.interp(np.linspace(0, N - 1, n), np.arange(N), p)[None, :, None]; return o
    own = json.load(open(owners)); tmp = tempfile.mkdtemp()
    U, S = "System/Library/SpringBoardPlugins/Assistant.uibundle", "System/Library/CoreServices/SpringBoard.app"
    def one(d, src, names, w, h):
        png = f"{tmp}/x.png"   # sips turns Apple's iPhone PNG into a normal one
        subprocess.run(["sips", "-s", "format", "png", f"{ios6}/{d}/{src}.png", "--out", png], check=True, stdout=subprocess.DEVNULL)
        x = np.asarray(Image.open(png).convert("RGBA"), float); o = join(join(x, w).transpose(1, 0, 2), h).transpose(1, 0, 2).round().clip(0, 255).astype("uint8")
        e = np.abs(o.reshape(-1, 4).mean(0) - x.reshape(-1, 4).mean(0)).max(); t = abs(np.diff(o[..., :3].mean(2), axis=1).std() - np.diff(x[..., :3].mean(2), axis=1).std())
        assert o.shape == (h, w, 4) and e < 6 and t < .5, (src, o.shape, e, t)
        im = Image.fromarray(o); im = im if o[..., 3].min() < 255 else im.convert("RGB")
        for n in names:
            p = f"{d}/{n}.png"
            if os.path.lexists(f"{stage}/{p}"): os.remove(f"{stage}/{p}")   # may be a link to the iPhone 5's picture
            im.save(f"{stage}/{p}"); own[p] = [0, 0, 0o644, 0o100000]
    for src, new, w, h in (("AssistantLinen_2only_-568h@2x~iphone", "AssistantLinen_2only_", 750, 1334), ("AssistantMagicPocket_2only_@2x~iphone", "AssistantMagicPocket_2only_", 750, 250),
                           ("AssistantMagicPocketMask@2x", "AssistantMagicPocketMask", 750, 250), ("Status-Linen@2x~iphone", "Status-Linen", 750, 40),
                           ("AssistantGuideBG_2only_@2x~iphone", "AssistantGuideBG_2only_", 750, 100), ("AssistantGuideStatusbarCut@2x~iphone", "AssistantGuideStatusbarCut", 750, 2)):
        one(U, src, [new + "-667h@2x~iphone"], w, h)
    one(S, "BulletinListLinen-568h@2x", [f"BulletinListLinen-667h-375w@2x{t}" for t in ("", "~iphone")], 1334, 1334)
    one(S, "FolderSwitcherBG-568h@2x~iphone", [f"FolderSwitcherBG-667h-375w@2x{t}" for t in ("", "~iphone")], 750, 834)
    json.dump(own, open(owners, "w")); print("linen pictures ready")


def manifest(url, devclass, ios):
    """Print the BuildManifest paths of the boot components for one device class (e.g. n61ap)."""
    off, size, method, _crc, _us = member(url, "BuildManifest.plist")
    d = rng(url, off, off + size - 1).read()
    d = zlib.decompress(d, -15) if method == 8 else d
    bm = plistlib.loads(d)
    idn = [x for x in bm["BuildIdentities"] if x["Info"]["DeviceClass"].lower() == devclass and x["Info"].get("RestoreBehavior") == "Erase"]
    m = (idn or bm["BuildIdentities"])[0]["Manifest"]
    out = {}
    for k in ("iBSS", "iBEC", "DeviceTree", "KernelCache", "OS") if ios == "10" else ("OS",):
        if k in m: out[k] = m[k]["Info"]["Path"]
    print(json.dumps(out))


if __name__ == "__main__":
    c = {"fetch": fetch, "boot": boot, "linen": linen, "manifest": manifest, "read": read}.get(sys.argv[1] if len(sys.argv) > 1 else "")
    if not c: sys.exit(__doc__)
    c(*sys.argv[2:])
