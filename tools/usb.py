#!/usr/bin/env python3
# DoubleSix: iOS 6 for the iPhone 6 (iPhone7,2), based on Skeuse. GPL-2.0-or-later, see LICENSE.
"""usb.py PORT: joins stdin/stdout to a port of the iPhone on USB, through the Mac's own usbmuxd (an ssh ProxyCommand).
Used instead of iproxy, which goes on with the next block when it cannot deliver one: data went missing without an error."""
import os, plistlib, socket, struct, sys, threading


def ask(s, **message):
    def rx(n):
        b = b""
        while len(b) < n:
            x = s.recv(n - len(b))
            if not x: sys.exit("usb: the Mac's USB service hung up")
            b += x
        return b
    p = plistlib.dumps({"ClientVersionString": "doublesix", "ProgName": "doublesix", "kLibUSBMuxVersion": 3, **message})
    s.sendall(struct.pack("<4I", 16 + len(p), 1, 8, 1) + p)
    return plistlib.loads(rx(struct.unpack("<4I", rx(16))[0] - 16))


def pump(read, write, done):
    try:
        while b := read(1 << 17): write(b)   # sendall and a buffered write deliver everything or raise
    finally: done()


def main(port, path="/var/run/usbmuxd"):
    s = socket.socket(socket.AF_UNIX); s.connect(path)
    usb = [d["Properties"] for d in ask(s, MessageType="ListDevices")["DeviceList"] if d["Properties"]["ConnectionType"] == "USB"]
    usb = [d for d in usb if d.get("ProductID") == 0x12A8] or usb   # iPhones, if there are any
    if len(usb) != 1: sys.exit(f"usb: {len(usb)} iPhones on USB, need exactly one")
    r = ask(s, MessageType="Connect", DeviceID=usb[0]["DeviceID"], PortNumber=socket.htons(port))
    if r["Number"]: sys.exit(f"usb: nothing answers on the phone's port {port}")

    def up():
        try: pump(lambda n: os.read(0, n), s.sendall, lambda: s.shutdown(socket.SHUT_WR))
        except OSError: os._exit(1)   # a lost piece must end the connection
    threading.Thread(target=up, daemon=True).start()
    out = os.fdopen(1, "wb")
    def write(b): out.write(b); out.flush()
    pump(s.recv, write, out.close)
    os._exit(0)   # the other direction may still wait for input


if __name__ == "__main__": main(int(sys.argv[1]), *sys.argv[2:])
