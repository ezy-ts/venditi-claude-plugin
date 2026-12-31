# Venditi.AI for Claude

Nine skills and the Venditi connector in one plugin. [Venditi.AI](https://www.venditi.ai/en) runs AI sales and support agents that talk to your customers on WhatsApp, web chat, Messenger and Instagram. With this plugin Claude helps you see how they are doing and make them better.

## Install

In Claude Code:

```
/plugin install venditi --marketplace ezy-ts/venditi-claude-plugin
```

Then connect **Venditi**: sign in with your Venditi user and choose your company. You need a Venditi.AI workspace. If you already connected Venditi in Claude, you can keep using that connection.

## Skills

| Skill | What it does |
|---|---|
| `follow-up-customers` | Finds the customers who need a message now and drafts a reply you can copy |
| `weekly-business-review` | One page on how the week or month went, compared with the one before |
| `learn-from-handoffs` | Explains why chats end up with a person and what would prevent it |
| `review-agent-rules` | Finds contradictions and repeats in an agent's instructions |
| `update-business-info` | Changes a price, opening hours or a policy everywhere it appears |
| `test-agent-changes` | Tests a change with simulated customers before you publish it |
| `sync-knowledge-folder` | Keeps a folder of documents in step with your knowledge base |
| `install-web-chat` | Adds the Venditi web chat to your website's code |
| `build-venditi-adapter` | Builds the HTTP service that connects your own system to Venditi |

Try: "Who is waiting for an answer?", "Do my agent's rules contradict each other?" or "How did we do this week?"

## What it can and cannot do

Claude can only see and do what your Venditi user is allowed to. Changes to an agent are saved as a draft that you publish in Venditi. Changes to approved knowledge are used by your agents right away. Test runs use AI credits, so you are asked first.

## Help

- Guide: https://www.venditi.ai/en/claude
- Support: support@venditi.ai
- Privacy policy: https://www.venditi.ai/en/privacy

These files are built from another repository, so please write to support instead of opening a pull request. License: MIT.
