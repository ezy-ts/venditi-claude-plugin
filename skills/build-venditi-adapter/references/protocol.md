# Rules for every endpoint

- [Requests](#requests) · [Answers](#answers) · [Errors](#errors) · [Writes](#writes) · [Describe](#describe) · [Connection test](#connection-test) · [Mistakes that cost the most time](#mistakes-that-cost-the-most-time)

## Requests

- The base address is the user's. Every path starts with `/v1/`. In production it must be public HTTPS, with no redirects.
- `Authorization: Bearer <token>` on everything except `GET /v1/health`. The user creates the token (a long random value) and keeps it with the project's other secrets. Compare it in constant time. A missing or wrong token gets `401`, on every route.
- Family endpoints are `POST` with a JSON body. Three reads are `GET`: the product listing, the status of an order, and the invoice PDF.
- Headers useful for logs: `X-Tenant-Id`, `X-Correlation-ID`, `X-Request-ID`, `X-Message-ID`, `X-Channel-Type`, `X-Channel-Conversation-ID`, `X-Channel-Message-ID`. Not every call has all of them. Never log the token.

## Answers

| Topic | Rule |
| --- | --- |
| Fields | Only those in the schema, with every required one. Leave optional fields out when there is no value. Do not send `null` |
| Lists | `[]` when empty, never `null` |
| Time | 8 seconds. 15 seconds for fulfillment and membership writes and for the sales checkout. Aim far below |
| Size | 1 MiB. The invoice PDF may have 10 MiB |
| Dates | `YYYY-MM-DD` in the time zone you declare |
| Timestamps | RFC 3339, for example `2026-12-13T15:04:05Z` |
| Phones | E.164, for example `+15550101234`. Match numbers stored without a country code by their significant digits |
| Money | A JSON number, not text, beside an ISO 4217 code |
| Scope | Only data of the `customer_id` in the request |
| Too many requests | `429`. Venditi retries later |

## Errors

```json
{ "error": { "code": "invoice_not_found", "message": "We could not find that invoice." } }
```

- `code` must be in the family's `error-envelope.schema.json`. Any other code counts as a failure of the adapter.
- `message` may reach the customer. No internal details, no SQL, no stack traces.
- Use `422` for business and validation errors. **Never `404` or `405`**: they mean "this operation does not exist here".
- An operation you do not declare answers `404`.
- Wrong input, broken JSON included, never gives a `5xx`. Check that your framework's default error pages follow this too.

## Writes

Every write arrives with `Idempotency-Key`, and the same value in `X-Idempotency-Key`. (`handoff` in sales and dry runs in membership come without one.)

- The same key again returns the first answer and writes nothing. Save the key together with the result, in the same transaction as the write when you can. A store in memory loses its keys on restart.
- Two requests with the same key at the same moment must also write once. Use a unique index or a lock.
- Refuse before writing. A `4xx` with a code means that nothing happened.
- After a timeout or a `5xx`, Venditi does not know whether the write happened. It does not send it again and passes the conversation to a person. If your system is slow, answer in time and finish the slow part afterwards.

## Describe

`GET /v1/describe` says what the adapter serves. The fields for sales are always required, also without sales:

```json
{
  "operations": [],
  "cart": { "model": "none" },
  "checkout": { "kind": "internal_order", "returns": "" },
  "pricing": { "requires_identity": false, "supports_reference_price": false },
  "supports_attributes": false,
  "quotes": false,
  "catalog": { "sync": false, "incremental": false },
  "adapter_version": "1.0.0"
}
```

- Add one block per family you serve: `collections`, `fulfillment`, `membership`. Their references show them.
- At least one is needed: sales operations or one of those blocks. `notices` alone is not enough.
- Every mandatory operation of a family must be there, without duplicates or unknown names. System operations go in `system_operations`.
- `adapter_version` is yours. Raise it with each release: the portal shows it.
- Schema: `schemas/describe-response.schema.json`.

`GET /v1/health` answers `{"status":"ok"}`.

## Connection test

When the user saves or retests the connection, Venditi reads `describe` and calls each declared operation, writes included, with the body `{}` and the header `X-Venditi-Probe: connection-test`.

- Answer with an error code of the family, such as `needs_identity`, or a valid empty answer.
- **Nothing may be created or changed.** Refuse the empty body because required fields are missing. Do not build a special path for the header: the normal validation must be enough.
- Notices endpoints are not called in this test.

## Mistakes that cost the most time

- A serializer that adds fields: a framework wrapper such as `{"data": ...}`, ids of your own, `created_at`, or `null` for every empty value.
- `404` for a customer, order or invoice that was not found. Many frameworks do this by themselves.
- Decimal values sent as text (`"250.00"`), common with database decimal types.
- A date with a time in it, or a date that moves a day because it was converted to UTC.
- A login page, a redirect to `www` or a trailing-slash redirect in front of the API.
- CSRF protection that refuses `POST` requests without a browser session. Exempt only these routes, and keep the token check.
- `401` checked in some handlers and forgotten in others. Check it once, in front of all.
