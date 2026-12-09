# Privacy

This plugin connects a Dify workspace to the Algo Trader Tools API at `api.algotradertools.com`. Algo Trader Tools is
operated by Magic Colours Limited, Lee Garden Two, 28 Yun Ping Road, Causeway Bay, Hong Kong. The full policy is at
[algotradertools.com/privacy](https://algotradertools.com/privacy).

## What the plugin sends

- **Your API key** (`att_…`), as a Bearer token on every request. Dify stores it as an encrypted credential of your
  workspace. The plugin itself stores nothing, and it never puts the key into a message, a log line or an error.
- **The tool's inputs**: IDs of accounts, copiers and followers, copier names and follower rules (lot sizing, stop loss
  and take profit settings, symbol, magic number, comment and session filters, symbol mappings), paging cursors.
- The plugin's name and version in the `User-Agent` header.

The plugin sends no MetaTrader or broker passwords: connecting accounts is not one of its tools and happens in the
Algo Trader Tools app.

## What comes back

The API's answers, which Dify shows to the model or passes on to later workflow nodes: your trading accounts' names,
platforms, broker servers, account numbers, balance, equity, margin and open positions count; your copiers and
followers with their rules and status; and copy events (symbol, side, volume, prices, tickets, the broker's answer).
This is financial data about your own trading accounts. It reaches whatever your Dify app does with tool output, for
example the model provider you use, so give an agent only the tools it needs.

## How it is used

Algo Trader Tools processes the requests to run the service: to show and change your copiers and followers, and to
keep the usual request logs (IP address, endpoint, time, request ID) for security and support. It does not use them
for advertising and does not sell them. Details, retention and your rights are in the
[privacy policy](https://algotradertools.com/privacy).

## Contact

[support@algotradertools.com](mailto:support@algotradertools.com)
