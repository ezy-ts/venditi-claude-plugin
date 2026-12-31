# Collections

The agent identifies the customer by phone, lists open invoices, explains how to pay and, if you serve it, sends the PDF, creates a payment link and sends reminders. Schemas: `schemas/collections/`.

Venditi works out balances, days overdue and promises to pay. Do not declare `get_balance`, `record_promise` or `get_payment_status`.

| Method and path under `/v1/collections` | Name | Mandatory |
| --- | --- | --- |
| `POST /identify-customer` | `identify_customer` | Yes |
| `POST /open-invoices` | `list_open_invoices` | Yes |
| `POST /invoice` | `get_invoice` | Yes |
| `POST /payment-options` | `get_payment_options` | Yes |
| `POST /receivable-status` | `get_receivable_status` (system) | Yes |
| `POST /due-receivables` | `list_due_receivables` (system) | No |
| `POST /receipts` | `record_receipt` (system, write) | No |
| `POST /payment-link` | `create_payment_link` (write) | No |
| `GET /invoices/{invoice_id}/document?customer_id=` | `send_invoice_document` | No |

## Describe

```json
"collections": {
  "operations": ["identify_customer", "list_open_invoices", "get_invoice", "get_payment_options", "create_payment_link"],
  "system_operations": ["get_receivable_status", "list_due_receivables"],
  "payment": {
    "kinds": ["bank_transfer", "payment_link"],
    "partial_allowed": true,
    "confirms_payment": false,
    "settles_invoice": false,
    "records_receipts": false
  },
  "reminders": { "due_scan": true, "contact_sources": ["customer_phone", "contact_phone"] },
  "timezone": "America/New_York"
}
```

- `payment.kinds`: at least one of `bank_transfer` and `payment_link`. `payment_link` needs `create_payment_link`.
- `confirms_payment` and `settles_invoice` stay `false`.
- `records_receipts` is `true` exactly when you declare `record_receipt`.
- `due_scan: true` needs `list_due_receivables`.
- `documents` is optional. If you send it, `documents.invoice_pdf` is `true` exactly when you declare `send_invoice_document`.

## The invoice

```json
{
  "id": "inv-1001", "number": "F-1001", "customer_id": "C1001",
  "issue_date": "2026-11-18", "due_date": "2026-12-18",
  "currency": "USD", "total": 400, "balance": 250, "state": "partially_paid"
}
```

- `id` never changes. `number` is what the customer sees.
- `state` is `open`, `partially_paid`, `paid` or `void`. Only `paid` means paid. An open invoice with a balance of zero is an error.

## Endpoints

**identify-customer** `{"phone"}` → `{"customers":[{"id","name","matched_via"}]}`. Match the exact number and return every customer that has it. `matched_via` is `customer_phone` or `contact_phone`. Nobody: `{"customers":[]}`, not an error.

**open-invoices** `{"customer_id"}` → `{"invoices":[...],"truncated":false}`. Only `open` and `partially_paid`, at most 500. `truncated` is `true` when there are more.

**invoice** `{"customer_id","invoice"}`, number or id → `{"invoice":{...}}`, with optional `lines` and `payments`. Search only among this customer's invoices. Another customer's invoice, or none: `invoice_not_found`.

**payment-options** `{"customer_id","invoice_id"?}` → `{"options":[{"kind":"bank_transfer","instructions":"..."}]}`. The agent repeats `instructions` word for word. Only kinds you declared.

**receivable-status** `{"invoice_ids":[...]}`, at most 50 → `{"invoices":[...]}`. Paid and void invoices too: **this is how Venditi learns of a payment.** Leave out ids you do not know. That means unknown, not paid.

**due-receivables** `{"cursor","limit","due_before","min_balance"}` → `{"items":[...],"next_cursor":""}`. Open invoices of every customer, due on or before `due_before`, in a stable order by id. Each item has `invoice`, `customer` (`id`, `name`), `phones`, `contact_phones` and `blocked`. Phones are E.164. With `blocked: true` the customer is never reminded.

**payment-link** `{"customer_id","invoice_id","amount","currency"}` → `{"payment_ref","url","amount","currency","expires_at"?}`. HTTPS only. Amount and currency equal the request. More than the balance: `amount_exceeds_balance`. When the link is paid, update the invoice.

**receipts** records a payment slip approved in Venditi. `reference` is also the idempotency key, and the same one returns the same receipt even days later. Every invoice in `allocations` must be open and belong to the customer, or answer `invoice_not_allocatable` and record nothing. Answer with the same `reference`, a `receipt_id`, and `state` `posted`, or `pending` if your team still approves it.

**document** answers the PDF itself with `Content-Type: application/pdf`. If it cannot be produced: `document_unavailable`. Check `customer_id` here as well.

## Usual codes

`needs_identity` (no customer or phone, or an unknown customer), `invoice_not_found`, `invoice_already_paid`, `amount_exceeds_balance`, `invoice_not_allocatable`, `payment_method_unavailable`, `document_unavailable`, `not_authorized`, `handoff_required`, `backend_error`. The full list is in `schemas/collections/error-envelope.schema.json`.
