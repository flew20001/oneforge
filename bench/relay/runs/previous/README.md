# RelayOps

An offline fulfillment service for synthetic orders. Python 3.12 with the standard SQLite module is the only requirement. Run these commands from this directory.

```
python app.py --port 0 --db relayops.db
```

The first line is the loopback URL with the assigned port. Keep that terminal open. Run the same command again in another terminal to share the database on a second port. Use a dedicated file on a local disk. RelayOps initializes missing or zero-byte files and checks the application ID, version and schema of existing files. It refuses unrelated data. Stop each server with Ctrl+C.

## First order

In PowerShell, replace the sample URL with the printed value. Start with an empty database.

```powershell
$base = 'http://127.0.0.1:51000'
$headers = @{'X-Tenant'='red'; 'X-Role'='owner'; 'Idempotency-Key'='receipt-1'}
Invoke-RestMethod "$base/receive" -Method Post -Headers $headers -ContentType application/json -Body '{"wh":"A","sku":"tea","lot":"spring","qty":5,"expiry":20}'
$headers['Idempotency-Key'] = 'order-1'
Invoke-RestMethod "$base/orders" -Method Post -Headers $headers -ContentType application/json -Body '{"id":"O1","until":10,"discount":1,"lines":[{"id":"a","sku":"tea","qty":3,"price":100}]}'
$headers['Idempotency-Key'] = 'shipment-1'
Invoke-RestMethod "$base/ship" -Method Post -Headers $headers -ContentType application/json -Body '{"id":"O1","items":[{"line":"a","qty":2}]}'
Invoke-RestMethod "$base/summary" -Headers $headers
```

The summary shows one open order, one held unit, two shipped units and 199 cents paid. The remaining two unreserved units are available in `GET /stock`. The complete wire contract is in [BRIEF.md](BRIEF.md).

## Operator guide

- **Access.** Every request needs `X-Tenant` (`red` or `blue`) and `X-Role` (`owner`, `clerk` or `viewer`). The server trusts these labels. Any local caller can supply them. Use synthetic data only. All roles can read. Clerks can place, ship, cancel and return. Owners can also receive, move, set the clock and manage event delivery.
- **Retries.** Assign one new nonblank `Idempotency-Key` per intended POST within the tenant. Retry a lost response with exactly the same route, key and JSON. Field order can change. Array order matters. Successful retries return the original response even after restart. Check current state with a GET. A rejected request leaves the key available. A 400 means invalid input, 403 means access denied, 404 means missing, and 409 means conflicting state or key reuse. For a 503 check file availability and locks, then retry with the same key.
- **Fulfillment.** Inspect `/stock`, `/orders/{id}`, `/summary` and `/orders.csv` using GET. Stock is reserved by earliest eligible expiry, warehouse and lot. For a move, a source with zero physical units is treated as absent. Only open orders can ship or cancel. Cancelling releases unshipped holds immediately. Returns require a closed order and restore physical units to their original lots. Expired units stay visible with zero free quantity.
- **Time.** Each tenant starts at tick zero. Only an owner POST to `/clock`, for example `{"now":10}`, advances time. Advancing to a deadline closes the order and releases its holds in that transaction. Time cannot move backwards. Check open deadlines before advancing. In the example above, tick 10 releases one unit and preserves the 199 cents paid.
- **Delivery.** Read history with `GET /events?after=0&limit=100`. Continue after the last sequence seen. POST `/claim` with `{"worker":"w1","limit":10,"ttl":5}`. Handle each event idempotently by tenant and sequence. POST `/ack` with the worker, sequence and attempt from the live lease, for example `{"worker":"w1","seq":1,"attempt":1}`. Use a fresh key for each new poll, even after an empty batch. At the lease deadline, an unacknowledged event can be claimed again.
- **Recovery.** Stop all writers and servers before taking an offline file copy. After an abrupt exit reopen the original file with its SQLite journal present to allow recovery. For restoration, start against a separate copy of a known good backup and check both tenant summaries and event history before resuming work. Restoring rolls back later keys, leases and orders together. Do not delete journals or modify the schema manually.

## Automated acceptance tests

```
python -B -m unittest discover -s checks -p "*.py" -v
```

The tests start real servers on ephemeral loopback ports and create disposable files under the current directory. They cover accounting, reservation order, reversals, deadlines, leases, malformed requests, role and tenant boundaries, restart replay, cross-process contention and refusal of unrelated databases.

## Scope

This prototype serializes writers with SQLite `BEGIN IMMEDIATE`. Stock changes, order records, event sequence numbers and replay responses share one commit. Reads use a single snapshot. Orders keep their original allocations as JSON. Money uses integer arithmetic. Ticks are stored as decimal text and compared as Python integers. Event history and replay records are retained indefinitely. Reports and clock advances scan a tenant's orders. There is no automatic retention, authentication service or deployment configuration.
