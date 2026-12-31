---
name: build-venditi-adapter
description: "Build, extend or repair a custom adapter: the HTTP service a company hosts so that Venditi.AI agents can use its own system (ERP, billing, orders, memberships, product catalog). Works in the project's own language and framework, one tool family at a time (sales, collections, fulfillment, membership, plus notices), with the published JSON Schemas and tests that call the running adapter. Use when the user wants to connect their own system to Venditi, add an operation to an adapter, or fix a failed connection test or a response that does not match the spec. Not for systems Venditi already connects to, such as Shopify or WooCommerce, for the web chat (install-web-chat), for loans with instalments, or for calling Venditi's own API in general."
---

> **Venditi tools in Claude:** if a tool named here is not listed, run it with `portal_read` (reads) or `portal_write` (changes), passing `tool` and `args`. `portal_describe` shows its arguments.

# Build a Venditi adapter

A custom adapter is a small HTTP service in front of the user's system. Venditi calls it with a bearer token, and agents answer customers with what it returns. Venditi reads answers strictly: **one field that is not in the schema makes the whole response fail.** Work from the bundled schemas, not from memory.

## Hard rules

- **Never ask for the token in the chat, print it or write it into code.** The adapter and its tests read it where the project keeps its other secrets.
- **Never invent business data or rules.** If the system has no payment link, delivery estimate or cancellation, do not declare that operation. The agent then does not offer it.
- **Never test writes on real customers' records.** Use a test system, or records the user names as test data.
- **Do not deploy, or change the user's production data or database structure, unless they ask.**

## 1. Agree on the scope

Look at the project first: language, framework, how it reads the system's data, how it handles secrets, whether an adapter already exists (search for `/v1/describe`). Then ask only what the code cannot tell you:

1. Which family first?

| Family | The agent can | Reference |
| --- | --- | --- |
| Sales | Search products, price a cart, check out | [references/sales.md](references/sales.md) |
| Collections | List open invoices, explain how to pay, send a payment link | [references/collections.md](references/collections.md) |
| Fulfillment | Say where an order is, change or cancel it, record a return | [references/fulfillment.md](references/fulfillment.md) |
| Membership | Verify a member, complete their registration, manage covered people | [references/membership.md](references/membership.md) |

2. Which optional operations does their system really support?
3. Which test records may be used, and may anything be written to them?

Notices, messages sent when a date approaches or something happens, come after one of these families works: [references/notices.md](references/notices.md).

Loans with instalments are not covered by these schemas. If that is what the user needs, tell them to ask Venditi support.

## 2. Build the base

Read [references/protocol.md](references/protocol.md). It applies to every family. Then add to the project, in its own style:

- `GET /v1/health`, without a token
- `GET /v1/describe`, declaring only what is finished
- The token check for every other route, before anything else runs
- One error shape for every refusal, and `404` only for operations you do not serve
- A store for idempotency keys that survives a restart, if there will be writes

Extend an existing service when there is one. Do not start a second one beside it.

## 3. Build one family

1. Read that family's reference, and open the schema of each operation when you write it. They are in `references/schemas/`: one request and one response file per operation.
2. Build the mandatory operations first, all of them. A family with one missing fails the connection test.
3. Map every field from the user's system on purpose. Build the answer field by field. Never return a database row or an object from another API as it is.
4. Limit every lookup to the customer in the request. Another customer's order or invoice gets the same answer as one that does not exist.
5. Add the operations to `describe` when they work, not before.
6. Write and run its checks (step 4). Fix, and run them again.
7. Then add optional operations one by one, each with a check. Finish this family before you start another.

## 4. Check it

Write the checks in [references/checks.md](references/checks.md) as tests in the project's own test suite, with its test tools and a JSON Schema library for its language. Copy the schemas you use from `references/schemas/` into the project's test folder, unchanged. Run the tests against the running adapter on this computer, or against a test system, never against production.

**Reads first.** Keep the checks that write in a separate group that does not run by default. Before running it, tell the user which operations will run on which records, and wait for their yes.

- Run the checks after every change and before you say the work is done.
- Fix the adapter. Never loosen a schema or a check to make it pass.
- Say which checks you did not run and why, for example because a test record is missing.
- If the same check still fails after three attempts, stop and show the user the message and what you tried.

Also test what these checks cannot see: that a write really changed the system once, and that the amounts match it.

## 5. Connect it

The user does this in the portal, so the token never passes through the chat:

1. Publish the adapter at a public `https://` address, without redirects. Venditi refuses private and local addresses.
2. **Build → Integrations → Browse all → Custom adapter**: enter the address without `/v1` or a final `/`, a name and the token, and save. Saving tests the connection.
3. Switch on the toolsets, and check in the **Adapter tools** card that every tool says **Implemented**.
4. After any later change to `describe`, click **Retest connection**.

If Venditi is connected here, `ai_external_connection_current` (read-only) shows the result: `active`, `pending_test`, `error`, `credentials_invalid` or `not_configured`, with the operations declared and the time of the last test. It cannot create, change or test the connection. If the tool is missing, ask the user what the portal shows.

The connection test proves less than your checks. It sends empty requests and mostly looks for operations that are missing. An `active` connection can still give answers that Venditi rejects later.

## 6. Report

Say which operations work, which checks passed, failed or did not run, whether writes were tested and on what, and what the user must still do. Do not call it finished with skipped checks that matter. Before production, suggest that the user asks Venditi to run its own conformance suite.

Answer in the user's language.
