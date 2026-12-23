#!/usr/bin/env bash
# Run this yourself. It copies the key of the page's file store from Vercel to the server and shows it nowhere.
# The key can only read and write the store "fundcast-page". To cancel it, delete that store on vercel.com.
set -euo pipefail
cd "$(dirname "$0")/../site"
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
w=$(cygpath -w "$t/env" 2>/dev/null || echo "$t/env")
npx -y vercel@latest env pull "$w" --environment production --yes >/dev/null 2>&1 || { echo "Vercel did not give the key. Run: vercel login"; exit 1; }
grep -m1 '^BLOB_READ_WRITE_TOKEN=' "$t/env" > "$t/key" || { echo "The key is not in the Vercel project."; exit 1; }
ssh alphalabs 'umask 077; cat > /root/fundcast/blob.env && systemctl start fundcast-page.service; journalctl -u fundcast-page.service -n 4 --no-pager -o cat' < "$t/key"
