# Where the snippet goes

Read only the section for the site you are working on. Replace `WIDGET-HOST` and `wc_pk_...` with the values from the user's snippet.

- [Plain HTML or server templates](#plain-html-or-server-templates)
- [Next.js, app router](#nextjs-app-router)
- [Next.js, pages router](#nextjs-pages-router)
- [React, Vue, Svelte, Angular and other single-page apps](#single-page-apps)
- [Sites that swap the page body](#sites-that-swap-the-page-body)
- [WordPress](#wordpress)
- [Shopify](#shopify)
- [Wix, Tiendanube and other hosted builders](#hosted-builders)

## Plain HTML or server templates

Find the shared layout or footer partial: `layout`, `base`, `master`, `footer`, `_Layout.cshtml`, `app.blade.php`, `base.html`, `application.html.erb`. Paste the snippet before `</body>`.

If the site is separate HTML files with no shared part, add it to each page once. If a generator writes those files, edit its template, not the output.

## Next.js, app router

In the root layout, `app/layout.tsx` or `src/app/layout.tsx`:

```tsx
import Script from 'next/script'

// inside <body>, after {children}
<Script
  src="https://WIDGET-HOST/webchat/v1/loader.js"
  data-ezy-chat="wc_pk_..."
  strategy="afterInteractive"
/>
```

- A site with route groups that have their own root layouts needs it in each root layout that should show the chat.
- `next/script` adds the tag in the browser, so it does not show up as a script tag in the page source. Check in the browser.
- Do not load it from an effect in a page component.

## Next.js, pages router

Put the same `<Script>` in `pages/_app.tsx`, beside `<Component />`. Do not use `strategy="afterInteractive"` in `_document`. If a project has both routers, each one needs it, because they do not share a layout.

## Single-page apps

Use the HTML file the app starts from, before `</body>`:

| Tool | File |
| --- | --- |
| Vite (React, Vue, Svelte, Solid) | `index.html` |
| Create React App | `public/index.html` |
| Angular | `src/index.html` |
| SvelteKit | `src/app.html` |
| Nuxt | `app.head.script` in `nuxt.config` with `tagPosition: 'bodyClose'` |
| React Router or Remix | the root route's document, before `</body>` |
| Astro | the shared layout, with `is:inline` on the script tag |

Do not put it in a component that mounts and unmounts. Removing the script tag does not remove the chat, and adding it again does nothing: the loader runs once per page load and key.

## Sites that swap the page body

Turbo, Astro's client router and similar tools replace `<body>` when the visitor changes page. The bubble disappears with the old body, and loading the script again does not bring it back.

Keep the chat's element and put it back after the swap:

```js
let chat = null
const keep = () => { chat = document.querySelector('[data-ezy-chat-root]') || chat }
const restore = () => {
  if (chat && !document.querySelector('[data-ezy-chat-root]')) document.body.append(chat)
}
// Astro
document.addEventListener('astro:before-swap', keep)
document.addEventListener('astro:after-swap', restore)
// Turbo
document.addEventListener('turbo:before-render', keep)
document.addEventListener('turbo:render', restore)
```

Keep only the lines for the tool in use, and load them once from the `<head>`. Check the event names against the version installed.

## WordPress

Venditi has no plugin of its own. In this order:

1. The theme's own option for footer code, or a header and footer code plugin already installed. The user pastes the snippet there.
2. A child theme you can edit. Add this to its `functions.php`:

```php
add_action( 'wp_footer', function () {
    ?>
    <script async src="https://WIDGET-HOST/webchat/v1/loader.js" data-ezy-chat="wc_pk_..."></script>
    <?php
} );
```

- Never edit a parent theme from a vendor: its next update removes the change.
- Clear the page cache afterwards, and exclude `loader.js` from script delay or combine features.
- On WordPress.com, custom code depends on the plan.

## Shopify

Edit `layout/theme.liquid`, before `</body>`:

```liquid
<script async src="https://WIDGET-HOST/webchat/v1/loader.js" data-ezy-chat="wc_pk_..." data-lang="{{ request.locale.iso_code }}"></script>
```

- Drop `data-lang` if the store has one language and the chat already uses it.
- Work on an unpublished copy of the theme when the store is live.
- Ask the user to allow both the store's own domain and its `.myshopify.com` address.
- The theme editor shows the store inside another site's frame, so the chat opens empty there. Test it in the store preview in its own tab.
- `theme.liquid` does not cover Shopify's checkout pages. Themes may also have other files in `layout/`.

## Hosted builders

You cannot edit these from a project. Give the user the steps. Menu names change, so if one is missing, tell them to search the platform's help for "custom code".

- **Wix**: dashboard settings, **Custom code**, add the snippet, apply to all pages, place at the end of the body. It needs a Premium plan with a connected domain.
- **Tiendanube**: the admin's section for external codes or custom scripts, usually under settings. Allow the store's domain and its `.mitiendanube.com` address.
- **Others**: the option for site-wide code in the footer or at the end of the body.
