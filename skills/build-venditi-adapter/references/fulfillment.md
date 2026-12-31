# Fulfillment: orders and deliveries

The agent says where an order is and, if your system allows it, changes the delivery, cancels an order that has not shipped or records a return request. Schemas: `schemas/fulfillment/`.

| Path, all `POST` under `/v1/fulfillment` | Name | Mandatory |
| --- | --- | --- |
| `/identify-customer` | `identify_customer` | Yes |
| `/orders` | `list_orders` | Yes |
| `/order` | `get_order` | Yes |
| `/order-status` | `order_status` (system) | Yes |
| `/backorder-eta` | `get_backorder_eta` | No |
| `/shipping-addresses` | `list_shipping_addresses` | No |
| `/delivery-change` | `change_delivery` (write) | No |
| `/cancel-order` | `cancel_order` (write) | No |
| `/returnable-items` | `list_returnable_items` | With returns |
| `/return-request` | `create_return_request` (write) | With returns |
| `/returns` | `get_return_status` | With returns |
| `/return-status` | `return_status` (system) | With returns |

## Describe

Every mode is required and must agree with the operations, in both directions. An operation without its mode fails too. The smallest valid block:

```json
"fulfillment": {
  "operations": ["identify_customer", "list_orders", "get_order"],
  "system_operations": ["order_status"],
  "tracking": { "carrier": true, "tracking_url": true, "carrier_delivery_status": false },
  "changes": { "delivery_date": false, "address": "none" },
  "cancel": "none",
  "returns": "none",
  "eta": "none",
  "timezone": "America/New_York"
}
```

| Field | Values | Goes with |
| --- | --- | --- |
| `changes.delivery_date` | `true`, `false` | `change_delivery` |
| `changes.address` | `none`, `existing_address`, `freeform` | `change_delivery`. `existing_address` also needs `list_shipping_addresses` |
| `cancel` | `none`, `before_shipment`, `before_shipment_with_refund` | `cancel_order`. The last value means your system pays the refund itself |
| `returns` | `none`, `request`, `draft` | All three return operations and `return_status` |
| `eta` | `none`, `purchase_orders` | `get_backorder_eta` |
| `tracking.tracking_url` | `true`, `false` | Needs `tracking.carrier` |
| `tracking.carrier_delivery_status` | `true`, `false` | Only with `true` may you send `in_transit`, `out_for_delivery`, `delivered` or `delivery_exception` |

## Endpoints

**identify-customer** `{"phone"}` → `{"customers":[{"id","name","matched_via"}]}`. The exact number. `matched_via` is `customer_phone` or `contact_phone`. Nobody: an empty list.

**orders** `{"customer_id","open_only","limit"}` → `{"orders":[...],"truncated":false}`. Newest first. `open_only` leaves out delivered and cancelled orders.

**order** `{"customer_id","order"}`, number or id → `{"order":{...}}`:

```json
{
  "order": {
    "order": { "id": "ord-5001", "number": "SO-5001" }, "customer_id": "C1001",
    "order_date": "2026-12-01", "status": "partially_shipped", "currency": "USD", "total": 150,
    "lines": [ { "line_id": "1", "description": "Cordless drill", "ordered": 2, "shipped": 1, "open": 1 } ],
    "shipments": [ { "id": "shp-1", "status": "shipped", "shipped_on": "2026-12-05", "carrier": "UPS",
      "tracking_number": "1Z999", "tracking_url": "https://example.com/track/1Z999" } ],
    "allowed_actions": ["change_delivery_date"]
  }
}
```

- Search only among this customer's orders. Another customer's order, or none: `order_not_found`.
- `allowed_actions` is what your system permits on this order now: `change_delivery_date`, `change_address`, `cancel`, `return`. Nothing: `[]`. The user's settings in Venditi can only narrow it.
- `cancel_refund` is what a cancellation would pay back now. Leave it out when nothing was paid.
- Statuses: `pending`, `confirmed`, `in_preparation`, `partially_shipped`, `shipped`, `cancelled`, and the four carrier ones above.

**order-status** `{"order_ids":[...]}`, at most 50 → `{"orders":[{"id","status","shipment"?}]}`. `shipment` is the latest one. Leave out ids you do not know. Venditi reads this again and again to tell customers when an order moves, so make it cheap.

**backorder-eta** `{"customer_id","order_id","line"?}` → `{"lines":[{"line_id","description","open","status","expected_date"?}]}`. Dates only from your system, never an estimate. No date at all: `eta_unknown`.

**shipping-addresses** `{"customer_id"}` → `{"addresses":[...],"default_id"?}`. Each saved address has its `id`.

**delivery-change** `{"customer_id","order_id","delivery_date"?,"address_id"?,"address"?}` → `{"change_ref","status"}`. An empty field means no change. `applied` is done, `requested` waits for your team. An address that is not the customer's: `address_not_owned`.

**cancel-order** `{"customer_id","order_id","reason"?,"refund"?}` → `{"cancelled_at","refund"?}`. `refund` is the amount the customer was shown. If you can no longer cancel for that amount: `cancel_not_allowed`.

**returnable-items** `{"customer_id","order_id"}` → `{"items":[{"item_ref","line_id","description","quantity","shipped_on"?}],"window_ends_on"?}`. Only what was shipped and not yet returned. `item_ref` comes back to you exactly as you sent it.

**return-request** `{"customer_id","order_id","items":[{"item_ref","quantity"}],"reason","note"?}` → `{"return":{...}}` with status `requested`, or `approved` if your system approves at once.

**returns** `{"customer_id","order_id"?,"return_ref"?}` → `{"returns":[...]}`. **return-status** `{"return_refs":[...]}`, at most 50 → `{"returns":[{"return_ref","status"}]}`. Statuses: `requested`, `approved`, `declined`, `received`, `closed`, `cancelled`.

## Usual codes

`needs_identity`, `order_not_found`, `order_already_shipped`, `change_not_allowed`, `address_not_owned`, `date_out_of_range`, `cancel_not_allowed`, `nothing_returnable`, `item_not_found`, `return_window_closed`, `eta_unknown`, `not_authorized`, `handoff_required`, `backend_error`. The full list is in `schemas/fulfillment/error-envelope.schema.json`.
