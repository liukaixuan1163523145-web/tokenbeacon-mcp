# TokenBeacon MCP

[中文说明](README.md) · [Price explorer](https://tokenbeacon.cc/) · [Gateway dashboard](https://tokenbeacon.cc/rankings) · [MIT](LICENSE)

Compare LLM API relay quotes in CNY for a fixed workload. Filter by observed gateway reachability and replay a 24-hour latency snapshot offline. No API keys or inference requests are required.

## Quick start

Clone this repository and run the standard-library CLI with Python 3.11+.

```bash
git clone https://github.com/liukaixuan1163523145-web/tokenbeacon-mcp.git
cd tokenbeacon-mcp
python tokenbeacon_cli.py price gpt-5.4 --cache-percent 50 --min-uptime 99
python tokenbeacon_cli.py rank --sort p95 --save snapshot.json --report report.md
python tokenbeacon_cli.py rank --sort p95 --from-file snapshot.json --report replay.md
```

The default workload is one million input tokens and 100,000 output tokens. Cached input is part of the input total. Quotes are estimates for regular first-tier groups. When no cache price is available, the upstream service uses the ordinary input rate.

## MCP over stdio

Run `python -m pip install .` and configure your MCP client to launch `tokenbeacon-mcp` with no arguments. Alternatively, use the uvx configuration in the [main README](README.md). Try asking your assistant to compare gpt-5.4 offers with at least 99% gateway reachability and list the three lowest estimates with sample counts and P95.

- `compare_prices`, `gateway_status` and `claude_code_groups` use the hosted [TokenBeacon](https://tokenbeacon.cc/) read-only tools. A group name does not establish client compatibility.
- `gateway_rankings` calculates reachability and nearest-rank P50/P95 over a rolling 24-hour window from the [public snapshot](https://tokenbeacon.cc/data).
- `shortlist` joins up to 40 upstream price offers to eligible gateway records by station ID. It defaults to a 99% reachability threshold and sorts by estimated total cost, then P95.

**What is measured?** A valid gateway response can include an expected HTTP 401. Failures reduce the success ratio but do not enter latency percentiles. Each station needs 30 successful samples by default and a successful latest check within 20 minutes of the snapshot. Excluded stations include a reason. These observations do not establish model inference reliability, time to first token or speed from your location.

Only query parameters and public-data requests go to tokenbeacon.cc. Do not enter secrets. The software license covers the code, not third-party data. Run `python -m unittest -v` after installation for offline tests, including a real MCP stdio handshake.
