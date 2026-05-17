# polymarket

[Polymarket](https://polymarket.com) 命令行工具：离线生成私钥、通过代码部署 **Deposit Wallet**，以及对单个 Event 批量下单。

仅使用 **Deposit Wallet（POLY_1271）** 流程：订单签名类型固定为 `3`，CLOB API Key 在运行时自动派生，无需手动配置 `CLOB_API_KEY` / `CLOB_SECRET` / `CLOB_PASS_PHRASE`。

> 执行 `trade --execute` 前请先阅读 [需求文档](docs/requirements.md) 与 [开发文档](docs/development.md)。**本工具不构成任何投资建议。**

---

## 子命令一览

| 命令 | 用途 | 是否需要私钥 / 联网 |
|------|------|--------------------|
| `polymarket keygen` | 离线生成一个新的以太坊私钥与地址 | 否 / 否 |
| `polymarket deploy-wallet` | 部署 Deposit Wallet（`WALLET-CREATE`）并提交合并的 token 授权批次（`WALLET`） | 是（私钥 + Builder API）/ 是 |
| `polymarket trade --event-url <URL>` | 预览将下哪些单（不真实下单） | 否 / 是（Gamma + CLOB 只读） |
| `polymarket trade --event-url <URL> --execute` | 按规则批量下单（POLY_1271） | 是 / 是 |
| `polymarket pick <slug>` | 交互式选择 Market / Outcome 并买入指定份额 | 下单时需私钥 / 是 |
| `polymarket positions` | 列出持仓；已结算用 redeem，未结算用 CLOB 卖出 | 是 / 是 |
| `polymarket positions --list-only` | 仅列出持仓（含 REDEEM / SELL 标记），不操作 | 是 / 是 |
| `polymarket withdraw --to-owner --all` | 将 Deposit Wallet 的 pUSD 转回 owner EOA | 是 / 是 |
| `polymarket withdraw --to <ADDR> --amount <N>` | 将指定数量 pUSD 转到任意地址 | 是 / 是 |

命令之间的关系：

```
keygen  →  得到 EOA 私钥
              ↓
deploy-wallet  →  得到 Deposit Wallet 地址（写入 POLYMARKET_DEPOSIT_WALLET）
              ↓
（polymarket.com 充值 pUSD；approve 默认由 deploy-wallet 一笔 WALLET 批次完成）
              ↓
trade --execute  →  用 Deposit Wallet 下单
```

---

## `polymarket deploy-wallet` 说明

### 做什么

`deploy-wallet` 用你在 `.env` 里配置的 **EOA 私钥**（`POLYMARKET_PRIVATE_KEY`），向 Polymarket **Builder Relayer** 依次：

1. 如需则提交 **`WALLET-CREATE`**，在 Polygon 上部署 **Deposit Wallet**（ERC-1967 代理）。
2. 提交 **一条 `WALLET` 批次**，合并 11 笔标准授权（pUSD `approve` + CTF `setApprovalForAll`，覆盖标准 / neg-risk Exchange、Neg Risk Adapter 与 Collateral Adapter；后两者的 `setApprovalForAll` 是 redeem 所必需）。

钱包已部署时仍会默认提交授权批次（可用 `--skip-approvals` 跳过）。成功后把 **Deposit Wallet 地址** 写入 `POLYMARKET_DEPOSIT_WALLET`，即可 `trade --execute` / `pick` 下单。

本命令 **不会**：

- 往钱包充值 pUSD（见下文步骤 3）
- 自动修改 `.env` 文件（请自行粘贴地址）

`trade` **不会** 在下单时顺带部署 Deposit Wallet；必须先完成 `deploy-wallet`（或网站等价流程），再配置 `POLYMARKET_DEPOSIT_WALLET`。

### 需要什么环境变量

仅 **`deploy-wallet`** 会用到 Builder Relayer 相关变量；**`trade` 不需要** 下面这些。

| 变量 | 必填 | 说明 |
|------|------|------|
| `POLYMARKET_PRIVATE_KEY` | 是 | EOA 私钥（`0x` 前缀）；也是即将部署的 Deposit Wallet 的 owner / signer。 |
| `POLY_BUILDER_API_KEY` | 是 | Polymarket Builder API Key。 |
| `POLY_BUILDER_API_SECRET` | 是 | Builder API Secret。 |
| `POLY_BUILDER_PASSPHRASE` | 是 | Builder API Passphrase。 |
| `POLYMARKET_RELAYER_URL` | 否 | Relayer 地址，默认 `https://relayer-v2.polymarket.com`。 |
| `POLYMARKET_CHAIN_ID` | 否 | 链 ID，默认 `137`（Polygon mainnet）。 |
| `POLYMARKET_DEPOSIT_WALLET` | 否 | **执行前不必填写**；成功后再把输出地址写入此处。 |

Builder 凭证在 [Polymarket 开发者 / Builder 文档](https://docs.polymarket.com) 中申请；具体入口以官网为准。

示例（`.env` 片段）：

```env
POLYMARKET_PRIVATE_KEY=0xabc123...
POLYMARKET_CHAIN_ID=137
POLYMARKET_RELAYER_URL=https://relayer-v2.polymarket.com
POLY_BUILDER_API_KEY=your-key
POLY_BUILDER_API_SECRET=your-secret
POLY_BUILDER_PASSPHRASE=your-passphrase
```

### 用法与参数

```bash
# 标准用法：提交部署并轮询链上确认（默认最多约 2 分钟）
polymarket deploy-wallet

# 机器可读输出（脚本 / CI 用）
polymarket deploy-wallet --json

# 只提交 Relayer 请求，不等待确认
polymarket deploy-wallet --no-wait

# 调整轮询（默认 --max-polls 60，--poll-frequency-ms 2000）
polymarket deploy-wallet --max-polls 30 --poll-frequency-ms 3000

# 只部署，不提交 token 授权批次
polymarket deploy-wallet --skip-approvals
```

| 参数 | 说明 |
|------|------|
| `--json` | 输出 JSON，含 `address`、`alreadyDeployed`、部署/授权交易 ID 等。 |
| `--no-wait` | 提交后立即返回，不调用 Relayer 轮询确认。 |
| `--skip-approvals` | 跳过 `WALLET` 授权批次（仅部署或仅确认已部署）。 |
| `--max-polls` | 等待确认时的最大轮询次数（默认 `60`）。 |
| `--poll-frequency-ms` | 轮询间隔毫秒（默认 `2000`，SDK 侧要求 ≥ 1000）。 |

### 输出示例

成功部署（人类可读）：

```
Deposit Wallet deployment submitted.
Deposit Wallet : 0x1234...abcd
Transaction ID : tx-id-...
Transaction Hash: 0x...

Next steps:
  1. Write the address above into your .env:
       POLYMARKET_DEPOSIT_WALLET=0x1234...abcd
  2. CTF / Exchange approvals were submitted with this command (unless --skip-approvals).
  3. Fund the Deposit Wallet with pUSD via polymarket.com Deposit.
```

链上已存在同一 EOA 的 Deposit Wallet（幂等，退出码仍为 `0`）：

```
Deposit Wallet already deployed — skipping submission.
Deposit Wallet : 0x1234...abcd
...
```

`--json` 示例：

```json
{
  "address": "0x1234...abcd",
  "alreadyDeployed": false,
  "transactionId": "tx-id-...",
  "transactionHash": "0x..."
}
```

### 退出码

| 码 | 含义 |
|----|------|
| `0` | 部署已提交或链上已存在 Deposit Wallet（已打印地址）。 |
| `1` | Relayer HTTP 失败（鉴权、4xx/5xx 等）；见 stderr 详情。 |
| `2` | 配置错误（缺少私钥 / Builder 凭证，或不支持的 `chain_id`）。 |

### 实现说明

`deploy-wallet` 使用仓库内自实现逻辑（对齐 TS `@polymarket/builder-relayer-client`）：

- **CREATE2 地址推导**：`deposit_wallet_derive.py`（与 TS `deriveDepositWalletAddress` 一致）
- **Relayer HTTP**：`relayer_http.py`（`GET /deployed`、`GET /nonce`、`POST /submit` 的 `WALLET-CREATE` 与 `WALLET` 批次、轮询）
- **授权批次**：`trading_contracts.py`、`deposit_wallet_approvals.py`、`deposit_wallet_sign.py`（11 笔授权合并为一条 `WALLET`）
- **Builder 鉴权**：`py-builder-signing-sdk`（`POLY_BUILDER_*` 三件套）

**不依赖** PyPI `py-builder-relayer-client` 的 Deposit Wallet 方法。

**备选（网站）**：仍可在 [polymarket.com](https://polymarket.com) 用同一 EOA 在 **Settings** 复制 Deposit Wallet 地址；与 CLI 二选一即可。

---

## 安装

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
# 编辑 .env：至少填 POLYMARKET_PRIVATE_KEY；若要用 deploy-wallet，再填 Builder 三件套
```

---

## 从零到第一笔交易（完整 6 步）

> 若你已有 Deposit Wallet 地址和 pUSD / 授权，可直接跳到 **步骤 5**。

### 步骤 1：生成（或选择）一个 EOA 私钥

```bash
polymarket keygen
```

输出示例：

```
Private Key : 0xabc123...
Address     : 0xDEF456...
```

将私钥保存到安全位置（密码管理器、硬件钱包等）。它**只显示一次**，并写入 `.env` 的 `POLYMARKET_PRIVATE_KEY`。

### 步骤 2：部署 Deposit Wallet

**方式 A — 命令行（推荐，需 Builder API）**

1. 在 `.env` 中配置 `POLYMARKET_PRIVATE_KEY` 以及 `POLY_BUILDER_API_KEY` / `POLY_BUILDER_API_SECRET` / `POLY_BUILDER_PASSPHRASE`（见上文 [`deploy-wallet` 说明](#polymarket-deploy-wallet-说明)）。
2. 执行：

```bash
polymarket deploy-wallet
```

3. 将输出的 **Deposit Wallet 地址**（不是 EOA 地址）写入 `.env`：

```env
POLYMARKET_DEPOSIT_WALLET=0x...
```

**方式 B — 网站（更习惯网页时）**

1. 访问 [polymarket.com](https://polymarket.com)，用步骤 1 的私钥连接钱包。
2. 按提示创建账户，平台会部署 Deposit Wallet（ERC-1967 代理）。
3. 在 **Settings** 复制 **Deposit Wallet 地址**，写入 `POLYMARKET_DEPOSIT_WALLET`。

### 步骤 3：往 Deposit Wallet 充值 pUSD

通过 polymarket.com 的 **Deposit** 把 pUSD 充到 **Deposit Wallet 地址**。

> ⚠ 资金**必须**在 Deposit Wallet 上。EOA 上的 pUSD **不会**计入 CLOB 买力。

### 步骤 4：授权交易合约（默认由 CLI 完成）

在 Polygon mainnet（`137`）上执行 `polymarket deploy-wallet` 时，会默认提交一条 **`WALLET` 批次**，为 Deposit Wallet 完成 pUSD / CTF 对 Exchange 与 Adapter 的标准授权。已部署的钱包再次运行该命令也会提交授权（除非 `--skip-approvals`）。

备选：在 polymarket.com 完成一次小额交易，由网站代发等价授权。

> ⚠ 授权必须由 **Deposit Wallet** 发出。EOA 的 `approve()` **无效**。

### 步骤 5：确认 `.env` 交易相关配置

`trade --execute` 至少需要：

```env
POLYMARKET_PRIVATE_KEY=0xabc123...
POLYMARKET_DEPOSIT_WALLET=0x...   # 步骤 2 得到

POLYMARKET_CHAIN_ID=137
CLOB_API_URL=https://clob.polymarket.com
GAMMA_API_URL=https://gamma-api.polymarket.com

MIN_PROB=0.80
MAX_PROB=0.95
POLYMARKET_API_KEY_NONCE=0

# 可选：访问 Gamma / CLOB / Relayer 时走 HTTP(S) 代理
# POLYMARKET_PROXY=http://127.0.0.1:7890
```

> ⚠ **不需要** 手动填写 `CLOB_API_KEY` / `CLOB_SECRET` / `CLOB_PASS_PHRASE` —— 首次下单时由私钥向 CLOB **derive/create**，并缓存到本地 **`.polymarket/clob_credentials.json`**（可用 `POLYMARKET_CLOB_CREDS_FILE` 改路径）。之后复用缓存，避免每次 `Could not create api key` 的 400 日志。

### 步骤 6：预览 → 执行

先预览（默认干跑，可不配私钥）：

```bash
polymarket trade --event-url https://polymarket.com/sports/nba/nba-phi-nyk-2026-05-06
```

输出示例：

```
Resolving event slug: nba-phi-nyk-2026-05-06
Event: NBA — PHI @ NYK 2026-05-06 (id=12345, markets=5)

Preview — 2 order(s) to place:

Market                                                       Outcome                       BestAsk  Size
-------------------------------------------------------------------------------------------------------
Will PHI win?                                                Yes                              0.83     1
Total points over 220.5?                                     Under                            0.91     1

[Dry-run] No orders placed. Re-run with --execute to place them.
```

确认后真实下单：

```bash
polymarket trade --event-url https://polymarket.com/sports/nba/nba-phi-nyk-2026-05-06 --execute
```

---

## 交互式单笔下注（`pick`）

在已配置 `POLYMARKET_PRIVATE_KEY` 与 `POLYMARKET_DEPOSIT_WALLET` 的前提下：

```bash
polymarket pick nba-phi-nyk-2026-05-06
# 或完整 URL
polymarket pick https://polymarket.com/sports/nba/nba-phi-nyk-2026-05-06
```

流程：列出该 Event 下可交易 Market → 输入编号选 Market → 选 Outcome（显示卖一价）→ 输入买入份额 → 预览 → **y/n 确认后下单**（FOK 限价 = 当前 best ask，须立即全部成交否则取消）。

与 `trade` 的区别：`pick` 不套用 [0.80, 0.95] 概率过滤，份额由你指定，每次只买一笔。

---

## 持仓、卖出与赎回（`positions`）

在已配置 `POLYMARKET_PRIVATE_KEY` 与 `POLYMARKET_DEPOSIT_WALLET` 的前提下，从 [Data API](https://docs.polymarket.com/market-data/overview) 拉取当前持仓并交互式退出仓位：

```bash
# 列出持仓，并可选卖出或 redeem
polymarket positions

# 仅查看，不操作
polymarket positions --list-only
```

列表中每条持仓会标注 **`REDEEM`** 或 **`SELL`**（由 Data API 的 `redeemable` 字段决定）：

| 标记 | 含义 | 操作 |
|------|------|------|
| `REDEEM` | 市场已结算 | 经 Builder Relayer 提交 `WALLET` 批次，调用 collateral adapter 赎回整仓为 pUSD |
| `SELL` | 市场未结算 | CLOB FOK 限价卖单（best bid），可全部或部分卖出 |

**Redeem** 还需与 `deploy-wallet` 相同的 Builder 凭证：`POLY_BUILDER_API_KEY`、`POLY_BUILDER_API_SECRET`、`POLY_BUILDER_PASSPHRASE`、`POLYMARKET_RELAYER_URL`。

流程：列出所有 `size > 0` 的持仓 → 输入编号（`0` 退出）→ 若 `REDEEM` 则确认后提交链上赎回；若 `SELL` 则选择份额 → 预览 → **y/n 确认后下单**。

可选环境变量：`DATA_API_URL`（默认 `https://data-api.polymarket.com`）。

---

## 资金转出（`withdraw`）

把 Deposit Wallet 内的 **pUSD** 通过 Builder Relayer 的 `WALLET` 批次转出。链上动作是 pUSD 的 `transfer(address,uint256)`（6 位小数）；不需要任何额外授权。

```bash
# 把全部 pUSD 转回 owner EOA（POLYMARKET_PRIVATE_KEY 派生地址）
polymarket withdraw --to-owner --all

# 把指定数量转到任意地址
polymarket withdraw --to 0xRecipient... --amount 25.5

# 跳过交互式确认（适合脚本化）
polymarket withdraw --to-owner --amount 1 --yes
```

前置条件与 redeem 相同：`POLYMARKET_PRIVATE_KEY`、`POLYMARKET_DEPOSIT_WALLET`、`POLY_BUILDER_API_KEY`、`POLY_BUILDER_API_SECRET`、`POLY_BUILDER_PASSPHRASE`、`POLYMARKET_RELAYER_URL`，且 `POLYMARKET_CHAIN_ID=137`。

`--all` 默认通过 CLOB 的 `get_balance_allowance` 读取余额；若同时配置可选的 `POLYGON_RPC_URL`，则改为直接调用 `pUSD.balanceOf` 的 `eth_call`，以避免 CLOB 缓存因未结订单而偏低。

注意：

- 转到 owner EOA 后，资金不再属于 Deposit Wallet，CLOB 不会把它计入买入力。
- 大额转出前请确认没有未完成的 CLOB 挂单。
- 本期暂不支持跨链桥提现（参见 Polymarket bridge withdraw 文档）。

---

## 常用选项

```bash
# 交互式单笔（确认后下单）
polymarket pick <event-slug>

# 列出持仓 / 卖出或 redeem
polymarket positions
polymarket positions --list-only

# 自定义概率窗口
polymarket trade --event-url <URL> --min-prob 0.85 --max-prob 0.95 --execute

# 轮换 CLOB API Key（用不同 nonce 派生一套新的 credentials）
polymarket trade --event-url <URL> --execute --api-key-nonce 1

# deploy-wallet：JSON 输出 + 不等待链上确认
polymarket deploy-wallet --json --no-wait
```

---

## 测试

```bash
pytest
```

---

## 故障排查

| 现象 | 排查方向 |
|------|---------|
| `deploy-wallet` 退出码 `1`，Relayer HTTP 错误 | 检查 Builder 凭证、网络、`POLYMARKET_RELAYER_URL`；确认 Relayer 返回 200。 |
| `deploy-wallet` 退出码 `2`，提示缺少 Builder 凭证 | 在 `.env` 填写 `POLY_BUILDER_API_KEY` / `POLY_BUILDER_API_SECRET` / `POLY_BUILDER_PASSPHRASE`。 |
| `deploy-wallet` 退出码 `2`，不支持的 chain_id | 当前支持 Polygon `137` 与 Amoy `80002`。 |
| `deploy-wallet` 显示 already deployed | 正常：跳过部署，仍会默认提交授权批次；把地址写入 `POLYMARKET_DEPOSIT_WALLET`。 |
| `--execute requires the following env vars: ...` | 检查 `POLYMARKET_PRIVATE_KEY` 与 `POLYMARKET_DEPOSIT_WALLET`（须先完成步骤 2）。 |
| 订单 `not enough balance` | pUSD 须在 **Deposit Wallet**；工具下单前会自动 sync CLOB 余额缓存。 |
| 订单 `invalid signature` | `POLYMARKET_DEPOSIT_WALLET` 须为 Deposit Wallet 地址，不能填 EOA。 |
| 订单 `allowance missing` | 运行 `polymarket deploy-wallet`（勿加 `--skip-approvals`），或于 polymarket.com 完成一次交易触发授权。 |
| Gamma 找不到 event | 确认 URL 来自当前可访问的活动页，slug 拼写正确。 |
