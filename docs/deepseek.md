# Crossly + DeepSeek

Run a [Crossly](https://crossly.net) reselling store with a DeepSeek model: crosspost listings to eBay, Poshmark,
Mercari, Depop and Etsy, read sales, answer offers and fix stock. DeepSeek's chat models support tool calling, so
they can drive the Crossly tools in three ways.

You need a DeepSeek API key (https://platform.deepseek.com) and a Crossly account
([free sign-up](https://crossly.net/register)).

## 1. LangChain agent with `langchain-crossly`

```bash
pip install -U langchain langchain-deepseek langchain-crossly
export DEEPSEEK_API_KEY="sk-..."
export CROSSLY_API_KEY="crossly_pat_live_..."   # Crossly → Settings → API & developers → Personal Access Tokens
```

```python
from langchain.agents import create_agent
from langchain_crossly import CrosslyToolkit

agent = create_agent(
    "deepseek:deepseek-chat",
    CrosslyToolkit(include_destructive=False).get_tools(),
    system_prompt="You help a reseller run their Crossly store. Prices are in dollars. Confirm before changing anything.",
)

result = agent.invoke({"messages": [("user", "How did sales go in the last 7 days, by marketplace?")]})
print(result["messages"][-1].content)
```

`include_destructive=False` leaves out delisting and answering offers; `read_only=True` keeps only the read tools.

## 2. LangChain agent with the full Crossly MCP server

The hosted MCP server at `https://crossly.net/mcp` exposes the whole Crossly API. With a personal access token as a
Bearer header:

```bash
pip install -U langchain langchain-deepseek langchain-mcp-adapters
```

```python
import asyncio, os
from langchain.agents import create_agent
from langchain_mcp_adapters.client import MultiServerMCPClient

async def main():
    client = MultiServerMCPClient({
        "crossly": {
            "transport": "streamable_http",
            "url": "https://crossly.net/mcp",
            "headers": {"Authorization": f"Bearer {os.environ['CROSSLY_API_KEY']}"},
        }
    })
    agent = create_agent("deepseek:deepseek-chat", await client.get_tools())
    result = await agent.ainvoke({"messages": [("user", "Which orders are waiting to ship?")]})
    print(result["messages"][-1].content)

asyncio.run(main())
```

## 3. An MCP client running a DeepSeek model

Any MCP client that can use DeepSeek models works with the hosted server. In [OpenCode](https://opencode.ai), pick a
DeepSeek model (for example `deepseek/deepseek-chat` after `opencode auth login` → DeepSeek) and add Crossly to
`opencode.json`:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": { "servers": { "crossly": { "type": "remote", "url": "https://crossly.net/mcp" } } }
}
```

Run `opencode mcp auth crossly` to sign in with OAuth. Ready-made skills and commands:
[crossly-dev/crossly-opencode](https://github.com/crossly-dev/crossly-opencode). The same server works in Cline,
Cherry Studio and other clients configured with a DeepSeek model: add a remote (Streamable HTTP) server with the URL
above, using OAuth or `Authorization: Bearer <token>`.

## Links

- Crossly MCP and agent guide: https://crossly.net/docs/mcp-agent
- MCP server source: https://github.com/crossly-dev/crossly-mcp
- DeepSeek API docs: https://api-docs.deepseek.com
