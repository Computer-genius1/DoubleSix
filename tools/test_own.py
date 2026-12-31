"""own.py with made-up files: what counts as saved, and that another phone's files and wrong keys are refused. Needs openssl."""
import io, os, plistlib, struct, subprocess, sys, tarfile, tempfile
from Crypto.PublicKey import RSA
sys.dont_write_bytecode = True
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H); import own

U, V = "a" * 40, "b" * 40; PRE = "containers/Data/System/X/Library/"
t = tempfile.mkdtemp(); subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:1024", "-nodes", "-subj", "/CN=t", "-keyout", t + "/k", "-out", t + "/c"], check=True, capture_output=True)
KEY, CRT = open(t + "/k", "rb").read(), open(t + "/c", "rb").read(); OTHER = RSA.generate(1024).export_key("DER", pkcs=1)
REC = plistlib.dumps({"DeviceCertificate": CRT, "AccountToken": b'{\n"UniqueDeviceID" = "%s";\n}' % U.encode()})

def folder(tar=None, plist=None, keys=(), junk=None):
    d = tempfile.mkdtemp()
    if tar is not None:
        with tarfile.open(d + "/modem_1.tar", "w") as a:
            for n, b in tar.items(): i = tarfile.TarInfo(n); i.size = len(b); a.addfile(i, io.BytesIO(b))
    if junk: open(d + "/modem_2.tar", "wb").write(junk)
    if plist is not None: plistlib.dump({"files": {"/private/var/" + n: {"data": b} for n, b in plist.items()}, "keychain": [{"v_Data": k} for k in keys], "problems": []}, open(d + "/ios12.plist", "wb"))
    return d
def run(*a): return subprocess.run([sys.executable, "-B", H + "/own.py", *a], capture_output=True)
def saved(d, u=U): r = run("check", d, u); return r.returncode, [l[26:].strip() for l in r.stdout.decode().splitlines()][:3]

RD = {"mnt3/bbfs/efs1.bin": b"e" * 9, "mnt2/mobile/Library/FairPlay/iTunes_Control/iTunes/IC-Info.sisv": b"p" * 5, "mnt2/" + PRE + "activation_records/activation_record.plist": REC}
d = folder(RD, junk=b"broken"); assert saved(d) == (0, ["saved", "NOT saved", "saved"])   # ramdisk only: no key, so no push; a broken newer tar hides nothing
assert b"not found" in run("check", d, U).stdout
d = folder({**RD, "mnt1/System/Library/Caches/com.apple.factorydata/bbcl-1": b"c"}); assert b"Factory data             saved" in run("check", d, U).stdout   # kept on the Mac only, not in the tar below
a = tarfile.open(fileobj=io.BytesIO(run("files", d, U).stdout)); got = {m.name: (a.extractfile(m).read(), m.uid, m.mode) for m in a}
assert got == {own.PAPERS[0]: (b"p" * 5, 501, 0o664), own.PAPERS[1]: (b"p" * 5, 501, 0o664), own.BBFS + "efs1.bin": (b"e" * 9, 25, 0o600)}
r = run("check", d, V); assert r.returncode and b"another phone" in r.stderr
assert run("files", d, V).stdout == b"" and run("identity", d, V).stdout == b"" == run("identity", d, U).stdout
assert saved(folder({n: b for n, b in RD.items() if "FairPlay" not in n})) == (1, ["NOT saved", "NOT saved", "saved"])   # GPS alone is not enough: Siri would be lost without a word
assert saved(folder({n: b"\0" * 9 for n in RD}))[0] == 1 and saved(folder({})) == (1, ["NOT saved"] * 3)   # unreadable files come as zeros
full = {n.replace("mnt2/", "").replace("mnt3/", "wireless/baseband_data/"): b for n, b in RD.items()}
assert saved(folder(plist=full, keys=[b"junk", OTHER]))[1][1] == "NOT saved"
d = folder(plist=full, keys=[OTHER, KEY]); assert saved(d) == (0, ["saved"] * 3)
o = run("identity", d, U).stdout; n = struct.unpack(">I", o[:4])[0]; assert RSA.import_key(o[4:4 + n]).n == RSA.import_key(o[4 + n:]).n and RSA.import_key(o[4 + n:]).has_private()
# a second install after a restore: the first one's certificate is still there, under another folder name
C2 = tempfile.mkdtemp(); subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:1024", "-nodes", "-subj", "/CN=old", "-keyout", C2 + "/k", "-out", C2 + "/c"], check=True, capture_output=True)
old = lambda u: {**RD, "mnt2/" + PRE.replace("/X/", "/OLD/") + "activation_records/activation_record.plist": plistlib.dumps({"DeviceCertificate": open(C2 + "/c", "rb").read(), "AccountToken": b"%s" % u.encode()})}
o2 = old(U); del o2["mnt2/" + PRE + "activation_records/activation_record.plist"]
d = folder(o2, plist=full, keys=[OTHER, KEY]); assert saved(d) == (0, ["saved"] * 3) and run("identity", d, U).stdout == o
r = run("check", folder(old(V), plist=full, keys=[KEY]), U); assert r.returncode and b"another phone" in r.stderr
print("own tests ok")
