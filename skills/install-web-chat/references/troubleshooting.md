# When a check fails

| What you see | Likely cause | Fix |
| --- | --- | --- |
| No bubble, and `loader.js` is not requested | The snippet is not on this page, a cache serves the old page, or an optimizer changed the tag | Look for `data-ezy-chat` in the live page. Clear caches. Exclude the script from the optimizer |
| No bubble, `loader.js` blocked in the console | `script-src` | [content-security-policy.md](content-security-policy.md) |
| The bubble flashes and goes, and `config` answers 404 | The chat is switched off, or the key was rotated or mistyped | The user checks **Active** in the portal and copies the snippet again. After **Rotate key**, every site needs the new snippet |
| The bubble opens empty, and the console mentions `frame-ancestors` | This exact address is not in **Allowed websites** | Add it: scheme, subdomain and port must match |
| The same, only inside a site editor or preview | The page is shown inside another site's frame | Open the preview in its own tab |
| The bubble opens empty, and the console mentions `frame-src` or `default-src` | The site's own policy | [content-security-policy.md](content-security-policy.md) |
| Blue bubble on the right, though the portal says otherwise | `connect-src`, a network failure, or a setting changed in the last minute | Check the console, wait a minute and reload |
| A plain button at the end of the page | `style-src` | [content-security-policy.md](content-security-policy.md) |
| Two bubbles | Two different keys | Remove the old snippet. Also look in plugins, tag managers and builder settings |
| It disappears after clicking a link | The site swaps the page body | [platforms.md](platforms.md), "Sites that swap the page body" |
| It covers another button | Both use the same corner | The user changes **Position** in the portal, or you move the site's own button |
| It opens, but nobody answers | The chat has no published agent | The user checks the **Agents** tab in the portal |
| Wrong language | An earlier rule in the list wins | [language-and-pages.md](language-and-pages.md) |

To tell a site problem from a chat problem, open the chat's own test page: `test_page_url` from `ai_webchat_widget_list`, or **Install → Open test page** in the portal. If the chat works there, the problem is on the site or in **Allowed websites**.

The **Activity** tab in the portal lists rejected sites, blocked bots and limits. An empty list does not prove that the site is allowed: the browser may stop the chat before it can report anything.
