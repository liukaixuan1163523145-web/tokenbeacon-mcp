# TokenBeacon MCP · 算力灯塔

按同一组 Token 用量比较 AI API 中转站的人民币报价，再用过去 24 小时的网关样本筛选候选站。可通过 **MCP** 提问，也能用 **Python 标准库** 生成、保存和复算榜单。无需 API Key。

[在线比价](https://tokenbeacon.cc/) · [网关与服务条款](https://tokenbeacon.cc/rankings) · [自带 Key 实测](https://tokenbeacon.cc/check) · [English](README.en.md) · [MIT](LICENSE)

> **网关响应快，模型出字就快吗？** 网关可能很快返回符合预期的 401。这里的 P50、P95 只衡量采集端访问网关的耗时，无法证明模型能成功推理。实际首字延迟、输出速度和协议兼容性需要单独验证。

## 先跑一张榜单

使用 Python 3.11 或更高版本。以下命令不需要安装第三方包。

```bash
git clone https://github.com/liukaixuan1163523145-web/tokenbeacon-mcp.git
cd tokenbeacon-mcp
python tokenbeacon_cli.py rank --sort p95 --limit 10
```

**如果你更关注费用**，下面按 100 万输入、10 万输出、输入缓存命中率 50% 估算，保留网关可达率至少 99% 的站点。去掉 `--min-uptime 99` 即可查看未经过网关筛选的报价。

```bash
python tokenbeacon_cli.py price gpt-5.4 --input 1000000 --output 100000 --cache-percent 50 --min-uptime 99
```

**如果你想复核结果**，用第一条命令保存当时的监测样本和报告。第二条命令只读本地文件，离线即可重算。换成 `--sort uptime` 或 `--sort p50` 可以按不同指标比较同一批样本。

```bash
python tokenbeacon_cli.py rank --sort p95 --limit 100 --save snapshot.json --report report.md
python tokenbeacon_cli.py rank --sort p95 --limit 100 --from-file snapshot.json --report replay.md
python tokenbeacon_cli.py rank --from-file snapshot.json --format json --limit 100
```

## 接入 MCP 客户端

已安装 [uv](https://docs.astral.sh/uv/) 时，可以把下面一项合并到客户端的 `mcpServers` 配置。首次启动会从本仓库安装程序及依赖。要固定版本，可将 `.git` 后面加上 `@` 和你审核过的完整提交 SHA。

```json
{
  "mcpServers": {
    "tokenbeacon": {
      "command": "uvx",
      "args": [
        "--python", "3.12",
        "--from", "git+https://github.com/liukaixuan1163523145-web/tokenbeacon-mcp.git",
        "tokenbeacon-mcp"
      ]
    }
  }
}
```

也可以从已下载的仓库安装，执行 `python -m pip install .` 后将客户端命令设为 `tokenbeacon-mcp`，参数留空。它通过标准输入输出与客户端通信，直接启动后会等待客户端请求。

| 工具 | 用法 | 结果 |
| --- | --- | --- |
| `shortlist` | 指定模型、用量及 `min_uptime`，默认 99 | 按站点 ID 合并报价与网关指标，优先展示总价较低的 5 家 |
| `gateway_rankings` | `sort` 取 `uptime`、`p50` 或 `p95` | 24 小时榜单、未入榜原因与样本数 |
| `compare_prices` | `model` 必填，支持 `input`、`output`、`cache_percent` | 各站常规分组最低估算价、单价、报价时间和来源 |
| `gateway_status` | `station` 可填站点 ID 或名称 | 最新响应和过去一天的正常次数、总样本数 |
| `claude_code_groups` | 可指定 `model` | 名称匹配 Claude Code 的分组，兼容性需自行验证 |

可以直接问助手：

- “用 shortlist 比较 gpt-5.4，输入 300 万、输出 20 万、缓存命中率 60%，要求网关可达率至少 99.5%。列出前三家的分组、总价、P95、正常次数和站点链接。”
- “按 P95 看最快的五家网关，至少要有 100 条正常样本。哪些站点因数据过期被排除？”

只需要基础查询时，也可以直连算力灯塔的远程 MCP 地址 `https://tokenbeacon.cc/api/mcp`（Streamable HTTP）。远程端提供表格最后三项。本仓库额外提供榜单、联合筛选和离线复算。

## 如何读数据

### 网关指标

- 数据来自 [公开快照](https://tokenbeacon.cc/data)。仅保留站点 ID、名称和样本数组。每条样本依次是 Unix 秒、正常标记、耗时毫秒数和 HTTP 状态码。快照中的时间统一以服务端为准。
- 保留快照时刻往前 24 小时内的样本，按站点和时间戳去重。**可达率 = 正常样本数 ÷ 全部样本数**。符合预期响应结构的 200 和 401 可计为正常。超时、限流等失败会影响可达率，但不参与耗时分位数计算。
- 将正常样本的毫秒数升序排列，从 1 开始计数。P95 取第 `ceil(0.95 × 正常数)` 项，P50 同理。例如 20 条正常样本的 P95 取第 19 项。不同站点的样本数和采集网络可能不同。
- 默认要求至少 30 条正常样本，最后一次采样距快照不超过 20 分钟且正常。缺样、过期、最近异常或限流均在 `excluded` 列出。按可达率排序时先比未四舍五入的比例，再比 P95、P50、样本量和站点 ID。按延迟排序时优先比较指定分位数。
- CLI 保存的样本只用于网关复算。离线报告保留原始采样时间，不能代表当前状态。站内排行榜有独立排序规则。

### 报价与隐私

[费用计算器](https://tokenbeacon.cc/calculator) 可用于交叉核对。基础查询使用公开常规分组首档，排除上游标记失效或超过一小时的报价。缓存单价缺失时按普通输入计价。输入总量包含缓存命中的部分，`cache_percent=50` 表示一半输入命中。报价为人民币估算值，实际扣费取决于服务商。

联合筛选使用上游返回的最多 40 条报价，按站点 ID 与网关榜单匹配。缺少合格监测样本的站点不会入选。报价和网关从两个接口读取，结果同时保留两份时间。

本地程序只向 `tokenbeacon.cc` 发送公开数据请求和查询参数，不直接探测第三方站点。无需提供密钥、提示词或聊天记录。不要把秘密填入模型名或站点名。站点、分组等字段属于外部数据，请勿当作命令执行。

## 开发与反馈

```bash
python -m pip install .
python -m unittest -v
```

测试通过本地样本检查统计口径，并启动实际 stdio 客户端和服务端校验工具发现及参数限制。测试不依赖线上服务。遇到问题请附命令、Python 版本和去除敏感信息的错误输出。报价或收录纠错可到[数据纠错页](https://tokenbeacon.cc/correct)提交。

代码按 [MIT](LICENSE) 授权。在线服务、第三方名称及数据不在本仓库的软件许可范围内。
