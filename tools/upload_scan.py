"""
Upload a scan zip to the dashboard, the way the wearable will after a scan.

The device token comes from Settings > Devices. Keep it in a file or in the environment, not on the
command line, where it would stay in the history:

    $env:ORCHARD_TOKEN = "orchard_..."                      (PowerShell)
    python tools/upload_scan.py scans/*.zip
    python tools/upload_scan.py scans/*.zip --token-file token.txt --server https://192.168.1.20:5443 --cert server.pem

--cert is the server's own certificate (instance/certs/server.pem), copied to the device once.
Uploading the same scan again is safe, so a dropped connection is simply tried again.
"""
import argparse
import glob
import http.client
import json
import os
import ssl
import sys
import time
import urllib.parse
import uuid

RETRY_AFTER = (2, 5, 15)  # seconds


def upload(server, path, token, cert=None):
    """Send one file in small pieces, so a long scan does not have to fit in the Pi's memory."""
    url = urllib.parse.urlsplit(server)
    boundary = uuid.uuid4().hex
    head = (f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{os.path.basename(path)}"\r\n'
            "Content-Type: application/zip\r\n\r\n").encode()
    tail = f"\r\n--{boundary}--\r\n".encode()
    if url.scheme == "https":
        context = ssl.create_default_context(cafile=cert)  # checks the certificate and the address
        connection = http.client.HTTPSConnection(url.hostname, url.port, timeout=300, context=context)
    else:
        connection = http.client.HTTPConnection(url.hostname, url.port, timeout=300)
    try:
        connection.putrequest("POST", "/api/scans")
        connection.putheader("Authorization", f"Bearer {token}")
        connection.putheader("Content-Type", f"multipart/form-data; boundary={boundary}")
        connection.putheader("Content-Length", str(len(head) + os.path.getsize(path) + len(tail)))
        connection.endheaders(head)
        try:
            with open(path, "rb") as f:
                while piece := f.read(256 * 1024):
                    connection.send(piece)
            connection.send(tail)
        except OSError:
            pass  # the server may refuse early, for example a wrong token: read its answer
        reply = connection.getresponse()
        return reply.status, json.loads(reply.read() or b"{}")
    finally:
        connection.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--server", default="http://127.0.0.1:5000")
    ap.add_argument("--token-file", help="file holding the device token (default: the ORCHARD_TOKEN variable)")
    ap.add_argument("--cert", help="the server's certificate, for https")
    args = ap.parse_args()
    if args.token_file:
        with open(args.token_file, encoding="utf-8") as f:
            token = f.read().strip()
    else:
        token = os.environ.get("ORCHARD_TOKEN", "")
    if not token:
        ap.error("no device token: set ORCHARD_TOKEN or use --token-file")
    host = urllib.parse.urlsplit(args.server)
    if host.scheme != "https" and host.hostname not in ("127.0.0.1", "localhost"):
        ap.error("the token may only leave this computer over https")

    failed = False
    for path in [p for pattern in args.files for p in (glob.glob(pattern) or [pattern])]:
        for wait in (*RETRY_AFTER, None):
            try:
                status, reply = upload(args.server, path, token, args.cert)
                break
            except ssl.SSLCertVerificationError as e:
                sys.exit(f"The server's certificate is not the expected one: {e.verify_message}")
            except (OSError, http.client.HTTPException) as e:
                if wait is None:
                    status, reply = 0, {"error": f"no connection: {e}"}
                    break
                print(f"{path}: no connection, trying again in {wait} s")
                time.sleep(wait)
        failed |= status not in (200, 201)
        print(f"{path}: {status} {reply}")
    sys.exit(failed)


if __name__ == "__main__":
    main()
