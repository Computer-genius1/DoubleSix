"""usb.py against a made-up usbmuxd with a slow phone: everything arrives both ways, and a wrong or missing phone is an error.
test_usb.py [SECONDS]: how long the phone stops reading (iproxy lost data after 10)"""
import os, plistlib, random, socket, struct, subprocess, sys, tempfile, threading, time
H = os.path.dirname(os.path.abspath(__file__)); PAUSE = float(sys.argv[1]) if len(sys.argv) > 1 else 0.5
DATA = random.Random(1).randbytes(12 << 20); path = tempfile.mkdtemp(dir="/tmp") + "/m"; srv = socket.socket(socket.AF_UNIX); srv.bind(path); srv.listen(9)
devices, got = [], {}
def device(n, product, kind="USB"): return {"DeviceID": n, "Properties": {"DeviceID": n, "ProductID": product, "ConnectionType": kind}}
def serve(c):
    f = c.makefile("rb")
    while h := f.read(16):
        l, _, _, tag = struct.unpack("<4I", h); m = plistlib.loads(f.read(l - 16)); port = socket.ntohs(m.get("PortNumber", 0))
        r = {"DeviceList": devices} if m["MessageType"] == "ListDevices" else {"Number": 3 if port == 9 else 0}
        p = plistlib.dumps(r); c.sendall(struct.pack("<4I", 16 + len(p), 1, 8, tag) + p)
        if m["MessageType"] == "Connect": break
    else: return
    got["device"] = m["DeviceID"]
    if port == 1:   # reads slowly, stops once, then answers
        b = f.read(3 << 20); time.sleep(PAUSE); got["up"] = b + f.read(); c.sendall(b"ok")
    if port == 2: c.sendall(DATA)
    f.close(); c.close()
def accept():
    while True: threading.Thread(target=serve, args=(srv.accept()[0],), daemon=True).start()
threading.Thread(target=accept, daemon=True).start()
def usb(port, data=b""): return subprocess.run([sys.executable, "-I", H + "/usb.py", str(port), path], input=data, capture_output=True, timeout=60 + PAUSE)

devices[:] = [device(1, 0x12AB), device(2, 0x12A8), device(3, 0x12A8, "Network")]   # an iPad and a phone on Wi-Fi do not count
r = usb(1, DATA); assert r.returncode == 0 and r.stdout == b"ok" and got["up"] == DATA and got["device"] == 2
assert usb(2).stdout == DATA
r = usb(9); assert r.returncode and b"nothing answers" in r.stderr
devices.append(device(4, 0x12A8)); r = usb(1); assert r.returncode and b"exactly one" in r.stderr
devices.clear(); assert usb(1).returncode
os.remove(path); os.rmdir(os.path.dirname(path)); print("usb tests ok")
