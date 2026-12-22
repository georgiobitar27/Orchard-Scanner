"""
Upload a scan zip to the dashboard, the way the wearable will after a scan.

    python tools/upload_scan.py scans/scan-20261216-120000.zip
    python tools/upload_scan.py scans/*.zip --server http://192.168.1.20:5000
"""
import argparse
import glob
import json
import os
import urllib.error
import urllib.request
import uuid


def upload(server, path):
    boundary = uuid.uuid4().hex
    with open(path, "rb") as f:
        data = f.read()
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{os.path.basename(path)}"\r\n'
        "Content-Type: application/zip\r\n\r\n"
    ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        server.rstrip("/") + "/api/scans", data=body, method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--server", default="http://127.0.0.1:5000")
    args = ap.parse_args()
    paths = [p for pattern in args.files for p in (glob.glob(pattern) or [pattern])]
    for p in paths:
        status, reply = upload(args.server, p)
        print(f"{p}: {status} {reply}")


if __name__ == "__main__":
    main()
