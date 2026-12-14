# RelayOps

An offline order fulfillment prototype for synthetic data. Requires Python 3.12
with its standard SQLite support. Run these commands in the directory containing
`app.py`. No installation or network service is needed.

## Start and verify

```powershell
python app.py --port 0 --db relay.sqlite
```

The first stdout line is the actual loopback URL. Port zero lets the operating
system choose an available port. Run the same command in a second terminal for
a second server sharing the file. Use a local, writable filesystem and the same
absolute database path if the terminals have different working directories.

To run the automated suite, use a separate terminal.

```powershell
python -m unittest -v
```

Tests launch real loopback servers on ephemeral ports and isolate each case
in a temporary directory beside the test script. They include restart, concurrent
writers and claimers, money, inventory, validation and tenant boundaries.

## Try a shipment

Replace the example port with the printed port. This PowerShell example assumes
a fresh file. Repeating the same requests with the same keys replays the
original responses.

```powershell
$base = 'http://127.0.0.1:54321'
$headers = @{'X-Tenant'='red'; 'X-Role'='owner'}
function Send-RelayRequest($route, $key, $payload) {
    $requestHeaders = $headers.Clone()
    $requestHeaders['Idempotency-Key'] = $key
    Invoke-RestMethod -Uri "$base/$route" -Method Post -Headers $requestHeaders -ContentType 'application/json' -Body $payload
}

Send-RelayRequest receive demo-1 '{"wh":"A","sku":"tea","lot":"spring","qty":5,"expiry":30}'
Send-RelayRequest orders demo-2 '{"id":"O1","until":10,"discount":1,"lines":[{"id":"L1","sku":"tea","qty":3,"price":100}]}'
Send-RelayRequest ship demo-3 '{"id":"O1","items":[{"line":"L1","qty":2}]}'
Send-RelayRequest clock demo-4 '{"now":10}'
Invoke-RestMethod -Uri "$base/summary" -Headers $headers
Invoke-RestMethod -Uri "$base/events?after=0&limit=10" -Headers $headers
```

The two shipped units earned 199 cents. Advancing to tick 10 expired O1,
released its final held unit and left three physical units available. There
are four events, ending with an `expire` event at tick 10.

## Operator notes

- Use only synthetic local data. Headers identify the tenant (`red` or `blue`)
  and trusted role (`owner`, `clerk`, `viewer`). Anyone who can connect locally
  can supply them. Do not forward the port or rely on these labels for real
  authentication. See [BRIEF.md](BRIEF.md) for the full request and response contract.
- All roles can read. Clerks can place, ship, cancel and return. Owners also
  manage stock, advance the clock, claim events and acknowledge deliveries.
  Send UTF-8 JSON objects with Content-Length. Use a new nonblank
  `Idempotency-Key` per logical write, including every new poll. If a response
  is lost, retry with the original key, route and payload. A replay can describe
  older state. Read current values with GET.
- Each tenant starts at tick zero. Only `POST /clock` changes business time.
  A deadline at the current tick has already elapsed. Expired stock remains
  visible with zero free units. To start a new timeline, use a fresh file.
- Audit with `GET /events?after=0&limit=100`, then use the last sequence as
  `after`. Workers call `POST /claim` with e.g.
  `{"worker":"pack","limit":10,"ttl":5}`. After processing a delivery, send
  `POST /ack` with the matching worker, sequence and attempt, for example
  `{"worker":"pack","seq":1,"attempt":1}`. A lease expires exactly at
  `until`. Deduplicate downstream work by tenant and sequence in case of
  redelivery. Replaying a claim does not renew the lease.
- HTTP 400 indicates invalid input, 403 indicates missing or insufficient
  labels, 404 indicates an unknown route or resource and 409 indicates a
  conflict. Failed requests leave no new key or mutation. Check the current
  order, stock or lease before retrying a conflict. If SQLite remains locked
  for 30 seconds, retry a 503 with the same key after checking local writers.
- Stop each server with Ctrl+C. To take a simple offline backup, stop all
  processes using the file, then copy the closed database. Restart with
  the same path to resume. Keep the database and any active journal together.
  Use `GET /orders.csv` for an order report.

## Design and limits

Each HTTP request opens its own SQLite connection. Reads use a consistent
snapshot. Writes acquire `BEGIN IMMEDIATE` before the replay lookup, so a
single transaction covers stock, order documents, event sequencing, leases
and the stored response. Python integers handle cents and exact apportionment.
Decimal tick strings sort numerically by length and value. Original allocation
spans remain intact so returns can unwind shipment history without a second
shipment ledger.

Designed for small local workloads. SQLite serializes writers. Summaries and
CSV exports read all tenant orders, and event and idempotency history are
retained indefinitely. No background timers, external delivery worker or
production authentication are included.
