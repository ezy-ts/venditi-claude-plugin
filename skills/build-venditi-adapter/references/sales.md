# Sales

The agent searches products, builds a cart and checks out. Schemas: `schemas/*.schema.json`, the files not in a folder.

| Method and path | Operation | Mandatory |
| --- | --- | --- |
| `POST /v1/search-products` | `search_products` | Yes |
| `POST /v1/get-product` | `get_product` | Yes |
| `POST /v1/add-to-cart` | `add_to_cart` (write) | Yes |
| `POST /v1/get-cart` | `get_cart` | Yes |
| `POST /v1/checkout` | `checkout` (write, 15 seconds) | Yes |
| `POST /v1/check-inventory` | `check_inventory` | No |
| `POST /v1/price-cart` | `price_cart` | No |
| `POST /v1/remove-from-cart` | `remove_from_cart` (write) | No |
| `POST /v1/handoff` | `handoff` (tells your team that a person is needed) | No |
| `GET /v1/orders/{document_number}` | Payment status of an order the agent created. Not in `describe` | Recommended |
| `GET /v1/products` | Product listing. Set `catalog.sync: true` | No |

## Describe

The sales fields are at the top level of `describe`:

- `operations`: the names above.
- `cart.model`: use `append` when the adapter keeps the cart. A line that is new joins the cart, and a line already there gets **the quantity sent as its new total**, not added on top. Lines not mentioned stay. Use `storefront` when the cart lives in the online store: `add-to-cart` then returns a `checkout_link`. Avoid `replace`. Answers of `add-to-cart` and `remove-from-cart` carry the same value in `mode`.
- `checkout.kind`: what a confirmed checkout creates, `order`, `internal_order` or `checkout_link`. `checkout.returns` is `document_number` when it gives an order number.
- `pricing.requires_identity`: prices depend on who the customer is.
- `catalog.sync`: you serve `GET /v1/products`. `catalog.incremental`: it accepts `updated_since`.

## Results

Every answer has `success`. When it is `false`, `outcome` says why, with a code from the schema such as `item_not_found`, `out_of_stock` or `cart_empty`. When it is `true`, leave `outcome` out. A `422` with the error body is equally valid.

`message` may reach the customer.

## Products

A product is one open object, the same in search, detail and listing. The schemas accept any field, and **Venditi reads these**:

| Field | Type | Notes |
| --- | --- | --- |
| `id` | text | Required, stable. `get-product` and cart lines accept it |
| `name` | text | Required |
| `price` | number | Leave out when the price is on request. Never `0` |
| `currency` | text | Three letters, for example `USD` |
| `reference_price`, `on_sale` | number, boolean | The price before a discount. Send both, only when it is higher than `price` |
| `description`, `sku`, `category` | text | |
| `tags` | list of texts | |
| `in_stock`, `stock` | boolean, number | Leave out `stock` when nobody counts it |
| `attributes` | list of `{"label", "value", "purpose"}` | Both `label` and `value` are texts and required. `purpose` is an optional hint about when to mention it. Set `supports_attributes: true` in `describe` |
| `images` | list of `{"url", "alt_text", "position"}` | Public `https://` addresses |
| `options` | list of `{"label", "values"}` | What the customer can choose, such as size |
| `variants` | list of objects | See below |
| `updated_at` | timestamp | Used by the listing |
| `deleted` | boolean | Listing only: `{"id": "p-1", "deleted": true}` takes the product out |

A variant has `id`, `name`, `options` (label to value), `price`, `in_stock` and, when it has one, `sku`:

```json
{ "id": "p-1~M", "name": "Work jacket (M)", "options": { "Size": "M" }, "price": 75, "in_stock": true }
```

The agent puts the variant's `id` in the cart line, so every operation must accept it. In search results, list variants only for products with 12 or fewer. The agent reads the rest from `get-product`.

Do not send costs, margins, supplier names or internal notes: the agent can read everything in this object.

## Cart and checkout

- Keep one cart per conversation: `X-Tenant-Id` together with `X-Channel-Conversation-ID`. A new conversation starts empty.
- Work out prices in the adapter from your own system. Never trust a price that arrives in a cart line.
- `checkout` with `"confirm": false` is a preview and creates nothing:

```json
{
  "success": false,
  "outcome": "not_confirmed",
  "result": {
    "kind": "preview",
    "preview": { "cart": { "lines": [ { "id": "p-1", "name": "Cordless drill", "quantity": 1, "unit_price": 75 } ], "currency": "USD", "total": 75 } }
  }
}
```

- `"confirm": true` creates what you declared. `result.kind` equals `checkout.kind`, and exactly one result object is present: `order`, `internal_order` or `link` (for `checkout_link`).

```json
{
  "success": true,
  "result": { "kind": "internal_order", "internal_order": { "document_number": "SO-5001", "status": "pending" } }
}
```

Leave out `engagement_outcome`, `preview_proof`, `appointment_confirmation` and `missing_details`. The schema has them, but an adapter does not need them.

## Payment status

Venditi asks `GET /v1/orders/{document_number}` for about two weeks after a checkout:

```json
{ "document_number": "SO-5001", "status": "paid", "total": 75, "currency": "USD", "paid_at": "2026-12-20T15:04:05Z" }
```

`status` is `pending`, `completed`, `paid`, `cancelled` or `refunded`. Only `paid` counts as a sale. Leave `paid_at` out until the order is paid. Without this endpoint, sales are not tracked. Do not answer `404` for an order that exists.

## Product listing

`GET /v1/products?limit=100&cursor=...&updated_since=...` answers `{"items": [...], "next_cursor": ""}`.

- `limit` defaults to 100 and is at most 250. An empty `next_cursor` ends the list.
- Keep a stable order, so that no product is repeated or missed between pages.
- `updated_since` is a timestamp: return what changed since then. Venditi asks about every five minutes.
