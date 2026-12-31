#!/usr/bin/env python3
# DoubleSix: iOS 6 for the iPhone 6 (iPhone7,2), based on Skeuse. GPL-2.0-or-later, see LICENSE.
"""This phone's own Apple files, saved before the erase (DIR). They stay on this Mac and that phone; no private value is printed.
  own.py check DIR UDID              what was saved; fails without the modem's files or if they are another phone's
  own.py files DIR UDID              tar for the phone's /private/var: FairPlay papers + the modem's files, to stdout
  own.py identity DIR UDID           certificate + key for putid, to stdout
  own.py modem DIR FWDIR ECID [NONCE]  Apple's signature for this modem (asks Apple's server), then the modem's files in DIR/Mav10
"""
import base64, glob, hashlib, io, os, plistlib, re, ssl, struct, subprocess, sys, tarfile, time, urllib.request, uuid, zipfile
from Crypto.PublicKey import RSA

PAPERS = ("mobile/Library/FairPlay/iTunes_Control/iTunes/IC-Info.sisv", "mobile/Media/iTunes_Control/iTunes/IC-Info.sidv")
BBFS = "wireless/baseband_data/bbfs/"


def load(d):
    """({path below /private/var: bytes}, [saved keychain data]); files that are empty or all zeros count as missing"""
    files, keys = {}, []
    for t in sorted(glob.glob(d + "/modem_*.tar")):
        try:
            with tarfile.open(t) as a:
                for m in a:
                    if m.isreg(): files[re.sub(r"^mnt[3-7]/", "wireless/baseband_data/", re.sub(r"^mnt2/", "", m.name))] = a.extractfile(m).read()
        except (tarfile.TarError, EOFError): pass   # a broken newer copy does not hide an older good one
    if os.path.exists(d + "/ios12.plist"):
        p = plistlib.load(open(d + "/ios12.plist", "rb"))
        files.update({n[len("/private/var/"):]: f["data"] for n, f in p["files"].items()}); keys = [k["v_Data"] for k in p["keychain"] if "v_Data" in k]
    return {n: b for n, b in files.items() if any(b)}, keys


def records(files):
    """one for each install: every restore makes a new one, in a folder with a new name"""
    return [plistlib.loads(b) for n, b in files.items() if n.endswith("/activation_record.plist")]


def papers(files):
    return next((files[n] for n in files if n.endswith(("/IC-Info.sisv", "/IC-Info.sidv"))), None)


def identity(files, keys):
    """(certificate DER, key) if the key belongs to Apple's certificate"""
    for c in filter(None, (r.get("DeviceCertificate") for r in records(files))):
        der = base64.b64decode(b"".join(c.split(b"-----")[2].split())) if c.lstrip().startswith(b"-----") else c; n = RSA.import_key(der).n
        for k in keys:
            try: k = RSA.import_key(k)
            except (ValueError, IndexError, TypeError): continue
            if k.has_private() and k.n == n: return der, k


def mine(d, udid):
    files, keys = load(d)
    if any(udid.encode() not in r.get("AccountToken", udid.encode()) for r in records(files)): sys.exit("These files belong to another phone. Nothing was changed.")
    return files, keys


def check(d, udid):
    files, keys = mine(d, udid); modem = any(n.startswith("wireless/baseband_data/") for n in files)
    for what, ok in (("Siri (FairPlay papers)", papers(files)), ("Push (activation key)", identity(files, keys)), ("GPS (modem files)", modem)): print(f"  {what:24} {'saved' if ok else 'NOT saved'}")
    print(f"  {'Factory data':24} {'saved' if any('/com.apple.factorydata/' in n for n in files) else 'not found (nothing uses it yet)'}")
    sys.exit(not (modem and papers(files)))   # push is not asked for here: only a jailbroken iOS 12 gives its key


def files_(d, udid):
    files, _ = mine(d, udid); p = papers(files); out = {n: (p, 501, 0o664) for n in PAPERS} if p else {}
    out.update({n: (b, 25, 0o600) for n, b in files.items() if re.fullmatch(re.escape(BBFS) + r"[\w.]+", n)})
    if not out: sys.exit("nothing saved for this phone")
    with tarfile.open(fileobj=sys.stdout.buffer, mode="w|") as t:
        for n, (b, u, m) in out.items():
            i = tarfile.TarInfo(n); i.size, i.uid, i.gid, i.mode, i.mtime = len(b), u, u, m, int(time.time()); t.addfile(i, io.BytesIO(b))


def identity_(d, udid):
    i = identity(*mine(d, udid))
    if not i: sys.exit("no activation key saved for this phone")
    sys.stdout.buffer.write(struct.pack(">I", len(i[0])) + i[0] + i[1].export_key("DER", pkcs=1))


def modem_ids(b):
    """(serial, hardware id, certificate number) from what the modem says about itself; it sends numbers last byte first"""
    n = struct.unpack_from("<I", b, 4)[0]; p = 8 + n; m = struct.unpack_from("<I", b, p + 4)[0]; hw = b[p + 8:p + 16]
    assert n == 4 and any(b[8:12]) and struct.unpack_from("<I", hw, 4)[0] == 0x7F50E1, "unexpected modem"
    return b[8:12][::-1], hw[::-1], struct.unpack_from(">I", b, p + 8 + m + 8)[0]


def tss(manifest, ecid, ids, nonce=None):
    """What a normal restore asks Apple. Leaves the Mac: ECID, modem serial (+ its one-time code), public firmware digests."""
    B = next(x for x in plistlib.load(open(manifest, "rb"))["BuildIdentities"] if x["Info"]["DeviceClass"] == "n61ap" and x["Info"]["RestoreBehavior"] == "Update")
    r = {"@HostPlatformInfo": "mac", "@VersionInfo": "libauthinstall-850.0.2", "@UUID": str(uuid.uuid4()).upper(), "@BBTicket": True, "ApECID": int(ecid), "UniqueBuildID": B["UniqueBuildID"],
         "ApChipID": 0x7000, "ApBoardID": 6, "ApSecurityDomain": 1, "BbChipID": 0x7F50E1, "BbGoldCertId": ids[2], "BbSNUM": ids[0],
         "BasebandFirmware": {k: v for k, v in B["Manifest"]["BasebandFirmware"].items() if k != "Info"}}
    r.update({k: B[k] for k in ("BbProvisioningManifestKeyHash", "BbActivationManifestKeyHash", "BbFDRSecurityKeyHash", "BbCalibrationManifestKeyHash", "BbFactoryActivationManifestKeyHash", "BbSkeyId") if k in B})
    if nonce: r["BbNonce"] = nonce
    roots = subprocess.run(["security", "find-certificate", "-a", "-c", "Apple Root CA", "-p", "/System/Library/Keychains/SystemRootCertificates.keychain"], capture_output=True, text=True, check=True).stdout
    q = urllib.request.Request("https://gs.apple.com/TSS/controller?action=2", data=plistlib.dumps(r), headers={"User-Agent": "InetURL/1.0", "Content-Type": 'text/xml; charset="utf-8"', "Cache-Control": "no-cache"})
    h, _, x = urllib.request.urlopen(q, timeout=40, context=ssl.create_default_context(cadata=roots)).read().partition(b"&REQUEST_STRING=")
    if not x: sys.exit("Apple did not sign it: " + h.decode()[:200])
    return plistlib.loads(x)


def signed_for(d, hw):
    """the modem's own start-up check: a hash keyed with its hardware id, inside Apple's signature"""
    w = struct.unpack_from("<20I", d); e = w[5] + w[8]; H = lambda x: hashlib.sha256(x).digest(); c = bytes(d[e + w[10]:]); c = c[:4 + int.from_bytes(c[2:4], "big")]
    return pow(int.from_bytes(d[e:e + w[10]], "big"), 65537, RSA.import_key(c).n).to_bytes(256, "big")[-32:] == H(bytes(x ^ 0x5C for x in hw) + H(b"\x36" * 8 + H(bytes(d[:e]))))


def modem(d, fw, ecid, nonce=None):
    ids = modem_ids(open(d + "/bb_ids.bin", "rb").read())
    if nonce:   # the modem's question: 12 bytes, its one-time code, its serial
        q = open(nonce, "rb").read(); nonce = q[12:32]; assert len(q) == 72 and any(nonce) and q[32:36] == ids[0][::-1], "no usable question from the modem"
    t = tss(fw + "/ios12_BuildManifest.plist", ecid, ids, nonce); o = d + "/Mav10"; os.makedirs(o, exist_ok=True); z = zipfile.ZipFile(fw + "/ios12_modem.bbfw")
    for n in z.namelist():
        if not re.fullmatch(r"\w+\.mbn", n): continue
        b = bytearray(z.read(n)); k = {"sbl1.mbn": "SBL1", "restoresbl1.mbn": "RestoreSBL1"}.get(n)
        if k:   # Apple's signature replaces the last part, right after what it signs
            g = t["BasebandFirmware"][k + "-Blob"]; _, l = struct.unpack_from("<II", t["BasebandFirmware"][k + "-PartialDigest"]); assert l + len(g) == len(b), n
            b[l:] = g; assert signed_for(b, ids[1]), n + ": the signature is not for this modem"
        open(f"{o}/{n}", "wb").write(b)
    open(o + "/bbticket.der", "wb").write(t["BBTicket"]); print("Apple signed the modem software for this phone")


if __name__ == "__main__":
    os.umask(0o077); c = {"check": check, "files": files_, "identity": identity_, "modem": modem}.get(sys.argv[1] if len(sys.argv) > 1 else "")
    if not c: sys.exit(__doc__)
    c(*sys.argv[2:])
