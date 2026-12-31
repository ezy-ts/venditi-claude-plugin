# Content security policy

If the site sends no `Content-Security-Policy`, change nothing. Do not add one just for the chat.

If it does, add the widget host (the origin of the snippet's `src`, such as `https://WIDGET-HOST`) to the existing directives:

| Directive | Add | Without it |
| --- | --- | --- |
| `script-src` | the host | No bubble |
| `connect-src` | the host | A blue bubble on the right, without the user's color, side or label |
| `frame-src` | the host | The bubble opens an empty panel |
| `style-src` | `'unsafe-inline'`, see below | An unstyled button at the end of the page |

Rules:

- Extend the policy the site already has. Never replace it, and never use `*`.
- A missing directive falls back to `default-src`. When you add `connect-src`, `frame-src` or `style-src` for the first time, copy the sources of `default-src` into it first, or you block what worked before. `frame-src` falls back to `child-src` first.
- If `script-src-elem` or `style-src-elem` exists, it is the one that counts for these tags.
- Several policies (a header and a meta tag, or two headers) all apply. Each must allow the chat.
- Captcha and the chat's own requests run inside its frame. The site needs no extra entries for them.

## Policies with a nonce

Put the page's nonce on the chat's script tag: `nonce="..."` in HTML, `nonce={nonce}` on Next.js `<Script>`. With `'strict-dynamic'` the nonce is required, because hosts are ignored. `connect-src` and `frame-src` still need the host.

## Styles

The loader adds one style element for the bubble and has no option for a nonce. Browsers ignore `'unsafe-inline'` when the same directive has a nonce or a hash. So:

- `style-src` without a nonce or hash: add `'unsafe-inline'`, if it is not already there.
- `style-src` with a nonce or hash: add a `style-src-elem` directive with the site's style sources and `'unsafe-inline'`, and no nonce or hash. This allows inline style elements across the site, so ask the user first.
- The user will not accept that: add the `sha256-...` value the browser prints in its console error. It is strict, but it stops matching whenever Venditi updates the bubble's styles, and then the bubble loses its look. Say so.

## Other headers

- `require-trusted-types-for 'script'` stops the loader. There is no setting for this in the chat. Tell the user the two do not work together today.
- `Cross-Origin-Embedder-Policy: require-corp` makes the browser refuse the chat's frame. If the site needs that header for some pages, leave the chat out of them.

## Where policies usually live

`headers()` in `next.config`, `middleware` or `proxy` files, `vercel.json`, `netlify.toml`, `_headers`, nginx or Apache settings, `helmet` in Express, `django-csp`, a security plugin in WordPress, a CDN rule, or a `<meta http-equiv="Content-Security-Policy">` tag. If the browser shows a policy you cannot find in the project, it is added by the hosting or CDN. Tell the user which line to change there.
