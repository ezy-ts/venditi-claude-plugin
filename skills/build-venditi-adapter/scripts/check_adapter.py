#!/usr/bin/env python3
"""Check a running Venditi custom adapter against the published protocol.

Read-only by default: no operation that writes is called unless you pass
--allow-writes, and then real writes are sent only for the entries you list
under "writes" in the fixtures file.

  export VENDITI_ADAPTER_TOKEN=...        (never pass the token as an argument)
  python3 check_adapter.py --url http://localhost:8080
  python3 check_adapter.py --url http://localhost:8080 --fixtures fixtures.json
  python3 check_adapter.py --url http://localhost:8080 --fixtures fixtures.json --allow-writes
  python3 check_adapter.py --print-fixtures > fixtures.json

Exit code: 0 no failures, 1 at least one failure, 2 the check could not run.
Python 3.9 or later, standard library only.
"""
import argparse
import datetime as dt
import http.client
import json
import os
import re
import ssl
import sys
import time
import urllib.parse
import uuid
from pathlib import Path

SCHEMAS = Path(__file__).resolve().parent.parent / "references" / "schemas"
READ_SECONDS, WRITE_SECONDS = 8, 15
MAX_BODY, MAX_PDF = 1 << 20, 10 << 20
UNKNOWN_ID = "venditi-checker-unknown"
UNKNOWN_PHONE = "+15005550199"
LOOPBACK = {"localhost", "127.0.0.1", "::1"}


class Op:
    """One endpoint. `write` marks everything that may change the user's system."""

    def __init__(self, family, name, path, response, write=False, mandatory=False,
                 system=False, method="POST", seconds=READ_SECONDS, dry_run=False, keyed=True):
        self.family, self.name, self.path, self.response = family, name, path, response
        self.write, self.mandatory, self.system, self.method = write, mandatory, system, method
        self.seconds, self.dry_run, self.keyed = seconds, dry_run, keyed

    @property
    def id(self):
        return f"{self.family}.{self.name}"


def build_operations():
    ops = []

    def add(family, name, path, response, **kw):
        prefix = "/v1/" if family == "sales" else f"/v1/{family}/"
        schema = response if family == "sales" else f"{family}/{response}"
        ops.append(Op(family, name, prefix + path, schema, **kw))

    m, w = {"mandatory": True}, {"write": True}
    add("sales", "search_products", "search-products", "search-products-response", **m)
    add("sales", "get_product", "get-product", "get-product-response", **m)
    add("sales", "add_to_cart", "add-to-cart", "add-to-cart-response", **m, **w)
    add("sales", "get_cart", "get-cart", "get-cart-response", **m)
    add("sales", "checkout", "checkout", "checkout-response", **m, **w, seconds=WRITE_SECONDS)
    add("sales", "check_inventory", "check-inventory", "check-inventory-response")
    add("sales", "price_cart", "price-cart", "price-cart-response")
    add("sales", "remove_from_cart", "remove-from-cart", "remove-from-cart-response", **w)
    # A handoff reaches a person, so it counts as a write here; Venditi sends it without a key.
    add("sales", "handoff", "handoff", "handoff-response", **w, keyed=False)

    s = {"system": True}
    add("collections", "identify_customer", "identify-customer", "identify-customer-response", **m)
    add("collections", "list_open_invoices", "open-invoices", "open-invoices-response", **m)
    add("collections", "get_invoice", "invoice", "invoice-response", **m)
    add("collections", "get_payment_options", "payment-options", "payment-options-response", **m)
    add("collections", "create_payment_link", "payment-link", "payment-link-response", **w)
    add("collections", "send_invoice_document", "invoices/{invoice_id}/document", None, method="GET")
    add("collections", "get_receivable_status", "receivable-status", "receivable-status-response", **m, **s)
    add("collections", "list_due_receivables", "due-receivables", "due-receivables-response", **s)
    add("collections", "record_receipt", "receipts", "receipt-response", **s, **w)

    fw = {"write": True, "seconds": WRITE_SECONDS}
    add("fulfillment", "identify_customer", "identify-customer", "identify-customer-response", **m)
    add("fulfillment", "list_orders", "orders", "orders-response", **m)
    add("fulfillment", "get_order", "order", "order-response", **m)
    add("fulfillment", "get_backorder_eta", "backorder-eta", "backorder-eta-response")
    add("fulfillment", "list_shipping_addresses", "shipping-addresses", "shipping-addresses-response")
    add("fulfillment", "change_delivery", "delivery-change", "delivery-change-response", **fw)
    add("fulfillment", "cancel_order", "cancel-order", "cancel-order-response", **fw)
    add("fulfillment", "list_returnable_items", "returnable-items", "returnable-items-response")
    add("fulfillment", "create_return_request", "return-request", "return-request-response", **fw)
    add("fulfillment", "get_return_status", "returns", "returns-response")
    add("fulfillment", "order_status", "order-status", "order-status-response", **m, **s)
    add("fulfillment", "return_status", "return-status", "return-status-response", **s)

    add("membership", "identify_member", "identify-member", "identify-member-response", **m)
    add("membership", "verify_member", "verify-member", "verify-member-response", **m)
    add("membership", "get_onboarding_status", "onboarding-status", "onboarding-status-response", **m)
    add("membership", "save_onboarding_profile", "onboarding-profile", "onboarding-profile-response", **m, **fw, dry_run=True)
    add("membership", "complete_onboarding", "complete-onboarding", "complete-onboarding-response", **m, **fw)
    add("membership", "list_members", "members", "members-response")
    add("membership", "add_member", "add-member", "add-member-response", **fw, dry_run=True)
    add("membership", "update_member", "members/update", "update-member-response", **fw, dry_run=True)
    add("membership", "remove_member", "members/remove", "remove-member-response", **fw, dry_run=True)
    add("membership", "get_subscription", "subscription", "subscription-response")
    add("membership", "list_payments", "payments", "payments-response")
    add("membership", "get_benefits", "benefits", "benefits-response")
    add("membership", "get_usage", "usage", "usage-response")

    add("notices", "list_due_notices", "due", "due-response")
    add("notices", "check_notices", "check", "check-response")
    return {op.id: op for op in ops}


OPS = build_operations()
FAMILIES = ("sales", "collections", "fulfillment", "membership", "notices")

FIXTURES = {
    "_help": "Use test records only. Delete the families you do not serve. 'writes' is used only with --allow-writes "
             "and every entry there is really performed.",
    "sales": {"query": "drill", "product_id": "", "document_number": ""},
    "collections": {"phone": "+15550101234", "customer_id": "", "invoice": "", "other_customer_invoice": ""},
    "fulfillment": {"phone": "+15550101234", "customer_id": "", "order": "", "other_customer_order": ""},
    "membership": {"phone": "+15550101234", "customer_id": "", "document_id": "", "date_of_birth": ""},
    "writes": [
        {"operation": "collections.create_payment_link",
         "body": {"customer_id": "", "invoice_id": "", "amount": 1, "currency": "USD"}}
    ],
}


# --- JSON and JSON Schema ----------------------------------------------------

def parse_json(raw):
    def refuse(value):
        raise ValueError(f"{value} is not valid JSON")
    return json.loads(raw.decode("utf-8"), parse_constant=refuse)


KEYWORDS = {"$defs", "$id", "$ref", "$schema", "additionalProperties", "description", "enum",
            "items", "properties", "required", "title", "type"}
TYPES = {
    "string": lambda v: isinstance(v, str),
    "boolean": lambda v: isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "array": lambda v: isinstance(v, list),
    "object": lambda v: isinstance(v, dict),
    "null": lambda v: v is None,
}


class Schema:
    """The part of JSON Schema the bundled files use. Any other keyword stops the run."""
    cache = {}

    def __init__(self, name):
        self.root = json.loads((SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8"))

    @classmethod
    def load(cls, name):
        if name not in cls.cache:
            cls.cache[name] = cls(name)
        return cls.cache[name]

    def check(self, value):
        """Returns (errors, warnings), each a list of 'path: problem'."""
        errors, warnings = [], []
        self._walk(self.root, value, "$", errors, warnings)
        return errors, warnings

    def _walk(self, node, value, path, errors, warnings):
        unknown = set(node) - KEYWORDS
        if unknown:
            raise RuntimeError(f"schema keyword not supported by this checker: {sorted(unknown)}")
        if "$ref" in node:
            return self._walk(self.root["$defs"][node["$ref"].rsplit("/", 1)[1]], value, path, errors, warnings)
        kinds = node.get("type")
        if kinds:
            kinds = [kinds] if isinstance(kinds, str) else kinds
            if not any(TYPES[k](value) for k in kinds):
                errors.append(f"{path}: must be {' or '.join(kinds)}, got {type_name(value)}")
                return
        if "enum" in node and value not in node["enum"]:
            errors.append(f"{path}: {value!r} is not one of {', '.join(map(repr, node['enum']))}")
        if isinstance(value, dict):
            props, extra = node.get("properties", {}), node.get("additionalProperties", True)
            required = node.get("required", [])
            for key in required:
                if key not in value:
                    errors.append(f"{path}.{key}: is required")
            for key, item in value.items():
                where = f"{path}.{key}"
                if key in props:
                    if item is None and key not in required and props[key].get("type") not in ("array", "object"):
                        warnings.append(f"{where}: is null; leave an optional field out instead")
                        continue
                    self._walk(props[key], item, where, errors, warnings)
                elif extra is False:
                    errors.append(f"{where}: field not in the schema (Venditi rejects the whole response)")
                elif isinstance(extra, dict):
                    self._walk(extra, item, where, errors, warnings)
        elif isinstance(value, list) and "items" in node:
            for i, item in enumerate(value):
                self._walk(node["items"], item, f"{path}[{i}]", errors, warnings)


def type_name(value):
    if value is None:
        return "null"
    for name in ("boolean", "integer", "number", "string", "array", "object"):
        if TYPES[name](value):
            return name
    return type(value).__name__


def without_nulls(node):
    """The value as the rules read it: a null optional field counts as left out."""
    if isinstance(node, dict):
        return {k: without_nulls(v) for k, v in node.items() if v is not None}
    return [without_nulls(v) for v in node] if isinstance(node, list) else node


# --- small value rules -------------------------------------------------------

def is_date(value):
    try:
        return bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", value)) and bool(dt.date.fromisoformat(value))
    except (TypeError, ValueError):
        return False


def is_timestamp(value):
    if not isinstance(value, str) or not re.fullmatch(
            r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|[+-]\d\d:\d\d)", value):
        return False
    return is_date(value[:10])


def is_url(value, schemes=("http", "https")):
    try:
        parts = urllib.parse.urlsplit(value)
        return parts.scheme in schemes and bool(parts.netloc)
    except (TypeError, ValueError, AttributeError):
        return False


def is_phone(value):
    return isinstance(value, str) and bool(re.fullmatch(r"\+[1-9]\d{6,14}", value))


DATE_FIELDS = {"issue_date", "due_date", "order_date", "expected_delivery", "shipped_on", "estimated_delivery",
               "valid_until", "covered_until", "activates_on", "starts_on", "grace_until", "period_start",
               "period_end", "last_used_on", "anchor_date", "window_ends_on", "expected_date", "date"}
TIME_FIELDS = {"completed_at", "cancelled_at", "expires_at", "created_at"}


def value_problems(node, path="$"):
    """Dates, timestamps and currency codes, which the schemas only call strings."""
    out = []
    if isinstance(node, dict):
        for key, value in node.items():
            where = f"{path}.{key}"
            if key in ("answers", "variables", "attributes"):
                continue
            if isinstance(value, str) and value:
                if key in DATE_FIELDS and not is_date(value):
                    out.append(f"{where}: must be a YYYY-MM-DD date")
                elif key in TIME_FIELDS and not is_timestamp(value):
                    out.append(f"{where}: must be an RFC 3339 timestamp")
                elif key == "currency" and not re.fullmatch(r"[A-Z]{3}", value):
                    out.append(f"{where}: must be an ISO 4217 code such as USD")
            else:
                out += value_problems(value, where)
    elif isinstance(node, list):
        for i, value in enumerate(node):
            out += value_problems(value, f"{path}[{i}]")
    return out


# --- HTTP ---------------------------------------------------------------------

class WriteBlocked(Exception):
    pass


class Reply:
    def __init__(self, status=0, headers=None, raw=b"", seconds=0.0, error=""):
        self.status, self.headers, self.raw = status, headers or {}, raw
        self.seconds, self.error = seconds, error
        self.body, self.json_error = None, ""
        if raw and not error:
            try:
                self.body = parse_json(raw)
            except ValueError as exc:
                self.json_error = str(exc)

    @property
    def ok(self):
        return 200 <= self.status < 300

    @property
    def code(self):
        error = self.body.get("error") if isinstance(self.body, dict) else None
        return error.get("code", "") if isinstance(error, dict) else ""


class Client:
    def __init__(self, base, token, allow_writes):
        parts = urllib.parse.urlsplit(base)
        self.scheme, self.host, self.port = parts.scheme, parts.hostname, parts.port
        self.prefix = parts.path.rstrip("/")
        self.token, self.allow_writes = token, allow_writes
        self.conversation = f"venditi-checker-{uuid.uuid4()}"
        self.reads = self.writes = 0

    def send(self, method, path, body=None, *, write=False, token="", key="", probe=False,
             raw=None, seconds=READ_SECONDS, limit=MAX_BODY):
        # The only place a request leaves the program, so the only guard needed.
        route = path.split("?")[0]
        if write or any(op.write and op.path == route for op in OPS.values()):
            if not self.allow_writes:
                raise WriteBlocked(path)
            self.writes += 1
        else:
            self.reads += 1
        headers = {"Accept": "application/json", "User-Agent": "venditi-adapter-checker/1.0",
                   "X-Correlation-ID": str(uuid.uuid4()), "Connection": "close"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if key:
            headers["Idempotency-Key"] = headers["X-Idempotency-Key"] = key
        if probe:
            headers["X-Venditi-Probe"] = "connection-test"
        else:
            headers.update({"X-Tenant-Id": "00000000-0000-4000-8000-000000000000", "X-Channel-Type": "webchat",
                            "X-Channel-Conversation-ID": self.conversation})
        data = raw
        if data is None and body is not None:
            data = json.dumps(body).encode()
        if data is not None:
            headers["Content-Type"] = "application/json"
        started = time.monotonic()
        if self.scheme == "https":
            conn = http.client.HTTPSConnection(self.host, self.port, timeout=seconds,
                                               context=ssl.create_default_context())
        else:
            conn = http.client.HTTPConnection(self.host, self.port, timeout=seconds)
        try:
            conn.request(method, self.prefix + path, body=data, headers=headers)
            resp = conn.getresponse()
            chunks, size = [], 0
            while size <= limit:
                if time.monotonic() - started > seconds:
                    raise TimeoutError
                chunk = resp.read1(65536)
                if not chunk:
                    break
                chunks.append(chunk)
                size += len(chunk)
            took = time.monotonic() - started
            head = {k.lower(): v for k, v in resp.getheaders()}
            error = ""
            if size > limit:
                error = f"response is larger than {limit >> 20} MiB"
            elif 300 <= resp.status < 400:
                error = f"redirects ({resp.status}); Venditi refuses redirects"
            elif took > seconds:
                error = f"took {took:.1f}s; the limit is {seconds}s"
            return Reply(resp.status, head, b"".join(chunks), took, error)
        except TimeoutError:
            return Reply(error=f"no complete answer within {seconds}s")
        except (OSError, http.client.HTTPException) as exc:
            return Reply(error=f"connection failed ({type(exc).__name__})")
        finally:
            conn.close()


# --- the checks ---------------------------------------------------------------

class Checker:
    def __init__(self, client, fixtures, families, out):
        self.c, self.fx, self.only, self.out = client, fixtures, families, out
        self.results, self.describe = [], {}
        self.declared, self.described = set(), False

    # reporting
    def add(self, level, name, detail=""):
        detail = detail.replace(self.c.token, "[token]") if self.c.token else detail
        self.results.append({"level": level, "check": name, "detail": detail})
        if self.out:
            print(f"{level:<4}  {name}" + (f"\n        {detail}" if detail else ""))

    def verdict(self, name, problems, warnings=()):
        if problems:
            shown = problems[:6] + ([f"and {len(problems) - 6} more"] if len(problems) > 6 else [])
            self.add("FAIL", name, "\n        ".join(shown))
        else:
            self.add("PASS", name)
        for text in warnings:
            self.add("WARN", name, text)
        return not problems

    # requests
    def call(self, op, body=None, **kw):
        kw.setdefault("token", self.c.token)
        path = op.path
        if op.method == "GET":
            args = dict(body or {})
            path = path.replace("{invoice_id}", urllib.parse.quote(args.pop("invoice_id", "probe"), safe=""))
            if args:
                path += "?" + urllib.parse.urlencode(args)
            return self.c.send("GET", path, seconds=op.seconds, limit=MAX_PDF, **kw)
        return self.c.send("POST", path, {} if body is None else body, write=op.write, seconds=op.seconds, **kw)

    def envelope(self, op_family, reply):
        """Problems of an error answer: right status class, right body, known code."""
        if reply.error:
            return [reply.error]
        if reply.status in (404, 405):
            return [f"answered {reply.status}; Venditi reads 404 and 405 as 'operation not implemented'"]
        if not 400 <= reply.status < 500:
            return [f"answered {reply.status}; expected a 4xx with an error body"]
        if reply.json_error or reply.body is None:
            return [f"answered {reply.status} without a JSON error body"]
        name = "error-envelope" if op_family == "sales" else f"{op_family}/error-envelope"
        return Schema.load(name).check(reply.body)[0]

    def success(self, op, reply, rules=None):
        """(problems, warnings) of a 2xx answer: schema, value formats, then the rules function."""
        if reply.error:
            return [reply.error], []
        if not reply.ok:
            return [f"answered {reply.status} {reply.code}".strip()], []
        if reply.json_error or reply.body is None:
            return ["the body is not one JSON value"], []
        errors, warnings = Schema.load(op.response).check(reply.body)
        if not errors:
            errors = value_problems(reply.body) + list(rules(without_nulls(reply.body)) if rules else [])
        return errors, warnings

    def read(self, op_id, body, title, rules=None):
        """Calls a declared read with test data; returns the body when it conforms."""
        op = OPS[op_id]
        if op_id not in self.declared:
            return None
        reply = self.call(op, body)
        problems, warnings = self.success(op, reply, rules)
        return reply.body if self.verdict(f"{op_id}: {title}", problems, warnings) else None

    def refused(self, op_id, body, title, codes):
        """Expects a typed refusal with one of `codes`."""
        if op_id not in self.declared:
            return
        op = OPS[op_id]
        reply = self.call(op, body)
        problems = [f"answered {reply.status}; expected a refusal ({' or '.join(codes)})"] if reply.ok \
            else self.envelope(op.family, reply)
        if not problems and reply.code not in codes:
            problems = [f"answered {reply.code!r}; expected {' or '.join(codes)}"]
        self.verdict(f"{op_id}: {title}", problems)

    # general
    def run(self):
        if not self.health_and_describe():
            return
        self.described = True
        self.declarations()
        for family in FAMILIES:
            if self.wants(family):
                self.probes(family)
                getattr(self, family)()
        self.write_checks()

    def wants(self, family):
        return any(i.startswith(family + ".") for i in self.declared) and (not self.only or family in self.only)

    def health_and_describe(self):
        reply = self.c.send("GET", "/v1/health")
        if reply.error.startswith("connection failed"):
            self.add("FAIL", "connection", reply.error)
            return False
        problems = [reply.error] if reply.error else []
        if not problems and reply.status != 200:
            problems = [f"answered {reply.status}; health must answer 200 without a token"]
        if not problems:
            problems = Schema.load("health-response").check(reply.body)[0] or \
                ([] if reply.body["status"].lower() == "ok" else ['status must be "ok"'])
        self.verdict("health answers without a token", problems)

        for label, token in (("no token", ""), ("a wrong token", "wrong-" + uuid.uuid4().hex)):
            reply = self.c.send("GET", "/v1/describe", token=token)
            self.verdict(f"describe refuses {label}", self.unauthorized(reply))

        reply = self.c.send("GET", "/v1/describe", token=self.c.token)
        if reply.status == 401:
            self.add("FAIL", "describe accepts your token", "answered 401; check the token in the environment variable")
            return False
        if reply.error or not reply.ok or not isinstance(reply.body, dict):
            self.add("FAIL", "describe answers", reply.error or f"answered {reply.status} without a JSON object")
            return False
        errors, warnings = Schema.load("describe-response").check(reply.body)
        self.describe = without_nulls(reply.body)
        if self.verdict("describe matches its schema", errors, warnings):
            return True
        self.add("SKIP", "all other checks", "they need a valid describe; fix it and run again")
        return False

    @staticmethod
    def unauthorized(reply):
        if reply.error:
            return [reply.error]
        return [] if reply.status == 401 else [f"answered {reply.status}; expected 401"]

    def declarations(self):
        d, blocks = self.describe, {}
        blocks["sales"] = d["operations"]
        for family in ("collections", "fulfillment", "membership"):
            if family in d:
                blocks[family] = d[family]["operations"] + d[family].get("system_operations", [])
        if not d["operations"] and not any(f in d for f in ("collections", "fulfillment", "membership")):
            self.add("FAIL", "describe declares a toolset",
                     "declare sales operations or a collections, fulfillment or membership block")
        for family, names in blocks.items():
            if not names and family == "sales":
                continue
            problems = []
            for name in sorted({n for n in names if names.count(n) > 1}):
                problems.append(f"{name} is declared twice")
            for name in names:
                op = OPS.get(f"{family}.{name}")
                if op is None:
                    problems.append(f"unknown operation {name!r}")
                elif family != "sales":
                    listed = name in d[family].get("system_operations", [])
                    if listed != op.system:
                        problems.append(f"{name} belongs in {'system_operations' if op.system else 'operations'}")
                self.declared.add(f"{family}.{name}")
            for op in OPS.values():
                if op.family == family and op.mandatory and op.name not in names:
                    problems.append(f"mandatory operation {op.name} is missing")
            problems += getattr(self, f"{family}_modes", lambda _block, _names: [])(d.get(family), set(names))
            problems += self.zone(d.get(family)) if family != "sales" else []
            self.verdict(f"describe: {family} block is consistent", problems)
        self.declared &= set(OPS)
        if "notices" in d:
            self.verdict("describe: notices block is consistent", self.notices_modes(d["notices"]))
            if not any(f in d for f in ("collections", "fulfillment", "membership")) and not d["operations"]:
                self.add("FAIL", "notices need a toolset", "notices alone are not enough")
            kinds = d["notices"]["kinds"]
            if any(k["mode"] == "scheduled" or k.get("recheck") for k in kinds):
                self.declared |= {"notices.list_due_notices", "notices.check_notices"}

    @staticmethod
    def zone(block):
        name = (block or {}).get("timezone", "")
        if not name:
            return []
        try:
            import zoneinfo
            if not zoneinfo.available_timezones():
                return []
            return [] if name in zoneinfo.available_timezones() else [f"timezone {name!r} is not an IANA zone"]
        except ImportError:
            return []

    @staticmethod
    def collections_modes(b, names):
        out, pay = [], b["payment"]
        if not pay["kinds"]:
            out.append("payment.kinds needs at least one kind")
        out += [f"unknown payment kind {k!r}" for k in pay["kinds"] if k not in ("bank_transfer", "payment_link")]
        if "payment_link" in pay["kinds"] and "create_payment_link" not in names:
            out.append("payment kind payment_link requires create_payment_link")
        if pay.get("records_receipts", False) != ("record_receipt" in names):
            out.append("payment.records_receipts must be true exactly when record_receipt is declared")
        if pay["confirms_payment"] or pay["settles_invoice"]:
            out.append("payment.confirms_payment and payment.settles_invoice must be false")
        if b["reminders"]["due_scan"] and "list_due_receivables" not in names:
            out.append("reminders.due_scan requires list_due_receivables")
        out += [f"unknown reminders.contact_sources value {s!r}" for s in b["reminders"].get("contact_sources", [])
                if s not in ("customer_phone", "contact_phone")]
        if "documents" in b and b["documents"]["invoice_pdf"] != ("send_invoice_document" in names):
            out.append("documents.invoice_pdf must be true exactly when send_invoice_document is declared")
        return out

    @staticmethod
    def fulfillment_modes(b, names):
        out, allowed = [], {"cancel": ("none", "before_shipment", "before_shipment_with_refund"),
                            "returns": ("none", "request", "draft"), "eta": ("none", "purchase_orders")}
        out += [f"{k} {b[k]!r} is not one of {', '.join(v)}" for k, v in allowed.items() if b[k] not in v]
        address = b["changes"]["address"]
        if address not in ("none", "existing_address", "freeform"):
            out.append(f"changes.address {address!r} is not one of none, existing_address, freeform")
        if b["tracking"]["tracking_url"] and not b["tracking"]["carrier"]:
            out.append("tracking.tracking_url requires tracking.carrier")
        returns = b["returns"] != "none"
        for on, op, mode in (
                (b["changes"]["delivery_date"] or address != "none", "change_delivery", "a delivery change"),
                (address == "existing_address", "list_shipping_addresses", "changes.address existing_address"),
                (b["cancel"] != "none", "cancel_order", "cancel"),
                (returns, "list_returnable_items", "returns"), (returns, "create_return_request", "returns"),
                (returns, "get_return_status", "returns"), (returns, "return_status", "returns"),
                (b["eta"] != "none", "get_backorder_eta", "eta")):
            if on and op not in names:
                out.append(f"{mode} requires operation {op}")
            if op in names and not on:
                out.append(f"operation {op} requires {mode}")
        return out

    @staticmethod
    def membership_modes(b, names):
        out = []
        if not b["verification_factors"]:
            out.append("verification_factors needs at least one factor")
        out += [f"unknown verification factor {f!r}" for f in b["verification_factors"]
                if f not in ("document_id", "date_of_birth")]
        out += [f"{op} requires list_members" for op in ("add_member", "remove_member")
                if op in names and "list_members" not in names]
        return out

    @staticmethod
    def notices_modes(b):
        out, slug = [], re.compile(r"[a-z][a-z0-9_]{0,39}")
        if not re.fullmatch(r"1(\.\d+)?", b["version"]):
            out.append('version must be "1" or "1.x"')
        kinds = [k["kind"] for k in b["kinds"]]
        if not 1 <= len(kinds) <= 20 or len(set(kinds)) != len(kinds):
            out.append("declare 1 to 20 kinds with unique names")
        for k in b["kinds"]:
            name, keys = k["kind"], [v["key"] for v in k.get("variables", [])]
            out += [f"{name}: {s!r} is not a valid key" for s in [name] + keys if not slug.fullmatch(s)]
            if len(keys) > 20 or len(set(keys)) != len(keys):
                out.append(f"{name}: at most 20 variables with unique keys")
            offsets = k.get("default_offsets_days", [])
            if k["mode"] == "event":
                if k.get("anchor") or k.get("anchor_type") or offsets:
                    out.append(f"{name}: an event kind has no anchor, anchor_type or default_offsets_days")
                continue
            if not slug.fullmatch(k.get("anchor", "")) or k.get("anchor_type") != "date":
                out.append(f'{name}: a scheduled kind needs an anchor and anchor_type "date"')
            if not 1 <= len(offsets) <= 6 or len(set(offsets)) != len(offsets) or \
                    any(not -30 <= o <= 120 for o in offsets):
                out.append(f"{name}: default_offsets_days needs 1 to 6 distinct days between -30 and 120")
        return out

    # every declared read, with the empty body of Venditi's connection test
    def probes(self, family):
        for op in [o for o in OPS.values() if o.family == family]:
            if op.write:
                continue
            if op.id not in self.declared:
                if family != "notices":
                    reply = self.call(op, probe=True)
                    if reply.status != 404:
                        self.add("WARN", f"{op.id}: not declared",
                                 f"answered {reply.status or reply.error}; an operation you do not declare must answer 404")
                continue
            self.verdict(f"{op.id}: refuses a wrong token",
                         self.unauthorized(self.call(op, token="wrong-" + uuid.uuid4().hex)))
            self.verdict(f"{op.id}: answers the empty connection-test request", self.probe_problems(op))
            if op.method == "POST":
                reply = self.call(op, raw=b'{"broken":')
                bad = [reply.error] if reply.error else []
                if not bad and reply.status >= 500:
                    bad = [f"answered {reply.status}; invalid input must never produce a 5xx"]
                if not bad and reply.status in (404, 405):
                    bad = self.envelope(family, reply)
                self.verdict(f"{op.id}: refuses broken JSON", bad)

    def probe_problems(self, op, key=""):
        reply = self.call(op, probe=True, key=key)
        if reply.error or not reply.ok:
            return self.envelope(op.family, reply)
        if op.response is None:
            return [f"answered {reply.status} for an unknown document"]
        return self.success(op, reply)[0]

    def data(self, family, *keys):
        """The family's fixtures, or None (and a SKIP line) when one of `keys` is missing."""
        values = self.fx.get(family) or {}
        missing = [k for k in keys if not values.get(k)]
        if missing:
            self.add("SKIP", f"{family}: checks with test data", f"fixtures need {family}.{', '.join(missing)}")
            return None
        return values

    # families
    def sales(self):
        fx = self.fx.get("sales") or {}

        def envelope(b):
            if b["success"] and b.get("outcome"):
                return ["outcome must be empty when success is true"]
            return [] if b["success"] or b.get("outcome") else ["outcome must say why success is false"]

        self.read("sales.get_cart", {}, "a new conversation has an empty cart",
                  lambda b: envelope(b) + (["the cart of a new conversation is not empty; keep carts per conversation"]
                                           if (b.get("cart") or {}).get("lines") else []))
        if fx.get("query"):
            body = self.read("sales.search_products", {"query": fx["query"], "limit": 5}, "finds products",
                             lambda b: envelope(b) + ([] if b["items"] else ["no product found for the test query"]))
            if body and any(not i.get("id") for i in body["items"]):
                self.add("WARN", "sales.search_products: product ids", "every item should carry the id get_product takes")
        else:
            self.add("SKIP", "sales: product search", "fixtures need sales.query")
        if fx.get("product_id"):
            pid = fx["product_id"]
            self.read("sales.get_product", {"product_id": pid}, "returns the test product",
                      lambda b: envelope(b) + ([] if b["success"] else ["the test product was not returned"]))
            self.read("sales.check_inventory", {"product_id": pid}, "returns its stock", envelope)
            self.read("sales.price_cart", {"lines": [{"id": pid, "name": "test", "quantity": 1}]}, "prices one line",
                      lambda b: envelope(b) + ([] if len(b["lines"]) == 1 else ["one line in, one line out"]))
        else:
            self.add("SKIP", "sales: product, stock and price", "fixtures need sales.product_id")
        if "sales.get_product" in self.declared:
            reply = self.call(OPS["sales.get_product"], {"product_id": UNKNOWN_ID})
            if reply.ok:
                problems = self.success(OPS["sales.get_product"], reply, envelope)[0]
                if not problems and reply.body.get("outcome") != "item_not_found":
                    problems = ["expected item_not_found"]
            else:
                problems = self.envelope("sales", reply) or \
                    ([] if reply.code == "item_not_found" else [f"answered {reply.code!r}; expected item_not_found"])
            self.verdict("sales.get_product: an unknown product is item_not_found", problems)
        self.order_status(fx.get("document_number"))
        if self.describe["catalog"]["sync"]:
            self.catalog()

    def order_status(self, number):
        if not number:
            self.add("SKIP", "sales: payment status of an order", "fixtures need sales.document_number")
            return
        reply = self.c.send("GET", "/v1/orders/" + urllib.parse.quote(number, safe=""), token=self.c.token)
        if reply.status == 404:
            self.add("WARN", "sales: payment status of an order",
                     "answered 404; without this endpoint Venditi cannot count the sale")
            return
        problems = [reply.error] if reply.error else ([] if reply.ok else [f"answered {reply.status}"])
        warnings = []
        if not problems:
            problems, warnings = Schema.load("order-status-response").check(reply.body)
        if not problems and reply.body["status"] not in ("pending", "completed", "paid", "cancelled", "refunded"):
            problems = [f"status {reply.body['status']!r} is not pending, completed, paid, cancelled or refunded"]
        self.verdict("sales: payment status of an order", problems, warnings)

    def catalog(self):
        cursor, seen, problems, since = "", set(), [], ""
        if self.describe["catalog"]["incremental"]:
            since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        for _page in range(3):
            query = {"limit": 2, **({"cursor": cursor} if cursor else {})}
            reply = self.c.send("GET", "/v1/products?" + urllib.parse.urlencode(query), token=self.c.token)
            problems = self.listing(reply, 2)
            if problems:
                break
            ids = [str(i.get("id", "")) for i in reply.body["items"]]
            if "" in ids or seen & set(ids) or len(set(ids)) != len(ids):
                problems = ["every product needs an id, and no product may repeat across pages"]
                break
            seen |= set(ids)
            cursor = reply.body["next_cursor"]
            if not cursor:
                break
        self.verdict("sales: GET /v1/products pages through the catalog", problems)
        if since:
            reply = self.c.send("GET", "/v1/products?" + urllib.parse.urlencode({"limit": 2, "updated_since": since}),
                                token=self.c.token)
            self.verdict("sales: GET /v1/products accepts updated_since", self.listing(reply, 2))

    @staticmethod
    def listing(reply, limit):
        if reply.error or not reply.ok:
            return [reply.error or f"answered {reply.status}"]
        errors = Schema.load("catalog-listing-response").check(reply.body)[0]
        return errors or ([] if len(reply.body["items"]) <= limit else [f"more than limit={limit} items"])

    def identify(self, op_id, phone, key, id_key):
        def rules(b):
            rows = b[key]
            out = [] if rows else ["the test phone was not found"]
            if op_id != "membership.identify_member":
                out += [f"matched_via {r['matched_via']!r} is not customer_phone or contact_phone"
                        for r in rows if r["matched_via"] not in ("customer_phone", "contact_phone")]
            return out
        body = self.read(op_id, {"phone": phone}, "finds the test phone", rules)
        return [r[id_key] for r in body[key]] if body else []

    def unknown_phone(self, op_id, key):
        self.read(op_id, {"phone": UNKNOWN_PHONE}, "an unknown phone is an empty list",
                  lambda b: [] if b[key] == [] else ["expected an empty list"])

    @staticmethod
    def invoice_rules(inv, customer):
        out = []
        if inv["customer_id"] != customer:
            out.append(f"invoice of another customer in the answer ({inv['id']})")
        if inv["state"] in ("open", "partially_paid") and inv["balance"] <= 0:
            out.append(f"invoice {inv['id']} is {inv['state']} with no balance")
        return out

    def collections(self):
        self.unknown_phone("collections.identify_customer", "customers")
        self.refused("collections.get_invoice", {"customer_id": UNKNOWN_ID, "invoice": UNKNOWN_ID},
                     "an unknown invoice is refused", ("invoice_not_found", "needs_identity"))
        self.read("collections.get_receivable_status", {"invoice_ids": [UNKNOWN_ID]}, "leaves unknown ids out",
                  lambda b: [] if b["invoices"] == [] else ["an unknown id must be left out of the answer"])
        fx = self.data("collections", "phone")
        if fx is not None:
            found = self.identify("collections.identify_customer", fx["phone"], "customers", "id")
            customer = fx.get("customer_id") or (found[0] if found else "")
            if customer:
                self.customer_invoices(customer, fx)
        self.due_receivables()

    def customer_invoices(self, customer, fx):
        body = self.read("collections.list_open_invoices", {"customer_id": customer}, "lists the customer's open invoices",
                         lambda b: [p for i in b["invoices"] for p in self.invoice_rules(i, customer)]
                         + [f"invoice {i['id']} is {i['state']}, not open" for i in b["invoices"]
                            if i["state"] not in ("open", "partially_paid")]
                         + (["more than 500 invoices"] if len(b["invoices"]) > 500 else []))
        first = (body or {}).get("invoices") or [{}]
        number = fx.get("invoice") or first[0].get("number", "")
        kinds = self.describe["collections"]["payment"]["kinds"]
        self.read("collections.get_payment_options", {"customer_id": customer}, "explains how to pay",
                  lambda b: [f"option kind {o['kind']!r} is not declared in payment.kinds" for o in b["options"]
                             if o["kind"] not in kinds])
        if not number:
            self.add("SKIP", "collections: one invoice", "fixtures need collections.invoice")
            return
        body = self.read("collections.get_invoice", {"customer_id": customer, "invoice": number}, "returns the invoice",
                         lambda b: self.invoice_rules(b["invoice"], customer))
        if body:
            wanted = body["invoice"]["id"]
            self.read("collections.get_receivable_status", {"invoice_ids": [wanted]}, "rereads the invoice",
                      lambda b: [] if [i["id"] for i in b["invoices"]] == [wanted] else ["expected exactly the asked invoice"])
            self.document(customer, wanted)
        if fx.get("other_customer_invoice"):
            self.refused("collections.get_invoice", {"customer_id": customer, "invoice": fx["other_customer_invoice"]},
                         "another customer's invoice is refused", ("invoice_not_found",))
        else:
            self.add("SKIP", "collections: another customer's invoice", "fixtures need collections.other_customer_invoice")

    def document(self, customer, invoice):
        if "collections.send_invoice_document" not in self.declared:
            return
        reply = self.call(OPS["collections.send_invoice_document"], {"invoice_id": invoice, "customer_id": customer})
        if reply.code == "document_unavailable":
            self.add("SKIP", "collections.send_invoice_document: PDF", "the adapter says this document is unavailable")
            return
        problems = [reply.error] if reply.error else []
        if not problems and not reply.ok:
            problems = [f"answered {reply.status} {reply.code}"]
        elif not problems and (not reply.headers.get("content-type", "").startswith("application/pdf")
                               or not reply.raw.startswith(b"%PDF")):
            problems = ["must be a PDF with Content-Type: application/pdf"]
        self.verdict("collections.send_invoice_document: PDF", problems)
        self.refused("collections.send_invoice_document", {"invoice_id": invoice, "customer_id": UNKNOWN_ID},
                     "another customer cannot read it", ("invoice_not_found", "needs_identity"))

    def due_receivables(self):
        until = (dt.date.today() + dt.timedelta(days=30)).isoformat()

        def rules(b):
            out = ["more items than the limit"] if len(b["items"]) > 2 else []
            for item in b["items"]:
                inv = item["invoice"]
                out += self.invoice_rules(inv, item["customer"]["id"])
                if inv.get("due_date", "") > until:
                    out.append(f"invoice {inv['id']} is due after due_before")
                if any(not is_phone(p) for p in item.get("phones", []) + item.get("contact_phones", [])):
                    out.append(f"invoice {inv['id']}: phones must be E.164, for example +15550101234")
            return out
        self.pages("collections.list_due_receivables", {"due_before": until, "limit": 2}, rules,
                   lambda b: [i["invoice"]["id"] for i in b["items"]])

    def pages(self, op_id, request, rules, keys):
        """Follows the cursor for up to three pages; nothing may repeat."""
        cursor, seen = "", []
        for number in range(1, 4):
            body = self.read(op_id, {**request, "cursor": cursor}, f"page {number}", rules)
            if body is None:
                break
            seen += keys(body)
            cursor = body.get("next_cursor", "")
            if len(set(seen)) != len(seen):
                self.add("FAIL", f"{op_id}: paging", "the same item appears twice across pages")
                break
            if not cursor:
                break
        return seen

    def order_rules(self, order, customer):
        out, tracking = [], self.describe["fulfillment"]["tracking"]
        if order["customer_id"] != customer:
            out.append(f"order of another customer in the answer ({order['order']['number']})")
        states = [order["status"]] + [s["status"] for s in order.get("shipments", [])]
        if not tracking["carrier_delivery_status"] and \
                set(states) & {"in_transit", "out_for_delivery", "delivered", "delivery_exception"}:
            out.append("carrier states need tracking.carrier_delivery_status")
        return out

    def fulfillment(self):
        self.unknown_phone("fulfillment.identify_customer", "customers")
        self.refused("fulfillment.get_order", {"customer_id": UNKNOWN_ID, "order": UNKNOWN_ID},
                     "an unknown order is refused", ("order_not_found", "needs_identity"))
        self.read("fulfillment.order_status", {"order_ids": [UNKNOWN_ID]}, "leaves unknown ids out",
                  lambda b: [] if b["orders"] == [] else ["an unknown id must be left out of the answer"])
        fx = self.data("fulfillment", "phone")
        if fx is None:
            return
        found = self.identify("fulfillment.identify_customer", fx["phone"], "customers", "id")
        customer = fx.get("customer_id") or (found[0] if found else "")
        if not customer:
            return

        def list_rules(b):
            dates = [o["order_date"] for o in b["orders"]]
            return [p for o in b["orders"] for p in self.order_rules(o, customer)] \
                + (["more orders than the limit"] if len(dates) > 5 else []) \
                + (["orders must be newest first"] if dates != sorted(dates, reverse=True) else [])
        body = self.read("fulfillment.list_orders", {"customer_id": customer, "limit": 5}, "lists the customer's orders",
                         list_rules)
        self.read("fulfillment.list_orders", {"customer_id": customer, "open_only": True, "limit": 5},
                  "open_only leaves finished orders out",
                  lambda b: [f"order {o['order']['number']} is {o['status']}" for o in b["orders"]
                             if o["status"] in ("delivered", "cancelled")])
        self.read("fulfillment.list_shipping_addresses", {"customer_id": customer}, "lists saved addresses",
                  lambda b: [] if all(a.get("id") for a in b["addresses"]) else ["every saved address needs an id"])
        first = (body or {}).get("orders") or [{}]
        number = fx.get("order") or first[0].get("order", {}).get("number", "")
        if not number:
            self.add("SKIP", "fulfillment: one order", "fixtures need fulfillment.order")
            return
        body = self.read("fulfillment.get_order", {"customer_id": customer, "order": number}, "returns the order",
                         lambda b: self.order_rules(b["order"], customer))
        if fx.get("other_customer_order"):
            self.refused("fulfillment.get_order", {"customer_id": customer, "order": fx["other_customer_order"]},
                         "another customer's order is refused", ("order_not_found",))
        else:
            self.add("SKIP", "fulfillment: another customer's order", "fixtures need fulfillment.other_customer_order")
        if not body:
            return
        order_id = body["order"]["order"]["id"]
        self.read("fulfillment.order_status", {"order_ids": [order_id]}, "rereads the order",
                  lambda b: [] if [o["id"] for o in b["orders"]] == [order_id] else ["expected exactly the asked order"])
        for op_id, title, codes in (
                ("fulfillment.get_backorder_eta", "gives dates or eta_unknown", ("eta_unknown",)),
                ("fulfillment.list_returnable_items", "lists items or says why not",
                 ("nothing_returnable", "return_window_closed"))):
            if op_id in self.declared:
                reply = self.call(OPS[op_id], {"customer_id": customer, "order_id": order_id})
                problems, warnings = self.success(OPS[op_id], reply)
                if not reply.ok:
                    problems = self.envelope("fulfillment", reply) or \
                        ([] if reply.code in codes else [f"answered {reply.code!r}"])
                self.verdict(f"{op_id}: {title}", problems, warnings)
        self.read("fulfillment.get_return_status", {"customer_id": customer, "order_id": order_id}, "lists the returns",
                  lambda b: [] if all(r["customer_id"] == customer for r in b["returns"]) else ["return of another customer"])

    def membership(self):
        self.unknown_phone("membership.identify_member", "members")
        for name in ("get_onboarding_status", "list_members", "get_subscription", "list_payments", "get_benefits", "get_usage"):
            body = {"customer_id": UNKNOWN_ID, **({"limit": 5} if name == "list_payments" else {})}
            self.refused(f"membership.{name}", body, "an unknown account is refused", ("member_not_found",))
        fx = self.data("membership", "phone")
        if fx is None:
            return
        ids = self.identify("membership.identify_member", fx["phone"], "members", "customer_id")
        factors = self.describe["membership"]["verification_factors"]
        missing = [f for f in factors if not fx.get(f)]
        if ids and missing:
            self.add("SKIP", "membership: verification", f"fixtures need membership.{', '.join(missing)}")
        elif ids:
            good = {f: fx[f] for f in factors}
            wrong = {f: ("1900-01-01" if f == "date_of_birth" else UNKNOWN_ID) for f in factors}
            self.read("membership.verify_member", {"customer_ids": ids, **good}, "verifies the test member",
                      lambda b: [] if b["customer_id"] in ids else ["answered an account that was not asked about"])
            self.refused("membership.verify_member", {"customer_ids": ids, **wrong}, "wrong details are refused",
                         ("verification_failed",))
            for f in factors if len(factors) > 1 else []:
                self.refused("membership.verify_member", {"customer_ids": ids, **good, f: wrong[f]},
                             f"a wrong {f} alone is refused", ("verification_failed",))
        customer = fx.get("customer_id") or (ids[0] if ids else "")
        if customer:
            self.account(customer)

    def account(self, customer):
        def own(b):
            return [] if b["customer_id"] == customer else ["answered for another customer_id"]

        def family(b):
            f = b["family"]
            return [] if not f["allowed"] or f["remaining"] == max(0, f["max_additional"] - f["current"]) \
                else ["family.remaining must be max_additional - current"]

        def people(b):
            out = own(b) + family(b)
            for p in b["members"]:
                if p["status"] not in ("active", "pending_activation", "pending_removal", "removed"):
                    out.append(f"member status {p['status']!r} is not a known status")
                if not p.get("member_id"):
                    out.append("every person needs a member_id")
            return out

        def subscription(b):
            s = b["subscription"]
            return own(b) + ([] if bool(s.get("grace_until")) == (s["status"] == "grace")
                             else ["grace_until goes with status grace, and only with it"])

        def payments(b):
            dates = [p["date"] for p in b["payments"]]
            return own(b) + (["more payments than the limit"] if len(dates) > 5 else []) \
                + (["payments must be newest first"] if dates != sorted(dates, reverse=True) else []) \
                + (["a refund keeps a positive amount with refund: true"] if any(p["amount"] < 0 for p in b["payments"]) else [])

        def usage(b):
            return own(b) + [f"{u['benefit']}: an unlimited benefit has no limit or remaining" for u in b["usage"]
                             if u.get("unlimited") and ("limit" in u or "remaining" in u)]
        body = {"customer_id": customer}
        self.read("membership.get_onboarding_status", body, "returns the account", lambda b: own(b) + family(b))
        self.read("membership.list_members", body, "lists the covered people", people)
        self.read("membership.get_subscription", body, "returns the plan", subscription)
        self.read("membership.list_payments", {**body, "limit": 5}, "lists the payments", payments)
        self.read("membership.get_benefits", body, "lists the benefits", own)
        self.read("membership.get_usage", body, "returns the usage", usage)

    def notices(self):
        block = self.describe["notices"]
        kinds = {k["kind"]: k for k in block["kinds"] if k["mode"] == "scheduled"}
        today = dt.date.today()
        window = {"from": today.isoformat(), "to": (today + dt.timedelta(days=60)).isoformat()}
        keys = []
        if kinds:
            ask = {"kinds": sorted(kinds), **window, "limit": 2}
            self.refused("notices.list_due_notices", {}, "an empty request is refused", ("invalid_window",))
            self.refused("notices.list_due_notices", {**ask, "kinds": ["venditi_checker_unknown"]},
                         "an unknown kind is refused", ("unknown_kind",))
            self.refused("notices.list_due_notices", {**ask, "to": (today + dt.timedelta(days=400)).isoformat()},
                         "a window over 366 days is refused", ("invalid_window",))
            self.refused("notices.list_due_notices", {**ask, "cursor": "venditi-checker"}, "a foreign cursor is refused",
                         ("invalid_cursor",))
            keys = self.pages("notices.list_due_notices", ask, lambda b: self.notice_rules(b, kinds, window),
                              lambda b: [i["notice_key"] for i in b["items"]])
            if not keys:
                self.add("SKIP", "notices: item rules", "no notice is due in the next 60 days; add a test record")
        asked = keys[:5] + [UNKNOWN_ID]

        def rules(b):
            answered = {r["notice_key"]: r for r in b["results"]}
            out = [] if len(b["results"]) == len(asked) and set(answered) == set(asked) \
                else ["answer every asked key exactly once"]
            if answered.get(UNKNOWN_ID, {}).get("status") != "unknown":
                out.append("a key you do not know must be unknown")
            if any(r.get("variables") and r["status"] != "due" for r in b["results"]):
                out.append("variables come only with status due")
            return out
        self.read("notices.check_notices", {"notice_keys": asked}, "answers every key once", rules)

    @staticmethod
    def notice_rules(body, kinds, window):
        out = ["more items than the limit"] if len(body["items"]) > 2 else []
        for item in body["items"]:
            where, kind = item["notice_key"], kinds.get(item["kind"])
            if not 1 <= len(where) <= 200:
                out.append("notice_key needs 1 to 200 characters")
            if kind is None:
                out.append(f"{where}: kind was not requested")
                continue
            if not window["from"] <= item.get("anchor_date", "") <= window["to"]:
                out.append(f"{where}: anchor_date is outside the window")
            if not is_phone(item["customer"]["phone"]):
                out.append(f"{where}: customer.phone must be E.164")
            types = {v["key"]: v.get("type", "text") for v in kind.get("variables", [])}
            for key, value in item.get("variables", {}).items():
                good = {"date": is_date, "url": is_url, "text": lambda _v: True,
                        "number": lambda v: re.fullmatch(r"-?\d+(\.\d+)?", v)}.get(types.get(key))
                if good is None:
                    out.append(f"{where}: variable {key} is not declared")
                elif not good(value) or len(value) > 1024:
                    out.append(f"{where}: variable {key} is not a valid {types[key]}")
        return out

    # writes: only with --allow-writes
    def write_checks(self):
        declared = sorted(i for i in self.declared if OPS[i].write and (not self.only or OPS[i].family in self.only))
        if not declared:
            return
        if not self.c.allow_writes:
            self.add("SKIP", "operations that write", "not called: " + ", ".join(declared)
                     + ". Pass --allow-writes to check them against a test system.")
            return
        for op_id in declared:
            op, key = OPS[op_id], str(uuid.uuid4()) if OPS[op_id].keyed else ""
            self.verdict(f"{op_id}: refuses a wrong token",
                         self.unauthorized(self.call(op, token="wrong-" + uuid.uuid4().hex, key=key)))
            reply = self.call(op, probe=True, key=key)
            if reply.ok:
                problems = self.success(op, reply)[0] if op.family == "sales" else []
                if not problems and (op.family != "sales" or reply.body.get("success")):
                    problems = [f"answered {reply.status}; an empty request must be refused before writing"]
            else:
                problems = self.envelope(op.family, reply)
            self.verdict(f"{op_id}: refuses the empty connection-test request", problems)
        listed = self.fx.get("writes") or []
        for entry in listed:
            op = OPS.get(entry.get("operation", ""))
            if op is None or not op.write or op.id not in self.declared:
                self.add("FAIL", f"writes entry {entry.get('operation')!r}", "not a declared operation that writes")
            elif not self.only or op.family in self.only:
                self.perform(op, entry.get("body") or {})
        for op_id in declared:
            if not any(e.get("operation") == op_id for e in listed):
                self.add("SKIP", f"{op_id}: a real write and its repeat", "no entry under writes in the fixtures")

    def snapshot(self, op, body):
        """What the reads say about the records a write touches, to see whether it changed them."""
        if op.family == "membership":
            reads = ["membership.get_onboarding_status", "membership.list_members"]
            ask = {"customer_id": body.get("customer_id", "")}
        elif op.family == "sales":
            reads, ask = ["sales.get_cart"], {}
        elif op.family == "fulfillment":
            reads = ["fulfillment.get_return_status"]
            ask = {"customer_id": body.get("customer_id", ""), "order_id": body.get("order_id", "")}
        else:
            return None
        return [self.call(OPS[r], ask).body for r in reads if r in self.declared]

    def perform(self, op, body):
        if op.dry_run:
            before = self.snapshot(op, body)
            reply = self.call(op, {**body, "dry_run": True})
            problems, warnings = self.success(op, reply)
            if not problems and self.snapshot(op, body) != before:
                problems = ["the dry run changed the account; it must save nothing"]
            if not self.verdict(f"{op.id}: a dry run saves nothing", problems, warnings):
                return
            body = {**body, "dry_run": False}
        if op.id == "sales.checkout" and body.get("confirm"):
            self.perform(op, {**body, "confirm": False})
        key = f"venditi-checker-{uuid.uuid4()}" if op.keyed else ""
        if op.id == "collections.record_receipt":
            key = body.get("reference", "") or key
            body = {**body, "reference": key}
        first = self.call(op, body, key=key)
        problems, warnings = self.success(op, first, lambda b: self.write_rules(op, body, b))
        if not self.verdict(f"{op.id}: performs the test write", problems, warnings) or not op.keyed:
            return
        if op.id == "sales.add_to_cart":
            self.other_conversation()
        middle = self.snapshot(op, body)
        again = self.call(op, body, key=key)
        problems = [again.error] if again.error else []
        if not problems and (again.status != first.status or again.body != first.body):
            problems = ["the same Idempotency-Key must return the first answer"]
        if not problems and self.snapshot(op, body) != middle:
            problems = ["the repeated request changed the records again"]
        self.verdict(f"{op.id}: the same Idempotency-Key writes once", problems)

    def other_conversation(self):
        """The cart just filled must not show up in another conversation."""
        own, self.c.conversation = self.c.conversation, f"venditi-checker-{uuid.uuid4()}"
        self.read("sales.get_cart", {}, "another conversation does not see this cart",
                  lambda b: ["the cart is shared; keep one per X-Tenant-Id and X-Channel-Conversation-ID"]
                  if (b.get("cart") or {}).get("lines") else [])
        self.c.conversation = own

    def write_rules(self, op, sent, b):
        if op.id == "sales.checkout":
            result = b.get("result") or {}
            if not sent.get("confirm"):
                ok = not b["success"] and b.get("outcome") == "not_confirmed" and result.get("kind") == "preview" \
                    and (result.get("preview") or {}).get("cart")
                return [] if ok else ['confirm: false must answer success false, outcome "not_confirmed" and '
                                      "result.preview.cart, and create nothing"]
            if not b["success"]:
                return [f"the checkout was refused ({b.get('outcome')})"]
            kind = self.describe["checkout"]["kind"]
            field = {"checkout_link": "link"}.get(kind, kind)
            return [] if result.get("kind") == kind and field in result else [f"result must be of kind {kind!r}"]
        if op.family == "sales":
            out = [] if b["success"] else [f"the write was refused ({b.get('outcome')})"]
            if "mode" in b and b["mode"] != self.describe["cart"]["model"]:
                out.append("mode must equal cart.model of describe")
            return out
        if op.id == "collections.create_payment_link":
            same = b["amount"] == sent.get("amount") and b["currency"] == sent.get("currency")
            return ([] if same else ["amount and currency must equal the request"]) \
                + ([] if is_url(b["url"], ("https",)) else ["url must be https"])
        if op.id == "collections.record_receipt":
            asked = {a["invoice_id"] for a in sent.get("allocations", [])}
            return ([] if b["reference"] == sent["reference"] else ["reference must equal the request"]) \
                + ([] if {a["invoice_id"] for a in b["allocated"]} <= asked else ["allocated to an invoice not asked for"])
        if op.family == "membership":
            return [] if b["customer_id"] == sent.get("customer_id") else ["answered for another customer_id"]
        if op.id == "fulfillment.create_return_request":
            return [] if b["return"]["status"] in ("requested", "approved") else ["status must be requested or approved"]
        return []


# --- command line ---------------------------------------------------------------

def stop(message):
    print(f"Cannot run: {message}", file=sys.stderr)
    sys.exit(2)


def main():
    ap = argparse.ArgumentParser(description="Check a running Venditi custom adapter. Read-only unless --allow-writes.")
    ap.add_argument("--url", default="http://localhost", help="adapter base URL without /v1 (default http://localhost)")
    ap.add_argument("--token-env", default="VENDITI_ADAPTER_TOKEN", metavar="NAME",
                    help="environment variable that holds the token (default VENDITI_ADAPTER_TOKEN)")
    ap.add_argument("--family", action="append", choices=FAMILIES, help="check only this family; repeatable")
    ap.add_argument("--fixtures", metavar="FILE", help="JSON file with test records")
    ap.add_argument("--allow-writes", action="store_true",
                    help="also call operations that write; use only against a test system")
    ap.add_argument("--json", action="store_true", help="print one JSON report instead of lines")
    ap.add_argument("--print-fixtures", action="store_true", help="print a fixtures template and exit")
    args = ap.parse_args()
    if args.print_fixtures:
        print(json.dumps(FIXTURES, indent=2))
        return 0
    try:
        parts = urllib.parse.urlsplit(args.url)
        valid = parts.scheme in ("http", "https") and parts.hostname and (parts.port or True)
    except ValueError:
        valid = False
    if not valid or parts.username or parts.query or parts.fragment:
        stop("--url must be a plain http(s) address without credentials or query")
    if parts.scheme == "http" and parts.hostname not in LOOPBACK:
        stop("plain http is allowed only for localhost; the token would travel unencrypted")
    token = os.environ.get(args.token_env, "").strip()
    if not token:
        stop(f"set the adapter token in the environment variable {args.token_env}")
    fixtures = {}
    if args.fixtures:
        try:
            fixtures = json.loads(Path(args.fixtures).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            stop(f"fixtures file: {exc}")
        if not isinstance(fixtures, dict):
            stop("the fixtures file must hold a JSON object")
    if not SCHEMAS.is_dir():
        stop(f"bundled schemas not found at {SCHEMAS}")

    client = Client(args.url, token, args.allow_writes)
    if not args.json:
        print(f"Checking {args.url}")
        print("Mode: " + ("WRITES ALLOWED. Entries under 'writes' in the fixtures are really performed."
                          if args.allow_writes else "read-only. No operation that writes will be called.") + "\n")
    checker = Checker(client, fixtures, args.family, not args.json)
    checker.run()
    for family in args.family or []:
        if checker.described and not checker.wants(family):
            checker.add("FAIL", f"{family}: requested with --family", "the adapter does not declare it")
    count = {level: sum(r["level"] == level for r in checker.results) for level in ("PASS", "FAIL", "WARN", "SKIP")}
    if args.json:
        print(json.dumps({"url": args.url, "writes_allowed": args.allow_writes, "read_calls": client.reads,
                          "write_calls": client.writes, "summary": count, "results": checker.results}, indent=2))
    else:
        print(f"\n{count['PASS']} passed, {count['FAIL']} failed, {count['WARN']} warnings, {count['SKIP']} skipped")
        print(f"Calls: {client.reads} to read operations, {client.writes} to operations that write")
        if count["SKIP"]:
            print("Skipped checks prove nothing. Add the missing test data to cover them.")
    return 1 if count["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
