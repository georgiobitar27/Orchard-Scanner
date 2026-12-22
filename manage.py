"""Run and set up the dashboard.

    python manage.py demo            demo accounts, a demo device and the two sample scans
    python manage.py create-admin    the first real account
    python manage.py run             this computer only:   http://127.0.0.1:5000
    python manage.py run --lan       phones and the Pi:    https://<this computer>:5443
"""
import argparse
import getpass
import ipaddress
import secrets
import socket
import ssl
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from orchard import auth, create_app, db, scan_import

ROOT = Path(__file__).resolve().parent


def open_db(app):
    return db.connect(app.config["DATABASE"])


def create_admin(app, _args):
    username = input("User name (English letters and digits): ").strip()
    from orchard.admin import USERNAME
    if not USERNAME.fullmatch(username):
        sys.exit("3 to 32 letters, digits, dots or dashes.")
    name = input("Name to show: ").strip() or username
    password = getpass.getpass("Password (at least 10 characters, not shown while typing): ")
    if auth.password_problem(password, username):
        sys.exit("Too short or too easy to guess.")
    if password != getpass.getpass("Again: "):
        sys.exit("The two passwords differ.")
    con = open_db(app)
    if con.execute("SELECT 1 FROM user WHERE username = ?", (username,)).fetchone():
        sys.exit("That user name already exists.")
    auth.create_user(con, username, name, password, "admin", must_change=False)
    con.close()
    print(f"Administrator {username} created. Start the dashboard with: python manage.py run")


def demo(app, _args):
    """Random passwords every time, so there are no default credentials to forget about (NFR-13)."""
    con = open_db(app)
    if con.execute("SELECT 1 FROM user").fetchone():
        sys.exit(f"There are already users in {app.config['DATA_DIR']}. The demo only fills an empty dashboard.\n"
                 "To start over, stop the server and delete that folder.")
    lines = ["Demo accounts. Made at random for this computer; not in git.", ""]
    ids = {}
    for username, name, role in (("admin", "Demo admin", "admin"), ("grower", "Demo grower", "grower"),
                                 ("agronomist", "Demo agronomist", "agronomist")):
        password = secrets.token_urlsafe(12)
        ids[role] = auth.create_user(con, username, name, password, role, must_change=False)
        lines.append(f"{username:<12} {password}")
    token = auth.new_device_token()
    con.execute("INSERT INTO device (device_id, owner_id, token_hash, created_at) VALUES (?, ?, ?, ?)",
                ("fake-generator", ids["grower"], auth.hash_token(token), db.now_utc()))
    lines += ["", "Token for tools/upload_scan.py (device fake-generator):", token]
    actor = {"name": "device:fake-generator", "user_id": ids["grower"], "is_admin": False, "device_id": "fake-generator"}
    for path in sorted((ROOT / "samples").glob("*.zip")):
        with path.open("rb") as f:
            _pk, frames, _new = scan_import.import_scan(con, f, app.config["UPLOADS"], actor, app.config["TIMEZONE"], 10**9)
        print(f"Loaded {path.name}: {frames} photos (simulated)")
    con.execute("INSERT OR IGNORE INTO orchard_access SELECT ?, id FROM orchard", (ids["agronomist"],))
    con.close()
    out = app.config["DATA_DIR"] / "demo-logins.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nThe demo user names and passwords are in {out}\nStart the dashboard with: python manage.py run")


# ------------------------------------------------------------ TLS
def lan_addresses():
    found = {"127.0.0.1"}
    try:
        found |= {a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    except OSError:
        pass
    return sorted(found)


def certificate(folder):
    """A certificate this computer signs itself. Phones show a warning once; the Pi is given the file to trust.

    It is not a certificate authority, so if its key is stolen it cannot be used to imitate other websites.
    """
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    cert_path, key_path = folder / "server.pem", folder / "server.key"
    addresses, now = lan_addresses(), datetime.now(timezone.utc)
    if cert_path.exists() and key_path.exists():
        old = x509.load_pem_x509_certificate(cert_path.read_bytes())
        covered = {str(a) for a in old.extensions.get_extension_for_class(x509.SubjectAlternativeName)
                   .value.get_values_for_type(x509.IPAddress)}
        if old.not_valid_after_utc > now + timedelta(days=7) and set(addresses) <= covered:
            return cert_path, key_path
        print("This computer's address changed or the certificate expired: making a new one. Copy it to the Pi again.")
    folder.mkdir(parents=True, exist_ok=True)
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Orchard Scanner")])
    names = [x509.DNSName(socket.gethostname()), x509.DNSName("localhost")]
    names += [x509.IPAddress(ipaddress.ip_address(a)) for a in addresses]
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=365))
            .add_extension(x509.SubjectAlternativeName(names), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(key.public_key()), critical=False)
            .sign(key, hashes.SHA256()))
    key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return cert_path, key_path


def run(app, args):
    from cheroot.ssl.builtin import BuiltinSSLAdapter
    from cheroot.wsgi import Server

    con = open_db(app)
    if not con.execute("SELECT 1 FROM user").fetchone():
        print("There are no accounts yet. First run: python manage.py create-admin  (or: python manage.py demo)")
    con.close()
    scan_import.remove_leftovers(app.config["UPLOADS"])

    host, port = ("0.0.0.0", args.port or 5443) if args.lan else ("127.0.0.1", args.port or 5000)
    server = Server((host, port), app, numthreads=12)
    if args.lan:
        # There is no way to reach the network without TLS: passwords and tokens would travel readable.
        cert, key = certificate(app.config["DATA_DIR"] / "certs")
        server.ssl_adapter = BuiltinSSLAdapter(str(cert), str(key))
        server.ssl_adapter.context.minimum_version = ssl.TLSVersion.TLSv1_2
        app.config["SESSION_COOKIE_SECURE"] = True
        print("Open one of these on the same Wi-Fi. The browser warns once, because the certificate is home-made:")
        for a in lan_addresses():
            print(f"    https://{a}:{port}")
        print(f"The Pi needs this file to trust the server: {cert}")
    else:
        print(f"Dashboard: http://127.0.0.1:{port}   (this computer only)")
    print("Stop with Ctrl+C.", flush=True)
    try:
        server.start()
    except KeyboardInterrupt:
        server.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo").set_defaults(do=demo)
    commands.add_parser("create-admin").set_defaults(do=create_admin)
    p = commands.add_parser("run")
    p.add_argument("--lan", action="store_true", help="also reachable from phones and the Pi, over HTTPS")
    p.add_argument("--port", type=int)
    p.set_defaults(do=run)
    args = parser.parse_args()
    args.do(create_app(), args)


if __name__ == "__main__":
    main()
