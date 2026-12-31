# Notices

WhatsApp messages about something your system knows: a plan about to expire, a welcome after a purchase. The adapter declares the kinds. The user switches each one on in the portal and picks its template. Schemas: `schemas/notices/`.

Build this after another family works: notices need its connection.

- **Scheduled**: Venditi asks the adapter which items have a date in a window. Two endpoints.
- **Event**: your system tells Venditi when it happens. No endpoint, but a call from your side.

## Describe

```json
"notices": {
  "version": "1.1",
  "kinds": [
    {
      "kind": "expiring", "label": { "en": "Plan expiring", "es": "Plan por vencer" },
      "mode": "scheduled", "anchor": "covered_until", "anchor_type": "date",
      "default_offsets_days": [-7, -1, 0],
      "variables": [ { "key": "first_name" }, { "key": "due_date", "type": "date" }, { "key": "renew_url", "type": "url", "sensitive": true } ],
      "recheck": true
    },
    { "kind": "welcome", "label": { "en": "Welcome" }, "mode": "event", "variables": [ { "key": "first_name" } ] }
  ]
}
```

- 1 to 20 kinds. Names and variable keys: lowercase letters, digits and `_`, starting with a letter, at most 40 characters.
- Scheduled kinds need `anchor`, `anchor_type: "date"` and 1 to 6 different days between -30 and 120 (`-7` is a week before). Event kinds have none of the three.
- Up to 20 variables, of type `text`, `date`, `url` or `number` (a decimal as text).
- `sensitive`: a value sent only to a number verified as the customer's own. Use it for payment links and amounts owed.
- `recheck`: Venditi asks again right before sending. Use it whenever the reason can go away.

Venditi skips a kind it cannot use, and the connection still passes its test. So check in the portal that the agent's **Notices** list shows every kind.

## `POST /v1/notices/due`

`{"kinds","from","to","cursor","limit"}` →

```json
{
  "items": [
    {
      "notice_key": "sub-123:expiring:2027-01-05", "kind": "expiring", "subject_ref": "sub-123",
      "anchor_date": "2027-01-05",
      "customer": { "ref": "M1001", "phone": "+15550101234", "name": "Ana Smith", "language": "en" },
      "variables": { "first_name": "Ana", "due_date": "2027-01-05", "renew_url": "https://example.com/renew/abc" }
    }
  ],
  "next_cursor": ""
}
```

- `from` and `to` are included, at most 366 days apart. Otherwise, and for an empty body: `invalid_window`. A kind you did not declare as scheduled: `unknown_kind`. A cursor from another request: `invalid_cursor`.
- `limit` is 1 to 500, 100 by default.
- `notice_key` is stable for one occurrence and **changes when the date moves**. Putting the date in the key does that. At most 200 characters.
- `customer.ref` is the same id that membership verification returns as `customer_id`. Sensitive values depend on it.
- Leave out customers without a usable phone and those who must not be contacted.
- Only declared variables, at most 1,024 characters each.

## `POST /v1/notices/check`

`{"notice_keys":[...]}`, 1 to 100 → `{"results":[{"notice_key","status","variables"?}]}`. Answer every key once: `due`, `resolved` (paid, renewed, cancelled) or `unknown`. `variables` only with `due`. They replace the earlier values.

Serve both endpoints if any kind is scheduled, or an event kind has `recheck`.

## Sending an event

`POST https://<the user's Venditi address>/api/ai/conversations/notices/events`

- Header `X-Api-Key`: an API key the user creates in Venditi, in a group with write access to **ai.conversation.reply**. Keep it in an environment variable. It is not the adapter token.
- Header `Idempotency-Key`: required.
- Body: `connection_id` (the last part of the connection page's address in the portal) plus one item like those above. `anchor_date` is optional. Schema: `event-notice-push.schema.json`.

`202` with `accepted`, or `duplicate` when that `notice_key` was received before. `422`: fix the request. `409`: something is not switched on in the portal. `503`: try again with the same key.

**This sends a real WhatsApp message to the customer.** Never call it as a test without the user's yes and a number they own.

## Codes the adapter may use

`unknown_kind`, `invalid_window`, `invalid_cursor`, `invalid_request`, `not_authorized`, `backend_error`.
