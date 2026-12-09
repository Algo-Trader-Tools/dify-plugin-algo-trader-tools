# Algo Trader Tools for Dify

**Author:** algotradertools · **Version:** 0.1.0 · **Type:** tool · **Source:** [github.com/Algo-Trader-Tools/dify-plugin-algo-trader-tools](https://github.com/Algo-Trader-Tools/dify-plugin-algo-trader-tools)

[Algo Trader Tools](https://algotradertools.com/) is a cloud trade copier for MetaTrader 4 and MetaTrader 5. It copies a master account's trades to follower accounts, each with its own lot sizing, stop loss and take profit, symbol and session rules. This plugin brings its [REST API](https://algotradertools.com/docs) to Dify. An agent can check on your accounts or pause a copier, and a workflow can report what was copied today or set up followers.

The plugin does not open, close or size trades itself. Its tools set up copiers and followers and read what the copier engine did. You connect MetaTrader accounts in the Algo Trader Tools app, and broker passwords never go through Dify.

## Tools

| Tool | What it does |
|---|---|
| List accounts | Your connected MetaTrader accounts with status, role, balance and equity |
| Retrieve an account | One account with its freshest figures |
| Disconnect an account | Stops its terminal and deletes the account with its stored history |
| List dedicated IPs | Your dedicated IPs and the accounts on each |
| Move an account onto a dedicated IP | Routes an account through a dedicated IP, or back to a direct connection |
| List copiers | Your copiers with their followers |
| Create a copier | A new copier for a master account, with no followers yet |
| Retrieve a copier | One copier with its master, followers and what the engine reports |
| Update a copier | Rename, pause or resume a copier |
| Delete a copier | Deletes it; optionally closes every copy first |
| List followers | A copier's followers |
| Add a follower | Attaches an account to a copier with its own copy rules |
| Retrieve a follower | One follower's rules and status |
| Update a follower | Changes rules, or pauses and resumes the follower |
| Remove a follower | Detaches it; optionally closes its copies first |
| List copy events | What the engine copied, or decided not to copy, newest first |

These are the same operations as the [Algo Trader Tools MCP server](https://algotradertools.com/docs/mcp). Every tool returns a short summary as text, the API's answer as JSON, and each top-level field as an output variable for later workflow nodes.

## Setup

1. Sign up at [algotradertools.com](https://algotradertools.com/) and connect your MetaTrader accounts in the app.
2. In the app, open **API keys** and create a key. Give it only the scopes it needs ([scopes](https://algotradertools.com/docs/authentication#scopes)):
   - `accounts:read` and `copiers:read` for reports and questions,
   - `copiers:write` to create, change, pause and delete copiers and followers,
   - `accounts:write` to disconnect accounts or move them onto dedicated IPs.
3. In Dify, install **Algo Trader Tools** from the Marketplace, open **Tools → Algo Trader Tools → Authorize** and paste the key (`att_…`). Dify checks it against the API when you save it.

The plugin talks to one host only, `api.algotradertools.com`, over HTTPS.

## Using it

**In an agent**, add the tools you want the model to have. For an assistant that only answers questions, add the list and retrieve tools and give it a read-only key. Some example requests:

- "How are my accounts doing? Show balance and equity."
- "Pause the Gold strategy copier."
- "Why didn't the last trade copy to my prop account?" (List copy events shows the engine's reason.)
- "Add my funded account to the Gold strategy copier at 0.5% risk per trade, buys only, London session."

**In a workflow**, use a tool node per call. For example: Schedule → List accounts → LLM (summarise) → Slack or email. Or: a webhook from your CRM → Add a follower. IDs come from the list tools (`data[].id`).

### Text inputs for lists and rules

Dify passes tool inputs as text, so a few follower rules take a simple text format:

| Field | Write |
|---|---|
| `symbols`, `comments` | `EURUSD, XAUUSD` or `["EURUSD", "XAUUSD"]` |
| `magics` | `1001, 1002` or `[1001, 1002]` |
| `sessions` | `[{"days": [0, 1, 2, 3, 4], "start": "07:00", "end": "16:30"}]` (0 is Monday) |
| `symbol_map` | `XAUUSD=GOLD, US30=DJ30` or `{"XAUUSD": "GOLD"}` |
| `max_lot`, stop and take-profit distances | a number, or `none` to clear it |
| Yes/no fields | `true` or `false`; leave empty to keep the default or the current setting |

`[]` or `{}` clears a list or map. An empty field is not sent, so on **Update a follower** it leaves that rule as it is.

## Safety

- These tools change how real trading accounts copy. Give an agent only the tools and scopes it needs. For anything that only reads, use a key without the write scopes, and the write tools will fail with `insufficient_scope`.
- **Delete a copier** and **Remove a follower** with `close_positions: true` close the copies at market first. Without it, the copies stay open as ordinary positions.
- Pausing stops new copies only. Copies already open keep following the master's closes and changes.
- Revoke a key in the app if it may have leaked; it stops working at once.

## Errors

Failures come back with the API's message, its error code, a link to [the error reference](https://algotradertools.com/docs/errors) and the request ID. Field errors are listed per field, for example `- /lot_value: Use a number above 0 and up to 1000.` Each key can make 120 requests per minute ([limits](https://algotradertools.com/docs/limits)).

## Privacy

See [PRIVACY.md](PRIVACY.md) and the [Algo Trader Tools privacy policy](https://algotradertools.com/privacy).

## Support

Email [support@algotradertools.com](mailto:support@algotradertools.com) or open an issue on [GitHub](https://github.com/Algo-Trader-Tools/dify-plugin-algo-trader-tools/issues). Include the request ID from the error message.

## Risk

Trading foreign exchange and CFDs on margin carries a high level of risk and may not be suitable for every investor. Copying trades copies losses too. Read the [risk disclosure](https://algotradertools.com/risk-disclosure).
