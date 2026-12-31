---
name: install-web-chat
description: "Add the Venditi.AI web chat to a website's code: find the shared layout or template (Next.js, plain HTML, WordPress, Shopify theme, React, Vue, Angular, Astro and other single-page apps), insert the snippet exactly once, handle content security policy, language, excluded pages and allowed domains, and verify the chat in the running site. Use when the user wants the Venditi chat bubble on their site, or when an installed one is missing, doubled, unstyled, opens empty or speaks the wrong language. Not for creating or changing the chat itself (name, colors, agent, allowed websites), which is done in the Venditi portal, and not for other chat products."
---

> **Venditi tools in Claude:** if a tool named here is not listed, run it with `portal_read` (reads) or `portal_write` (changes), passing `tool` and `args`. `portal_describe` shows its arguments.

# Install the Venditi web chat

Put one script tag in the part of the site that every page shares, then prove in a browser that the chat opens.

The site's code is yours to edit. The chat's own settings are not: creating it, its colors, texts, position, agent and allowed websites are changed by the user in the Venditi portal. No tool here does that, so say exactly what to change and where.

## 1. Get the snippet

If Venditi is connected, call `ai_webchat_widget_list` (read-only). Each item has `name`, `status`, `snippet`, `test_page_url` and `config.allowed_origins`.

- Several chats: ask which one belongs on this site.
- `status` is not `active`: tell the user to switch it on in the portal. An inactive chat shows nothing.
- None: the user creates it in **Build → Integrations → Browse all → Website chat**, then comes back.

If the tool is missing or refused, ask the user to open the chat in the portal, tab **Install**, click **Copy snippet** and paste it here. It looks like this:

```html
<script async src="https://WIDGET-HOST/webchat/v1/loader.js" data-ezy-chat="wc_pk_..."></script>
```

Use the address and key exactly as given. Never guess them. The key is public and may be committed.

## 2. Look before you edit

1. Search the whole project, templates and settings files included, for `data-ezy-chat` and `webchat/v1/loader.js`. If it is there, fix or move that one instead of adding another. Two snippets with the same key draw one bubble; two different keys draw two.
2. Find the framework and the one file that wraps every page. Read [references/platforms.md](references/platforms.md) for that platform only.
3. Search for a content security policy: `Content-Security-Policy` in server, proxy, hosting and framework settings, `helmet`, and `<meta http-equiv>` tags. If there is one, read [references/content-security-policy.md](references/content-security-policy.md).
4. If the site has several languages, or some pages must not show the chat, read [references/language-and-pages.md](references/language-and-pages.md).

If the site is not in this project (Wix, a hosted store, a page builder), do not invent files. Give the user the steps for their platform.

## 3. Insert it once

- Put it just before `</body>` in the shared layout, or in the framework's script component.
- Keep `async`, the full `src` and `data-ezy-chat` on the same tag. The loader reads the key and its own address from that tag.
- Never copy, bundle, minify or proxy `loader.js`. It finds the chat server from its own address, so a copy on the site's domain breaks.
- Do not add it through a tag manager when you can edit the template. Some remove `data-` attributes from script tags.
- Exclude it from plugins that delay, combine or rewrite scripts.
- Follow the project's style, and change nothing else.

These are the only options the page can set. Do not make up others:

| Option | How |
| --- | --- |
| Language, `en` or `es` | `data-lang="es"` on the tag, `window.ezyChatLang = 'es'` before the loader runs, or `?lang=es` on the loader address |
| Change language without reloading | `window.dispatchEvent(new CustomEvent('ezychat:setlang', { detail: 'en' }))` |

There is no command to open, close or remove the chat, and no attribute for color, position or excluded pages.

## 4. Check the allowed websites

Compare `config.allowed_origins` with every address where the site really opens, and give the user the missing ones to add in the portal, tab **Settings**, **Allowed websites**:

- `example.com` and `www.example.com` are two entries. `*.example.com` covers subdomains but not `example.com` itself.
- An entry without a scheme means `https://`. To test locally, add the full address with its port, for example `http://localhost:3000`, and remove it afterwards.
- Add the address the platform gives the store or the preview site if customers or testers open it.
- No paths.

**On a site that is not allowed the bubble still appears, but opens empty.** A visible bubble does not prove that the site is allowed.

## 5. Verify in the running site

Run the site the way the project does, open it in a browser and check:

1. The page has exactly one chat: `document.querySelectorAll('[data-ezy-chat-root]').length === 1`.
2. The bubble has the color and side set in the portal.
3. Clicking it shows the chat, not an empty panel.
4. The console has no content security policy or framing errors.
5. It is still there, once, after moving to two other pages by clicking links, and it is absent on excluded pages.
6. It opens on a narrow phone screen and uses the right language.

Then run the project's own build and lint.

Do not send a message in the chat without asking. It starts a real conversation in the user's Inbox, the agent answers, and that uses AI credits.

If a check fails, look it up in [references/troubleshooting.md](references/troubleshooting.md). If you cannot run the site or open a browser, say which checks were not done and give the user the list. Do not report it as working.

## 6. Report

Say which file changed, what the user still has to do in the portal, what you checked and what you did not. Publishing the site is the user's decision unless they already asked for it.

Answer in the user's language.
