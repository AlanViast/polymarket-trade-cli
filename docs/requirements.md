# Polymarket CLI 工具 — 需求说明

## 1. 背景与目标

提供一套统一的命令行工具（`polymarket`），以子命令形式聚合多种 Polymarket 操作。初期主要功能是针对**某一个 Event（赛事活动页）**自动下单：在满足风险与价格条件时，对该 Event 下的多个 Market 分别买入 **至多 1 份（1 share）**，以减少手工逐个点选的成本。

典型入口示例：`https://polymarket.com/sports/nba/nba-phi-nyk-2026-05-06`

---

## 2. 术语

| 术语 | 含义 |
|------|------|
| Event | Polymarket 上聚合多个相关市场的一级页面；对应唯一 slug / 内部 ID。 |
| Market | Event 下的单个预测市场（如胜负、让分、总分等）。 |
| Outcome / 二元侧 | 二元市场通常有对立两侧（如 YES/NO 或 A 队赢/B 队赢），每侧对应可交易 token。 |
| Share | 该工具中指合约份额；**每个 Market 累计买入数量上限为 1 share**（见§5.2）。 |
| 卖一价（Best Ask） | 订单簿中卖方最优一档价格（最低挂单价）；本工具用它近似该 Outcome 的**即时买入成本**与 **隐含概率**。 |
| Deposit Wallet | ERC-1967 代理合约，由 Relayer 部署，是 POLY_1271 流程的资金账户与订单 maker。 |
| POLY_1271 | `signatureType = 3`；通过 ERC-1271 在 Deposit Wallet 合约层验证 CLOB 订单签名。 |

---

## 3. CLI 命令结构

工具以 `polymarket` 为顶层命令，通过子命令区分不同功能：

| 子命令 | 说明 |
|--------|------|
| `polymarket keygen` | 离线生成新的以太坊私钥与对应地址，输出到终端（不写磁盘）。 |
| `polymarket deploy-wallet` | 通过 Builder Relayer 部署 **Deposit Wallet**（`WALLET-CREATE`），并默认提交一条 **`WALLET` 批次**完成标准 token 授权；提示用户写入 `POLYMARKET_DEPOSIT_WALLET`。 |
| `polymarket trade` | 针对指定 Event 执行批量下单（原 `polymarket-event-buy` 功能）。 |
| `polymarket pick` | 交互式：输入 Event slug，终端选择 Market 与 Outcome，输入份额后确认下单。 |
| `polymarket positions` | 列出 Deposit Wallet 持仓；可选全部或按份额部分卖出（FOK @ best bid），已结算仓位走 `redeemPositions`。 |
| `polymarket withdraw` | 通过 Builder Relayer 的 `WALLET` 批次将 Deposit Wallet 的 pUSD 转到 owner EOA 或任意地址。 |

后续功能（如历史订单查询等）可继续新增子命令，无需重构顶层工具。

### 3.1 `keygen` 子命令

- 本地生成一个随机以太坊私钥（符合 EIP-55 校验和格式的地址）。
- 同时输出对应的 Polygon/Ethereum 地址。
- 生成结果仅打印到标准输出，**不写入任何文件**，由用户自行保存到安全位置。
- **完全离线**执行，不发起任何网络请求。

示例输出：

```
Private Key : 0xabc123...
Address     : 0xDEF456...

⚠ 请将私钥保存到安全位置，工具不会再次显示它。
```

### 3.2 `deploy-wallet` 子命令（代码创建 Deposit Wallet）

> **目标**：在无浏览器操作的前提下完成部署与标准授权；**充值 pUSD** 仍须在 polymarket.com（或桥）完成，`deploy-wallet` **不代替**充值。

- **前置条件**：`POLYMARKET_PRIVATE_KEY` 及 Builder 三件套；`POLYMARKET_DEPOSIT_WALLET` 执行前不必填写。
- **行为**：
  1. 若未部署：提交 **`WALLET-CREATE`** 并等待确认（可 `--no-wait`）。
  2. 除非 `--skip-approvals`：在 Polygon（`137`）上提交 **一条 `WALLET` 批次**，合并 11 笔 `approve` / `setApprovalForAll`（含 Neg Risk Adapter 与 Collateral Adapter 的 ERC1155 授权，后者为 redeem 所必需）。
  3. 打印 Deposit Wallet 地址及部署/授权交易 ID；提示写入 `POLYMARKET_DEPOSIT_WALLET`。
- **幂等**：若已部署，**不重复** `WALLET-CREATE`，但 **默认仍提交** 授权批次（与网站首次交易等价，链上重复授权通常安全）。
- **与网站路径的关系**：Relayer/SDK 不可用或用户偏好图形界面时，仍可在 polymarket.com 用同一 EOA 完成等价部署并于 **Settings** 复制地址；代码路径与网站路径 **二选一**。
- **实现依赖**：以 **当前 PyPI 与官方文档** 为准，`py-builder-relayer-client`（或对 Relayer REST 的等价封装）需提供与 Deposit Wallet 对应的部署与预期地址接口；见 [开发文档](./development.md) §3.5。

示例（占位，具体 flags 以实现为准）：

```
polymarket deploy-wallet
polymarket deploy-wallet --skip-approvals
```

### 3.3 `pick` 子命令（交互式单笔下注）

- **输入**：Event slug 或 polymarket URL（位置参数）。
- **流程**：
  1. 通过 Gamma API 拉取 Event，列出 **可交易** Market（`active` 且未 `closed`/`archived`）。
  2. 用户在终端按编号选择 **一个** Market。
  3. 展示该 Market 各 Outcome 及 CLOB **卖一价**；用户选择一侧（无卖盘的一侧不可选）。
  4. 用户输入 **买入份额**（`Decimal`，须大于 0；若存在 `minimum_order_size` 则不得低于该值）。
  5. 打印订单预览（含名义金额 `size × best_ask`），**y/n 确认** 后下单；取消则不下单。
- **与 `trade` 的差异**：不应用 §5.3 的 [0.80, 0.95] 区间过滤；不限制每 Market 1 share；每次仅下一笔订单。
- **定价**：限价 = 确认时刻的 **best ask**（FOK），与 `trade` 执行器一致。

```
polymarket pick nba-phi-nyk-2026-05-06
polymarket pick <slug> --api-key-nonce 1
```

### 3.4 `positions` 子命令（持仓与卖出）

- **数据源**：Polymarket Data API `GET /positions?user={POLYMARKET_DEPOSIT_WALLET}`（可配置 `DATA_API_URL`）。
- **流程**：
  1. 拉取 `size > 0` 的持仓并编号列出（市场、Outcome、份额、现价）。
  2. 用户选择仓位（`0` 退出）；`--list-only` 时到此结束。
  3. 选择 **全部卖出** 或 **部分卖出**（份额不超过持仓，且不低于市场 `min_order_size`）。
  4. 以 CLOB **买一价** 为 FOK 限价预览，**y/n 确认** 后提交卖单。
- **下单**：`place_sell_order`（`Side.SELL`，`OrderType.FOK`）；卖出前 `update_balance_allowance(CONDITIONAL, token_id)`。

```
polymarket positions
polymarket positions --list-only
polymarket positions --api-key-nonce 1
```

### 3.5 `trade` 子命令

针对指定 Event 批量下单，详见第 5 节功能需求。主要参数：

```
polymarket trade --event-url <URL>            # 仅预览（默认干跑）
polymarket trade --event-url <URL> --execute  # 实际下单
polymarket trade --event-url <URL> --execute --min-prob 0.85 --max-prob 0.95
polymarket trade --event-url <URL> --execute --api-key-nonce 1
```

---

## 4. 钱包与鉴权需求

### 4.1 钱包类型：仅支持 Deposit Wallet（POLY_1271）

- 本工具**仅**使用 Polymarket 新版 **Deposit Wallet** 流程（`signatureType = 3`，即 `POLY_1271`）。
- 不兼容旧版 EOA（`signatureType=0`）、Proxy（`signatureType=1`）或 Gnosis Safe（`signatureType=2`）。
- Deposit Wallet 是 ERC-1967 代理合约，通过 Relayer `WALLET-CREATE` 部署；订单通过 ERC-1271 在合约层验签。

#### 4.1.1 Deposit Wallet 部署

**首选（代码路径）**：执行 **`polymarket deploy-wallet`**（§3.2），由工具通过 Builder Relayer 发起 **`WALLET-CREATE`**，在链上部署 ERC-1967 代理合约；将命令输出的地址写入 `.env` 的 `POLYMARKET_DEPOSIT_WALLET`。

**备选（网站路径）**：在 Relayer SDK 尚未接入或仅需临时操作时，用户可在 polymarket.com 使用同一 EOA 登录或注册，由平台代为部署，并在 **Settings** 复制 **Deposit Wallet** 地址写入 `POLYMARKET_DEPOSIT_WALLET`。

**与 `trade` 的边界**：`trade` **不会**隐含部署 Deposit Wallet——执行 `--execute` 前必须先具备有效的 `POLYMARKET_DEPOSIT_WALLET`（由 `deploy-wallet` 或网站完成）。接入 `deploy-wallet` 后 **`trade` 的命令行与环境变量契约保持不变**。

> **说明**：早期 PyPI 上的 `py-builder-relayer-client` 曾一度仅暴露 Safe 相关封装；实现 `deploy-wallet` 时应升级到 **文档与官方示例对齐** 的版本，或按需直接调用 Relayer HTTP API，详见开发文档 §3.5。

#### 4.1.2 资金与授权要求

- pUSD **必须**存放在 Deposit Wallet 地址，而非 EOA 地址；EOA 上的余额不计入交易买力。
- 合约授权必须以 Deposit Wallet 为 sender。首选 `polymarket deploy-wallet` 的 **`WALLET` 批次**；备选 polymarket.com 小额交易触发。

### 4.2 CLOB API Key：运行时动态派生，无需预配置

- CLOB L2 所需的 `apiKey / secret / passphrase` 由程序在运行时**动态派生**，用户**无需**在 `.env` 中手动填写。
- 派生流程：
  1. 用私钥对 `ClobAuthDomain` EIP-712 结构体签名（L1 认证）。
  2. 调用 `create_or_derive_api_key()` 获取 credentials（有则派生，无则创建）。
  3. credentials 仅在进程内存中使用，**不写入磁盘**，不出现在任何日志中。
- nonce 默认使用 `0`（同私钥同 nonce 永远得到同一套 credentials，幂等）。如需轮换 Key，通过 `--api-key-nonce <N>` 参数指定不同 nonce。

### 4.3 环境变量最小集合

`trade --execute` 必须配置的变量：

| 变量 | 说明 |
|------|------|
| `POLYMARKET_PRIVATE_KEY` | EOA 私钥（十六进制，0x 前缀）；Deposit Wallet 的 owner / signer。 |
| `POLYMARKET_DEPOSIT_WALLET` | Deposit Wallet 地址（`deploy-wallet` 输出或 polymarket.com Settings 复制）。 |

可选变量（带默认值）：

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `POLYMARKET_CHAIN_ID` | `137` | Polygon mainnet。 |
| `CLOB_API_URL` | `https://clob.polymarket.com` | CLOB 服务地址。 |
| `GAMMA_API_URL` | `https://gamma-api.polymarket.com` | Gamma 元数据地址。 |
| `MIN_PROB` | `0.80` | 价格过滤下限。 |
| `MAX_PROB` | `0.95` | 价格过滤上限。 |
| `POLYMARKET_API_KEY_NONCE` | `0` | CLOB API Key 派生 nonce。 |

以下变量**不再需要**用户配置：

| 变量（已移除） | 原因 |
|---------------|------|
| `CLOB_API_KEY` | 运行时动态派生。 |
| `CLOB_SECRET` | 运行时动态派生。 |
| `CLOB_PASS_PHRASE` | 运行时动态派生。 |
| `POLYMARKET_FUNDER_ADDRESS` | 改用语义更明确的 `POLYMARKET_DEPOSIT_WALLET`。 |
| `POLYMARKET_SIGNATURE_TYPE` | 固定为 `3`（POLY_1271），不再可配置。 |

---

## 5. 功能需求（`trade` 子命令）

### 5.1 输入

- 用户提供一个 **Event 页面 URL**（或等价的 `event_slug`），工具需能解析并定位到该 Event 及其下全部 **可交易** Market 列表。

### 5.2 行情与「胜率」判定

- **胜率/隐含概率口径**：以该 Outcome 在 CLOB 订单簿上的 **卖一价**（best ask）为准。
- 若某 Outcome **无卖盘**（无卖一价）或订单簿不可用，则**该 Outcome 不参与**本次筛选，且应记录在运行报告中。

### 5.3 价格过滤区间

- 仅当某 Outcome 的卖一价落在 **闭区间 [0.80, 0.95]**（即 80%～95%）内时，该 Outcome 视为**候选可买侧**。
  - 区间边界含 0.80 与 0.95。

### 5.4 二元市场规则

- 对**二元市场**：分别读取两侧的卖一价。
- **仅当恰好一侧**的卖一价落在 [0.80, 0.95] 时，对**该侧**下单 **1 share**。
- **若两侧均落在区间内**（边界情况）：按 **§5.6 冲突处理** 仅保留一笔订单，仍为 1 share。
- **若两侧均不落在区间内**：该 Market **跳过**，不下单。

### 5.5 非二元市场（多 Outcome）

- 若 Event 下存在 **多于两个 Outcome** 的 Market：对所有 Outcome 用卖一价做同样区间筛选。
- **每个 Market 总计仍最多买入 1 share**。
- 若**多个** Outcome 同时成为候选：按 **§5.6** 在候选中**至多选一个** Outcome 下单。

### 5.6 冲突与择优规则（同一 Market 多候选）

当同一 Market 下有 **超过一个** Outcome 满足 [0.80, 0.95] 时：

1. **默认策略**：在候选 Outcome 中选取 **卖一价最高** 的一侧下单 1 share（即最接近 95% 上沿的一侧；实现须可配置为其他策略时在开发文档中说明）。
2. 若仍并列（极小概率）：可固定按 **token_id / outcome 字典序** 打破平局，保证行为确定。

---

## 6. 交易与风控需求

### 6.1 每笔订单规模

- 对**每个**最终选中的 Market：**下单数量 = 1 share**（工具配置的「份额」单位与 Polymarket CLOB 一致）。

### 6.2 每个 Market 上限

- **每个 Market 最多触发一笔买单，且数量不超过 1 share**（即「每个 market 总共最多 1」）。

### 6.3 市场状态

- 跳过已关闭、已结算、不可交易或不允许开仓的 Market。
- 若下单返回失败（余额不足、额度、最小名义金额、路由错误等），该 Market 记为失败，**不得**在未授权的情况下自动加倍重试补仓（重试策略见开发文档）。

### 6.4 滑点与成交价

- 需求层面规定**筛选**使用卖一价；**实际成交价**可能因吃单深度、partial fill、价格变动而略有差异。工具应记录**下单时的卖一价快照**与**订单回报**，供事后核对。

### 6.5 合规与责任

- 使用者需自行确保账户、资金、地区与平台条款合规；本文档不构成投资建议。

---

## 7. 输出与可观测性

- **执行前预览（默认开启）**：列出将下单的 Market、选定 Outcome、卖一价、数量，供用户确认。
- **执行后报告**：成功/失败列表、order id、错误信息、耗时摘要。
- **日志**：结构化日志，避免在日志中输出私钥、secret、passphrase 或任何未脱敏密钥。

---

## 8. 验收标准

1. `polymarket keygen` 能在离线状态下生成合法以太坊私钥与地址，不写磁盘。
2. `polymarket deploy-wallet` 在环境提供合法 `POLYMARKET_PRIVATE_KEY`（及网络、Relayer 配置）时能完成 Deposit Wallet 链上创建，并向用户给出可填入 `POLYMARKET_DEPOSIT_WALLET` 的地址；`trade` 本身不触发部署。
3. CLOB API Key 由程序运行时动态派生，无需用户在环境变量中手动填写。
4. 给定合法 Event URL，能枚举其下 Market，并正确读取各 Outcome 的卖一价（或标记无卖盘）。
5. 二元市场仅在「单侧满足 [0.80, 0.95]」时对该侧下 **1 share**；双侧同时满足时仅下 **1 share** 且遵守 §5.6。
6. 任意 Market 不会出现合计超过 **1 share** 的买入行为（单次任务范围内）。
7. 提供可读的预览与运行报告；日志中不出现私钥或 secret 明文。

---

## 9. 不在本期范围内（可后续迭代）

- Web UI、定时任务、跨 Event 批量扫描。
- 基于回测的收益归因与 PnL 面板。
- 自动对冲或组合策略。
- Deposit Wallet 充值子命令；跨链桥提现（`bridge/withdraw`）；`CollateralOfframp.unwrap` 解包 pUSD 为 USDC.e。
- 余额查询子命令。

---

## 10. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 0.1 | 2026-05-07 | 初版：卖一价、[0.80,0.95]、二元单侧、每 Market 最多 1 share |
| 0.2 | 2026-05-17 | 迁移至多命令 CLI（`polymarket`）；增加 `keygen` 命令；切换至 POLY_1271 Deposit Wallet；API Key 改为运行时动态派生；移除 EOA/Proxy/Safe 兼容性 |
| 0.3 | 2026-05-17 | 明确 Deposit Wallet 部署当前由 polymarket.com 完成（Python SDK 暂未支持自动部署）；环境变量改用 `POLYMARKET_DEPOSIT_WALLET` 替代 `POLYMARKET_FUNDER_ADDRESS` |
| 0.4 | 2026-05-17 | 新增 `deploy-wallet` 子命令需求：通过 Builder Relayer / `WALLET-CREATE` 以代码部署 Deposit Wallet；明确 `trade` 不自动部署；验收标准与 §4.1.1 与此对齐 |
