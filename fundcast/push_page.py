"""Send the page's data file to its public store (Vercel Blob), so the track record on the page is never more than about an hour old.

The key comes from the environment and opens that one store, nothing else.

    BLOB_READ_WRITE_TOKEN=... python push_page.py page/data.json
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

API = os.environ.get("BLOB_API", "https://vercel.com/api/blob")


def push(path, key):
    with open(path, "rb") as f:
        body = f.read()
    data = json.loads(body)  # a broken file must never replace a good one
    assert data["netuid"] == 667 and data["record"]["calls"] > 4000 and len(data["forecast"]) == 10, "this is not a full data file"
    assert time.time() - data["updated"] < 3600, "this file is old"
    q = urllib.request.Request(f"{API}/?pathname=data.json", body, method="PUT", headers={
        "authorization": "Bearer " + key, "x-api-version": "13", "x-vercel-blob-store-id": key.split("_")[3],
        "x-vercel-blob-access": "public", "x-content-type": "application/json", "content-type": "application/json",
        "x-add-random-suffix": "0", "x-allow-overwrite": "1", "x-cache-control-max-age": "60"})
    with urllib.request.urlopen(q, timeout=30) as r:
        return json.load(r)["url"], len(body)


def main():
    key = os.environ["BLOB_READ_WRITE_TOKEN"].strip().strip('"')
    for left in (2, 1, 0):
        try:
            return print("page data sent: %s, %d bytes" % push(sys.argv[1], key))
        except (urllib.error.URLError, TimeoutError) as e:  # HTTPError is a URLError. The key is never part of the message
            why = f"{e.code} {e.read(300).decode(errors='replace')}" if isinstance(e, urllib.error.HTTPError) else str(e)
            print("page data not sent:", why.replace(key, "[key]"))
            if not left or (isinstance(e, urllib.error.HTTPError) and e.code < 500 and e.code != 429):
                sys.exit(1)
            time.sleep(10)


if __name__ == "__main__":
    main()
