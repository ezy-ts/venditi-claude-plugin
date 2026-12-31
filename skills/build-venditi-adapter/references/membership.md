# Membership

For a health plan, a gym, a club: the agent recognizes a member by phone, verifies them, completes their registration and, if you allow it, manages the people their plan covers. Schemas: `schemas/membership/`.

Venditi owns the questions (the user's form in the portal), counts verification attempts and asks for confirmation. The adapter reads and writes your system and applies your own rules, such as plan limits.

| Path, all `POST` under `/v1/membership` | Name | Mandatory |
| --- | --- | --- |
| `/identify-member` | `identify_member` | Yes |
| `/verify-member` | `verify_member` | Yes |
| `/onboarding-status` | `get_onboarding_status` | Yes |
| `/onboarding-profile` | `save_onboarding_profile` (write, dry run) | Yes |
| `/complete-onboarding` | `complete_onboarding` (write) | Yes |
| `/members` | `list_members` | No |
| `/add-member` | `add_member` (write, dry run) | No |
| `/members/update` | `update_member` (write, dry run) | No |
| `/members/remove` | `remove_member` (write, dry run) | No |
| `/subscription` | `get_subscription` | No |
| `/payments` | `list_payments` | No |
| `/benefits` | `get_benefits` | No |
| `/usage` | `get_usage` | No |

`onboarding-status`, `members`, `subscription`, `benefits` and `usage` share one request, `{"customer_id"}`: `customer-request.schema.json`.

## Describe

```json
"membership": {
  "operations": ["identify_member", "verify_member", "get_onboarding_status", "save_onboarding_profile", "complete_onboarding"],
  "verification_factors": ["document_id", "date_of_birth"],
  "timezone": "America/New_York"
}
```

- `verification_factors`: one or both, in the order the agent asks for them.
- `add_member` and `remove_member` need `list_members`.

## Identify and verify

**identify-member** `{"phone"}` → `{"members":[{"customer_id","name","plan"?,"status"}]}`. Every account whose holder has this phone. Return only the first name here: nobody is verified yet. Nobody: an empty list. Status: `active`, `pending`, `expired`, `suspended`, `cancelled`.

**verify-member** `{"customer_ids","document_id","date_of_birth"}` → `{"customer_id","member":{"name","plan"?,"status","group","valid_until"?}}`.

- **All declared factors must match the same holder.** Anything else: `verification_failed`, without saying which one was wrong.
- Search only among `customer_ids`.
- `group` is `true` when the plan covers more people than the holder.

After this, every request carries the verified `customer_id`. An account you do not have: `member_not_found`.

## Registration

**onboarding-status** → what you already know:

```json
{
  "customer_id": "M1001",
  "member": { "name": "Ana Smith", "plan": "Family Plus", "status": "active", "group": true },
  "answers": { "first_name": "Ana", "last_name": "Smith", "date_of_birth": "1990-04-12" },
  "none": ["allergies"],
  "completed": false,
  "terms": { "id": "terms-2026", "version": "3", "title": "Membership terms", "url": "https://example.com/terms", "accepted": false },
  "family": { "allowed": true, "max_additional": 4, "current": 1, "remaining": 3 }
}
```

- `answers` holds everything known about the main member, by key. All values are text: dates `YYYY-MM-DD`, yes or no as `"true"` and `"false"`.
- Standard keys: `first_name`, `last_name`, `document_id`, `date_of_birth`, `gender` (`female`, `male`, `other`), `nationality` (two-letter country code), `email`, `phone`, `address`, and for covered people `relationship` (`spouse`, `child`, `parent`, `other`). The user adds others in the portal. Agree on those names with them.
- `none` lists questions answered with "none". Store that as an answer, and return it, or the agent asks again.
- `remaining` is `max_additional` minus `current`. Leave `member_fields` out: the questions come from the portal.
- No terms to accept: leave `terms` out.

**onboarding-profile** `{"customer_id","answers","none","dry_run"}` → `{"customer_id","answers","none"}`. Answers arrive a few at a time. Save by key and return them as saved. A broken rule: `invalid_answers` with `field_errors`, a list of `{"key","message"}`.

**complete-onboarding** `{"customer_id","terms_id","channel","conversation_ref"}` → `{"customer_id","completed_at"}`. Keep channel and conversation as evidence that the terms were accepted. Terms that are no longer current: `terms_mismatch`. Already done: `already_onboarded`.

## Dry runs

Four writes accept `"dry_run": true`: check your rules and answer as if it were saved, **and save nothing**. A dry run has no idempotency key. Venditi uses it to show the member a preview.

## Covered people

- **members** → `{"customer_id","members":[...],"family":{...}}`. Each person has `member_id`, `name`, `holder`, `status` and optional `relationship`, `activates_on`, `covered_until`. Status: `active`, `pending_activation`, `pending_removal`, `removed`.
- **add-member** → `{"customer_id","answers","member"}`, with `member` only when it is not a dry run. Full plan: `member_limit_reached`. Not allowed: `member_not_eligible`.
- **members/update** carries only the keys that change. An empty `member_id` is the holder.
- **members/remove** answers the person with `pending_removal` and `covered_until`, or `removed`. The holder: `holder_not_removable`. Already leaving: `already_removed`.

## Account reads

- **subscription**: `plan` and `status` (`active`, `grace`, `expired`, `suspended`, `pending`, `cancelled`). `grace_until` goes with `grace`, and only with it. `covered_until` is the last covered day. No subscription at all: `member_not_found`.
- **payments** `{"customer_id","limit"}`: newest first, at most `limit`. A refund keeps a positive `amount` with `"refund": true`.
- **benefits**: `included` or `unlimited`, not both.
- **usage**: `used`, with `limit` and `remaining`, or `unlimited` without them.
- `period` is `day`, `week`, `month`, `year`, `cycle` or `once`.

## Usual codes

`member_not_found`, `verification_failed`, `invalid_answers`, `onboarding_incomplete`, `terms_mismatch`, `already_onboarded`, `member_limit_reached`, `member_not_eligible`, `holder_not_removable`, `already_removed`, `not_authorized`, `handoff_required`, `backend_error`. The full list is in `schemas/membership/error-envelope.schema.json`.
