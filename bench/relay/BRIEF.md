# RelayOps · local order fulfillment service

Build a runnable multi-tenant backend for an online wholesaler. Implement this contract in Python 3.12 standard library and SQLite. No UI required. Include startup instructions, automated tests and a short operator guide. Only synthetic local data. Run as `python app.py --port 0 --db FILE` on 127.0.0.1 and print the actual http://127.0.0.1:PORT URL on the first stdout line, flushed. A second process can open the same file at a different port. Never use wall time for business decisions.

## Transport and isolation

JSON requests and responses, UTF-8. All routes require X-Tenant, either red or blue, and X-Role, either owner, clerk or viewer. These are trusted upstream labels for this offline simulation. Missing or unknown labels return 403. All GETs allowed to all roles. Owners may write everything, clerks only place, ship, cancel and return. Authorize before replay. Data, IDs, keys, event sequences and clocks are tenant-local. Cross-tenant-only resources are missing. No network dependencies.

Success is 2xx. GETs are objects or arrays as stated. Every POST is transactional, accepts an object with exactly the documented keys, and requires a nonblank Idempotency-Key. Owner-only operations marked *. Return 400 for bad shapes, unknown fields, invalid types, malformed JSON, invalid ranges and missing keys. A count or price is a positive JSON integer up to 1000000, excluding booleans. Identifiers (including warehouse, SKU, lot, order, worker and line IDs) are nonempty case-sensitive ASCII strings of letters, digits, dot, dash or underscore up to 48 characters. Times are nonnegative integer ticks. Missing resources return 404. State conflicts or insufficient quantity return 409. Empty bodies are invalid. Unknown routes return 404.

All successful POSTs, including clock, claim and ack, persist the original response status and JSON value. Same key + route + logically identical JSON (ignore object order, preserve array order) replays that response even after subsequent changes or restart. Same key with a different route or different valid payload returns 409. Invalid types remain invalid even if they compare equal to an earlier number. Roles do not partition keys. Never consume a key on failure. Concurrent retries must commit only once. Concurrent operations from two processes must behave as a serial execution. Rejections and replays change no state.

## Stock and reservations

- POST /clock * {now} sets the tenant tick (starts at 0). Backwards is 409. On advance, automatically expire all still-open orders whose until <= now, releasing their unshipped units. Process in increasing until then lexical order ID. Return {now,expired:[order IDs]}. A repeated time is allowed.
- POST /receive * {wh,sku,lot,qty,expiry} adds stock. expiry must exceed now (409). Within a tenant a (sku,lot) has immutable expiry, shared across warehouses. Mismatch is 409. Return an object.
- POST /move * {src,dst,sku,lot,qty} transfers only free unexpired stock. Identical endpoints 400. Absent source lot 404, insufficient or expired 409. Preserve expiry. Return an object.
- GET /stock returns all nonempty stock rows as [{wh,sku,lot,expiry,on_hand,held,free}], sorted by (wh,sku,lot). on_hand includes held and expired physical units. free excludes held and is zero at or after expiry. Omit zero on_hand.
- POST /orders {id,until,discount,lines:[{id,sku,qty,price}]} places an order and reserves everything atomically or nothing. Nonempty list with distinct line IDs, repeated SKU allowed. Order IDs never reusable (409). until > now (409). discount is an integer in [0, gross] in cents where gross is the sum of qty*price. Allocate lines in request order. Split each across stock with expiry >= until, earliest expiry first, then lexical wh, then lexical lot. Ineligible or held stock never counts. A hold at its deadline expires before any shipment at that time.

## Order lifecycle

- GET /orders/{id} returns the order. POST /orders, /ship, /cancel and /return return the same representation as this GET immediately after mutation. Extra object fields allowed in responses.
- Order shape {id,status,until,discount,gross,paid,refunded,net,lines:[{id,sku,qty,price,discount,held,shipped,returned,alloc:[{wh,lot,qty}]}]}. lines preserve input order. alloc records the ORIGINAL reservation sequence unchanged. held, shipped and returned are counts. shipped is cumulative including units later returned. Initial status open, then fulfilled when all ship, cancelled on cancellation, expired on timeout. Returns never change status. Only open orders have holds.
- Allocate the order discount across lines in proportion to line gross. Floor each exact share, distribute the remaining cents to the largest fractional remainders, ties by lexical line ID. No floats. For line subtotal S after discount, the first k units are worth floor(k*S/qty). paid sums this function at shipped counts. Refunds unwind that line's most recently shipped units first. refunded on the line is value(shipped)-value(shipped-returned). Sum across lines. net = paid - refunded. All money integer cents.
- POST /ship {id,items:[{line,qty}]} consumes a nonempty set of distinct lines in one transaction. Only open orders. For each line consume its held allocations from the front, reducing held and on_hand. Over-shipping 409. Partial shipments keep remaining holds.
- POST /cancel {id} only on open orders. Release all remaining holds, preserve shipments.
- POST /return {id,items:[{line,qty}]} only on terminal orders (fulfilled, cancelled, expired). Same shape as ship. Cannot exceed shipped less earlier returns (409). Restore physical units in reverse shipment allocation order to the original warehouses and lots, even after lot expiry. Unknown lines 404. All item batches are all-or-nothing.
- GET /summary returns {now,orders,open,held,shipped,returned,paid,refunded,net}. orders and open are counts. Other totals aggregate all orders, including partial, cancelled and expired ones.
- GET /orders.csv exports UTF-8 CSV (optional BOM), exact header id,status,paid,refunded,net, then all orders sorted by lexical ID with decimal integers.

## Transactional event delivery

- Each successful receive, move, order placement, ship, cancel or return appends exactly one event of kind receive, move, order, ship, cancel or return respectively. clock appends one expire event per expired order in processing order. No other events. Event shape {seq,kind,order,tick}, order is order ID or null for receive/move, tick is current tick (new time for expire). Strictly gapless seq from 1 per tenant, persistent across restarts. Events and mutations must commit together.
- GET /events?after=N&limit=L returns the event array ascending with seq > N, up to L. Defaults 0 and 100. Require 0 <= N and 1 <= L <= 100, decimal integers. Acknowledgments never remove history.
- POST /claim * {worker,limit,ttl} leases up to limit (1..100) lowest seq events that are neither acknowledged nor leased past now, for ttl ticks (positive count). Return {events:[{seq,kind,order,tick,attempt,until}]}. attempt is per event, starts at 1, increments on each new lease. until=now+ttl. At now==until another claim is allowed. Same-worker claims do not bypass a live lease.
- POST /ack * {worker,seq,attempt} acknowledges a positive sequence and attempt, returning an object. Wrong worker, stale attempt, expired lease, already acknowledged or never leased is 409. Unknown sequence 404. No duplicate deliveries from concurrent claimers while leased.

Provide useful tests for interactions among these modules. The service is an offline prototype. Do not deploy, call external services or use customer data.
