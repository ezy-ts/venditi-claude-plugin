# The checks

Write these as tests for every operation the adapter declares. Each answer is compared with its schema in `references/schemas/` and with the rules in the other references. The tests take the adapter's address and token from the project's own test settings, the same way the project handles its other secrets.

## Test records

Use invented customers, and do not commit personal data. Ask the user for the records you need. The most useful ones are an invoice and an order that belong to a **different** test customer: they prove that one customer cannot read another's data.

## Checks that only read

General:

- `GET /v1/health` answers without a token.
- `GET /v1/describe` matches its schema, declares every mandatory operation of each family it serves, and its modes agree with its operations.

Every declared read:

- A wrong token gets `401`.
- An empty body gets a valid answer or a proper error, never a `5xx`, `404` or `405`.
- Broken JSON gets a proper error, never a `5xx`, `404` or `405`.
- An unknown id gets the documented answer for "not found", never `404`.
- A test record gets an answer that matches the schema, with **no extra field**. Check that your library enforces `additionalProperties: false`.
- It answers within the time limit in [protocol.md](protocol.md).

Every read you do not declare answers `404`.

Where it applies:

- Another customer's invoice or order gets the same answer as one that does not exist.
- An unknown phone gets the documented empty answer, not an error.
- Dates are `YYYY-MM-DD`, amounts and currencies follow the schema, and lists keep the documented order and limit.
- Paging returns every item once.
- The sales search returns the ids that `get_product` takes.

Reads still reach the system. `verify-member` with wrong details may count as a failed attempt, so use a test member.

## Checks that write

Only against a test system, and after the user agreed. The records stay changed afterwards, so clean up in the test system.

1. **Refusals.** Each declared write refuses a wrong token and an empty body, and saves nothing.
2. **Once per key.** Send a valid write, then the same request with the same `Idempotency-Key`. The second answer is equal to the first, and what you can read back does not change again.
3. **Dry runs.** Membership operations with a dry run save nothing when `dry_run` is true.
4. **Checkout.** `confirm: false` returns the preview and creates nothing. `confirm: true` creates one order.
5. **Cart.** Another conversation does not see the cart. Send `add_to_cart` before `checkout`, in the same conversation.
6. **Echoed values.** A payment link has the requested amount and currency and an `https` address. A receipt has the requested reference. Membership answers are for the requested customer.

## What they cannot tell you

- Whether the data is right: they compare shapes and rules, not the user's books.
- Whether two equal requests at the same moment write once. Test that separately.
- Whether the adapter is reachable from outside. Run the read checks once more with the public address after publishing.
