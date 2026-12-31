# The checker

`scripts/check_adapter.py` calls a running adapter and compares every answer with the schemas in `references/schemas/` and with the rules in these references.

| Option | Meaning |
| --- | --- |
| `--url` | The adapter, without `/v1`. Default `http://localhost`. Plain `http` is accepted for this computer only |
| `--token-env NAME` | Another environment variable for the token. Default `VENDITI_ADAPTER_TOKEN` |
| `--family NAME` | Only `sales`, `collections`, `fulfillment`, `membership` or `notices`. Can be repeated |
| `--fixtures FILE` | Test records |
| `--print-fixtures` | Print an example of that file |
| `--allow-writes` | Also call operations that write |
| `--json` | One JSON report |

Exit code: `0` nothing failed, `1` something failed, `2` it could not run.

## Test records

Without them, only the general checks run. Fill in the families you serve and delete the rest. Do not commit personal data: use invented customers.

The most useful entries are `other_customer_invoice` and `other_customer_order`: a real number that belongs to a different test customer. They prove that one customer cannot read another's data.

## What it checks without writing

- Health without a token, and `401` for a missing or wrong token on every declared read
- `describe`: its schema, mandatory operations, and that modes and operations agree
- Every declared read with an empty body, broken JSON, unknown ids and your test records
- Schemas, dates, phones, currencies, limits, order, paging and time limits
- That reads you do not declare answer `404`

It does not call declared writes at all, not even with an empty body, and lists them as `SKIP`.

Reads still reach the system. The membership checks send wrong details to `verify-member` a few times, so if your adapter counts failed attempts, use a test member.

## With `--allow-writes`

Only against a test system, and after the user agreed. **Every declared operation that writes is then called.**

1. Each one gets a wrong token and an empty body. A correct adapter refuses both, but a faulty one may write something.
2. Each entry under `writes` in the test records is **really performed**, then repeated with the same key. The second answer must be equal, and what the checker can read back must not change again.
3. Membership operations with a dry run get the dry run first. It must save nothing.
4. A `sales.checkout` entry with `"confirm": true` gets the preview first, then creates an order.

```json
"writes": [
  { "operation": "sales.add_to_cart",
    "body": { "lines": [ { "id": "p-1", "name": "Cordless drill", "quantity": 1 } ] } },
  { "operation": "sales.checkout", "body": { "confirm": true } },
  { "operation": "collections.create_payment_link",
    "body": { "customer_id": "C1001", "invoice_id": "inv-1001", "amount": 1, "currency": "USD" } }
]
```

Entries run in order, all in one conversation, so put `add_to_cart` before `checkout`. The records stay changed afterwards. Clean up in the test system.

## What it cannot tell you

- Whether the data is right: it compares shapes and rules, not your books.
- Whether a repeated write changed something that no read returns. Look in the system.
- Whether two equal requests at the same moment write once.
- Whether the adapter is reachable from outside. Run it once more with the public address after publishing.
