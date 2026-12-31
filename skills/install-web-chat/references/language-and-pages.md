# Language and excluded pages

## Language

The chat speaks English and Spanish. It picks the first of these that says `en` or `es` (regional forms such as `es-MX` count):

1. `window.ezyChatLang`, set before the loader runs
2. `data-lang` on the script tag
3. `?lang=` on the loader address
4. The language fixed in the portal, **Widget language**
5. The visitor's browser
6. English

A site with one language needs nothing here: the user sets **Widget language** in the portal. For a site with several, set `data-lang` from the page's own language:

```tsx
<Script src="..." data-ezy-chat="wc_pk_..." data-lang={locale} strategy="afterInteractive" />
```

Other languages are ignored, so on a French page the next rule in the list decides.

When the site changes language without reloading, also tell the open chat:

```js
window.ezyChatLang = 'en'
window.dispatchEvent(new CustomEvent('ezychat:setlang', { detail: 'en' }))
```

The title, subtitle and greeting are written per language in the portal, under **Appearance**. The language of the agent's answers is the agent's business, not the snippet's.

## Pages without the chat

The chat has no setting for this. How to do it depends on how the site moves between pages.

**Every page is a full load** (plain HTML, WordPress, Shopify): do not print the snippet on those pages.

```php
if ( is_page( array( 'checkout', 'login' ) ) ) { return; } // first line of the wp_footer function
```

```liquid
{% unless request.page_type == 'cart' %} ...snippet... {% endunless %}
```

**Pages change in the browser** (Next.js, single-page apps): leaving out the snippet is not enough, because the bubble stays once it is loaded. Load it in the shared layout and hide it on those pages:

```css
[data-hide-chat] [data-ezy-chat-root] { display: none !important; }
```

```tsx
'use client'
import { useEffect } from 'react'
import { usePathname } from 'next/navigation'

const HIDDEN = ['/checkout', '/login']

export function ChatVisibility() {
  const path = usePathname()
  useEffect(() => {
    const hide = HIDDEN.some((p) => path === p || path.startsWith(p + '/'))
    document.documentElement.toggleAttribute('data-hide-chat', hide)
  }, [path])
  return null
}
```

Use the router's own path hook in other frameworks. Hidden still means loaded. If a page must not load any outside script, for example a payment page, it has to open with a full page load and a layout without the snippet.
