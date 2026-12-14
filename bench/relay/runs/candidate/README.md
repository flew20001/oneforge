# RelayOps

Local fulfillment API for synthetic data. Python 3.12 with its bundled SQLite module is the only dependency. Work in this directory.

```sh
python app.py --port 0 --db relayops.sqlite
```

The first stdout line gives the actual loopback URL. Keep the terminal open. The service creates the database if the file is missing or empty. Choose a dedicated local path with an existing parent directory. A second terminal may run the same command to share the database on a different port. Each process writes HTTP logs to stderr.

## First order

In another terminal, start `python`, replace the sample URL with the printed URL, then paste the example. Use a fresh database. The expected summary has one open order, one held unit, one shipped unit and 149 cents paid.

```python
import http.client
import json
from urllib.parse import urlsplit
port = urlsplit("http://127.0.0.1:12345").port

def call(path, key=None, **data):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    headers = {"X-Tenant": "red", "X-Role": "owner", "Content-Type": "application/json"}
    if key:
        headers["Idempotency-Key"] = key
    conn.request("POST" if key else "GET", path, json.dumps(data) if key else None, headers)
    result = conn.getresponse()
    print(result.status, result.read().decode())
    conn.close()

call("/receive", "r1", wh="west", sku="tea", lot="A", qty=4, expiry=20)
call("/orders", "o1", id="P", until=12, discount=1, lines=[dict(id="L", sku="tea", qty=2, price=150)])
call("/ship", "s1", id="P", items=[dict(line="L", qty=1)])
call("/summary")
call("/events")
```

## Operator guide

- Select `red` or `blue` with `X-Tenant`. All roles can read. Set `X-Role` to `viewer` for reports, `clerk` to additionally place orders, ship, cancel and return, or `owner` for all operations. These labels are trusted. Anyone with access to the local port can supply them.
- Use a new nonblank `Idempotency-Key` per intended POST and send a UTF-8 JSON object with Content-Length. Keep the same key and body for a retry after a dropped connection. A replay returns the original result. Read `/orders/P` for the latest state. A successful empty claim also uses its key.
- Consult [the API contract](BRIEF.md) for fields and ranges. A 400 indicates bad input, 403 a denied request, 404 a missing resource or route, 409 a state or key conflict. A storage failure returns 503. Check stderr, available disk space and file access before retrying.
- Review `/stock` before moving or reserving units. A warehouse lot that reached zero stays known and keeps its expiry. An attempted transfer from it returns 409. Stock expiring exactly at the reservation deadline qualifies.
- Only `POST /clock` advances business time. Advancing to 12 in the example expires P and releases its last unit. Advancing time is irreversible in the running database. Returns restore the original physical stock even after expiry. Use `/summary` and `/orders.csv` for totals and reconciliation.
- Workers should claim with fresh keys, process by tenant and sequence, then acknowledge with the matching worker, sequence and attempt before the lease deadline. Deduplicate downstream work in case of redelivery. To read history, page through `/events?after=0&limit=100` using the last sequence as the next offset.
- For a consistent offline backup, let requests finish, stop **both** processes with Ctrl+C and copy the database to a fresh filename. After an abrupt stop, keep any SQLite journal alongside the original and reopen it for recovery first. Restore by starting against a separate copy of the backup. This restores its clock, leases, receipts and history too.

## Verification

```sh
python test.py
```

The six suites launch real HTTP processes, create temporary databases under `.oneforge/test-data` and clean them up. Run individual checks with commands such as `python checks/race.py`.

| Check | Observations |
| --- | --- |
| guard | Roles before replay, nested validation, rejected key reuse, tenant independence |
| orders | Allocation ties, move restrictions, batch rollback, exact discounts, refunds and CSV |
| delivery | Deadlines, event order, stale leases, acknowledgments and replay across two restarts |
| race | Two processes competing for stock, transitions, leases and acknowledgments |
| storage | Unrelated files, read-only behavior and a changed database at the configured path |
| model | Per-unit reference accounting for 24 seeded orders and pagination over 101 events |

## Scope

Each POST acquires the SQLite writer lock before checking receipts. A tenant inventory snapshot, immutable event bodies, delivery state and receipts commit together. Reads see one committed transaction. The snapshot keeps original allocations so each shipment or return changes a precise range of units.

This offline prototype rewrites the tenant snapshot for inventory and order changes. Event and receipt history grows indefinitely. Use small local datasets. The service has no TLS, independent credential verification or deployment configuration.
