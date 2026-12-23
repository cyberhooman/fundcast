"""Run this yourself, once. It copies the key of the page's file store from Vercel to the server and shows it nowhere.

The key can only read and write the store "fundcast-page". To cancel it, delete that store on vercel.com.

    python ops/put_page_key.py            copy the key and send the first page data
    python ops/put_page_key.py --check    only see if Vercel and the server answer, copy nothing
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site")
SERVER = "alphalabs"
PUT = ("umask 077; cat > /root/fundcast/blob.env && systemctl start fundcast-page.service; "
       "journalctl -u fundcast-page.service -n 5 --no-pager -o cat | grep -E 'page data|Finished|Failed|Error'")


def main():
    with tempfile.TemporaryDirectory() as t:  # gone again when this ends
        f = os.path.join(t, "env")
        r = subprocess.run([shutil.which("npx"), "-y", "vercel@latest", "env", "pull", f, "--environment", "production", "--yes"],
                           cwd=SITE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if r.returncode or not os.path.exists(f):
            sys.exit("Vercel did not answer. Run: vercel login")
        with open(f, encoding="utf-8") as h:
            key = re.search(r'^BLOB_READ_WRITE_TOKEN="?(vercel_blob_rw_\w+)', h.read(), re.M)
    if not key:
        sys.exit("The key is not in the Vercel project.")
    print("Vercel answered.")
    if "--check" in sys.argv:
        return sys.exit(subprocess.run(["ssh", "-o", "BatchMode=yes", SERVER, "echo The server answered."]).returncode)
    print("Sending the key and the first page data. This takes about a minute.", flush=True)
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", SERVER, PUT], input=f"BLOB_READ_WRITE_TOKEN={key[1]}\n".encode(), capture_output=True)
    print((r.stdout + r.stderr).decode(errors="replace").replace(key[1], "[key]").strip() or "The server said nothing. Ask Claude to look.")


if __name__ == "__main__":
    main()
