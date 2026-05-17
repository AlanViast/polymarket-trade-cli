# Polymarket CLI 工具 — 开发文档

本文档配合 [需求说明](./requirements.md) 使用，描述推荐技术路径、模块划分、外部依赖与实现注意事项。

---

## 1. 技术栈

| 层级 | 实际选型 |
|------|---------|
| 语言 | Python 3.11+ |
| CLOB 客户端 | [py-clob-client-v2](https://pypi.org/project/py-clob-client-v2/) `>=1.0.1`：签名、下单、读订单簿、`create_or_derive_api_key`。已原生支持 `SignatureTypeV2.POLY_1271`。 |
| Relayer（Deposit Wallet） | 自实现：[`relayer_http.py`](../src/polymarket_trade/relayer_http.py) + [`deposit_wallet_derive.py`](../src/polymarket_trade/deposit_wallet_derive.py) + [`py-builder-signing-sdk`](https://pypi.org/project/py-builder-signing-sdk/)（Builder HMAC 鉴权）。对齐 TS `@polymarket/builder-relayer-client` 的 `deriveDepositWalletAddress` / `deployDepositWallet`，**不依赖** PyPI `py-builder-relayer-client` 的 Deposit Wallet API。详见 §3.5。 |
| 私钥工具 | [eth-account](https://pypi.org/project/eth-account/)：`keygen` 子命令使用。 |
| 元数据 | Polymarket **Gamma API**（public，无需认证）拉取 Event、Market、token_id 等。 |
| 链 | Polygon PoS（chain_id = 137）；账户需具备 pUSD 与 Deposit Wallet 合约 allowance。 |
| CLI 框架 | Python 标准库 `argparse`（subparsers），保持零额外依赖。 |

具体 Base URL、路径以 [Polymarket 官方文档](https://docs.polymarket.com) 为准；实现时勿硬编码过期域名。

---

## 2. 架构概览

实际代码布局（`src/polymarket_trade/`）：

```
polymarket_trade/
├── __init__.py
├── __main__.py
├── cli.py                ← argparse 顶层入口；注册各子命令
├── commands/
│   ├── keygen.py         ← polymarket keygen
│   ├── deploy_wallet.py  ← polymarket deploy-wallet（WALLET-CREATE + WALLET 授权批次）
│   ├── pick.py           ← polymarket pick（交互式单笔下注）
│   ├── positions.py      ← polymarket positions（持仓列表、卖出与 redeem）
│   ├── trade.py          ← polymarket trade
│   └── withdraw.py       ← polymarket withdraw（pUSD 转出）
├── positions_api.py      ← Data API GET /positions
├── config.py             ← 从 .env 读取，signature_type 固定为 3
├── relayer_contracts.py  ← 每链 Deposit Wallet factory / implementation
├── deposit_wallet_derive.py ← CREATE2 地址推导（对齐 TS derive.ts）
├── relayer_http.py       ← Relayer REST：/deployed、/nonce、/submit、/transaction
├── relayer.py            ← setup_deposit_wallet 编排
├── trading_contracts.py  ← Polygon 交易合约地址（approve 用）
├── deposit_wallet_approvals.py ← 11 笔 approve / setApprovalForAll calldata
├── deposit_wallet_redeem.py    ← redeemPositions calldata（CTF / NegRisk adapters）
├── deposit_wallet_transfers.py ← pUSD transfer calldata（withdraw 用）
├── wallet_balance.py            ← CLOB / 可选 RPC 读取 Deposit Wallet 余额
├── deposit_wallet_sign.py      ← EIP-712 WALLET batch 签名
├── interactive.py      ← 终端编号选择 / 份额输入 / y-n 确认
├── clob.py               ← 构造 ClobClient v2；动态 create_or_derive_api_key
├── event_resolver.py     ← URL/slug → Event 元数据（Gamma API）
├── orderbook.py          ← token_id → best ask / best bid / min_order_size
├── selector.py           ← §5.3–§5.6 筛选与择优
├── executor.py           ← POLY_1271 买入 / 卖出（FOK）
├── reporter.py           ← 预览 / 执行报告
└── types.py              ← 纯数据容器（无外部依赖）
```

### 数据流

```
URL/Slug ──▶ Gamma API ──▶ Market + token_id 列表
                                    │
                         CLOB public orderbook
                                    │
                            best ask 筛选 [0.80, 0.95]
                                    │
                          Deposit Wallet + CLOB client
                                    │
                               POLY_1271 订单
```

---

## 3. 模块划分

### 3.1 `cli.py` — CLI 入口

`argparse` + subparsers，每个子命令在 `commands/<name>.py` 中实现 `add_arguments(parser)` 和 `run(args)`。

```python
parser = argparse.ArgumentParser(prog="polymarket")
sub = parser.add_subparsers(dest="command", required=True)

keygen_p = sub.add_parser("keygen")
keygen_cmd.add_arguments(keygen_p)
keygen_p.set_defaults(func=keygen_cmd.run)

deploy_p = sub.add_parser("deploy-wallet")
deploy_wallet_cmd.add_arguments(deploy_p)
deploy_p.set_defaults(func=deploy_wallet_cmd.run)

pick_p = sub.add_parser("pick")
pick_cmd.add_arguments(pick_p)
pick_p.set_defaults(func=pick_cmd.run)

trade_p = sub.add_parser("trade")
trade_cmd.add_arguments(trade_p)
trade_p.set_defaults(func=trade_cmd.run)
```

`pyproject.toml` 入口：

```toml
[project.scripts]
polymarket = "polymarket_trade.cli:main"
```

### 3.2 `commands/keygen.py` — 私钥生成

- 使用 `eth_account.Account.create()` 生成 32 字节随机私钥。
- 派生 EIP-55 校验和地址。
- 仅打印到 stdout，**不**写磁盘，**不**记日志。

注意 `Account.key.hex()` 在新版 `eth-account` 中**不再**自带 `0x` 前缀，所以代码里要显式补一次。

### 3.3 `commands/deploy_wallet.py` — 部署 Deposit Wallet

- **职责**：调用 [`relayer.deploy_deposit_wallet`](../src/polymarket_trade/relayer.py)：先 CREATE2 推导地址 → `GET /deployed?type=WALLET` → `POST /submit`（`WALLET-CREATE`）→ 轮询 `STATE_MINED` / `STATE_CONFIRMED`。
- **输出与安全**：Deposit Wallet 地址打印到 stdout；**不得**日志输出私钥、Builder secret。
- **`trade` 解耦**：不修改 `.env`；`trade` 不触发部署。

### 3.4 `clob.py` — 动态派生 API Key + 构造 v2 ClobClient

两个工厂函数：

- `build_public_clob(cfg)`：仅 host + chain，足以读公共订单簿（预览模式用）。
- `build_authenticated_clob(cfg)`：
  1. 用私钥临时构造一个仅含 L1 能力的 `ClobClient`。
  2. 调用 `create_or_derive_api_key(nonce=cfg.api_key_nonce)` 派生 credentials。
  3. 再用 `signature_type=POLY_1271` + `funder=deposit_wallet` + `creds` 构造正式客户端。

credentials 仅在内存中流转，不写磁盘，不进日志。

### 3.5 `deploy-wallet`：自实现 Relayer（`WALLET-CREATE` + `WALLET` 批次）

本仓库在以下模块**按 TS `@polymarket/builder-relayer-client` / `py-builder-relayer-client` 移植**：

| 模块 | 对应 TS / Python SDK |
|------|----------------------|
| `deposit_wallet_derive.py` | `deriveDepositWallet` |
| `relayer_contracts.py` | `DepositWalletContracts` |
| `trading_contracts.py` | Polymarket 文档合约地址 |
| `deposit_wallet_approvals.py` | 合并 approve calldata |
| `deposit_wallet_sign.py` | `buildDepositWalletBatchRequest` / EIP-712 `Batch` |
| `relayer_http.py` | `getDeployed`、`getNonce`、`submit`、`pollUntilState` |
| `relayer.py` | `setup_deposit_wallet`（部署 + 默认授权） |

要点：

1. **POST `/submit` 签名体**：`json.dumps(payload, separators=(",", ":"))` 与 TS `JSON.stringify` 一致。
2. **轮询终态**：`STATE_MINED`、`STATE_CONFIRMED`。
3. **`WALLET-CREATE`**：无用户 EIP-712；仅 Builder HMAC + `from`。
4. **`WALLET` 批次**：EOA 签 EIP-712 `Batch`（domain `DepositWallet` / v1）；`GET /nonce?type=WALLET`；单笔提交 **9** 条授权（pUSD→CTF/Exchange/Neg Risk Adapter/Collateral Adapter；CTF→Exchange/Adapter `setApprovalForAll`）。**仅 chain_id=137**；Amoy 跳过授权。
5. **已部署**：不再因已部署而失败；默认仍提交授权（`--skip-approvals` 可跳过）。`deploy_deposit_wallet()` 保留旧语义（已部署则 `DepositWalletAlreadyDeployed`）。

备选：用户仍可在 **polymarket.com Settings** 复制已部署地址。

### 3.6 `event_resolver.py` — Event 元数据

- 从路径提取 slug：`/sports/nba/nba-phi-nyk-2026-05-06` → `nba-phi-nyk-2026-05-06`。
- 使用 Gamma API 按 slug 查询 event，读取 `markets` 数组；每条 market 需包含：
  - `market_id`、`question`、`outcomes[]` → `token_id`。
- 对每条 market 维护：可交易状态、二元/多 outcome 标记。

### 3.7 `orderbook.py` — 订单簿卖一价

- 从 CLOB public orderbook 接口（无需认证）拉取 asks。
- 取 **价格最低** 的一档作为 best ask（`Decimal`，避免浮点误差）。
- 无 ask 则返回 `None`，记录到报告。

### 3.8 `selector.py` — 筛选与择优

实现需求 §5.3–§5.6，已有单元测试覆盖：

```python
def select_candidates(outcomes, min_prob, max_prob, strategy="highest_ask"):
    candidates = [(o, ask) for o, ask in outcomes if ask and min_prob <= ask <= max_prob]
    if not candidates:
        return None
    if strategy == "highest_ask":
        return max(candidates, key=lambda x: (x[1], x[0].token_id))
    # 其他策略扩展点
```

### 3.9 `executor.py` — 下单（POLY_1271）

```python
from py_clob_client_v2 import (
    ClobClient, OrderArgs, OrderType, Side, SignatureTypeV2,
    AssetType, BalanceAllowanceParams,
)

def place_order(clob: ClobClient, candidate, size=1):
    args = OrderArgs(
        token_id=candidate.outcome.token_id,
        price=float(candidate.best_ask),
        size=size,
        side=Side.BUY,
    )
    return clob.create_and_post_order(
        args,
        options=PartialCreateOrderOptions(tick_size=candidate.tick_size, neg_risk=False),
        order_type=OrderType.FOK,
    )
```

### 3.10 `reporter.py` — 结果报告

- 结构化 `TradeAttempt` 对象（market_id、question、outcome、best_ask、order_id、success、error）。
- 运行结束后打印摘要表格，可选 `--json-output <file>` 落盘。

---

## 4. 用户视角：从零到第一笔交易

> 一次性准备（步骤 1–4）只需做一次；之后所有交易只需重复步骤 6。

| # | 步骤 | 在哪里做 | 是否需要联网 |
|---|------|---------|--------------|
| 1 | 生成（或已有）一个 EOA 私钥 | `polymarket keygen` | 否 |
| 2 | 部署 Deposit Wallet（ERC-1967 proxy） | **`polymarket deploy-wallet`**（备选：polymarket.com 注册 / Settings 复制地址） | 是 |
| 3 | 充值 pUSD 到 Deposit Wallet 地址 | polymarket.com `Deposit` | 是 |
| 4 | 让 Deposit Wallet 完成 token 授权 | **`deploy-wallet`（默认）** 或 polymarket.com | 是 |
| 5 | 把私钥和 Deposit Wallet 地址写入 `.env` | 本地编辑器 | 否 |
| 6 | 预览 → `--execute` 下单 | `polymarket trade` | 是 |

详见 [README.md → 从零到第一笔交易](../README.md#从零到第一笔交易完整-6-步)。

---

## 5. trade 子命令运行时流程

```
polymarket trade --event-url <URL> --execute
    │
    ▼
Config.from_env()  ← 读取 POLYMARKET_PRIVATE_KEY / POLYMARKET_DEPOSIT_WALLET 等
    │
    ▼ (若 --execute 且缺关键变量则立即报错)
    │
    ▼
GammaClient.fetch_event_by_slug(slug)
    │
    ▼
build_authenticated_clob(cfg):
    ├── ClobClient(host, chain, key)                     ← 临时 L1 客户端
    ├── create_or_derive_api_key(nonce=cfg.api_key_nonce) ← 派生 L2 credentials
    └── ClobClient(host, chain, key, creds,
                   signature_type=POLY_1271,
                   funder=deposit_wallet)                ← 正式客户端
    │
    ▼
select_event(markets, fetch_best_ask, min_prob, max_prob)   ← 应用 §5 规则
    │
    ▼
render_preview(candidates)
    │
    ▼ (若 --execute)
sync_collateral_balance(clob)         ← update_balance_allowance(signature_type=3)
    │
    ▼
for each candidate: place_order(clob, candidate, size=1)
    │
    ▼
render_report(attempts)
```

---

## 6. 环境变量与配置

### 6.1 必要变量（仅 `trade --execute` 需要）

| 变量 | 说明 |
|------|------|
| `POLYMARKET_PRIVATE_KEY` | EOA 私钥（`0x` 前缀十六进制）；也是 Deposit Wallet owner / signer。 |
| `POLYMARKET_DEPOSIT_WALLET` | Deposit Wallet 地址（**`deploy-wallet` 成功后写入**，或 polymarket.com Settings 复制）。 |

`deploy-wallet` 命令仅需 **`POLYMARKET_PRIVATE_KEY`**（以及与 Relayer/builder API 匹配的链 ID、若在实现中新增的 builder 密钥等）；**不需要**预先设置 `POLYMARKET_DEPOSIT_WALLET`。部署完成后用户自行把输出地址记入 `.env`。

### 6.2 可选变量（有合理默认值）

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `POLYMARKET_CHAIN_ID` | `137` | Polygon mainnet。 |
| `CLOB_API_URL` | `https://clob.polymarket.com` | CLOB 服务地址。 |
| `GAMMA_API_URL` | `https://gamma-api.polymarket.com` | Gamma 元数据地址。 |
| `MIN_PROB` | `0.80` | 价格过滤下限。 |
| `MAX_PROB` | `0.95` | 价格过滤上限。 |
| `POLYMARKET_API_KEY_NONCE` | `0` | CLOB API Key 派生 nonce；同私钥同 nonce 派生结果幂等。 |
| `POLYMARKET_PROXY` | （空） | 可选 HTTP(S) 代理；作用于 Gamma、CLOB（`py-clob-client-v2`）、Builder Relayer 的出站请求。 |

### 6.3 已移除变量

以下变量**不再需要**，从 `.env.example` 中删除：

- `CLOB_API_KEY`、`CLOB_SECRET`、`CLOB_PASS_PHRASE`：由代码动态派生。
- `POLYMARKET_FUNDER_ADDRESS`：使用 `POLYMARKET_DEPOSIT_WALLET` 替代，语义更清晰。
- `POLYMARKET_SIGNATURE_TYPE`：固定为 `3`（POLY_1271），不可配置。

---

## 7. 关键实现细节

### 7.1 卖一价解析

- 价格精度用 `Decimal`，避免 `0.7999999` 等浮点误差导致边界误判。
- 区间判定：`Decimal("0.80") <= ask <= Decimal("0.95")`（闭区间）。

### 7.2 POLY_1271 签名注意事项

- 订单的 `maker` 和 `signer` **都**由 `py_clob_client_v2` 自动设置成 `funder`（即 Deposit Wallet 地址）。
- 签名是 ERC-7739 wrapped 格式，比普通 ECDSA 更长，由 SDK 自动构建。
- 每次下单前调用 `sync_collateral_balance()` 触发 `update_balance_allowance(signature_type=3)`，避免 CLOB 余额缓存过期。

### 7.3 API Key 动态派生

- `create_or_derive_api_key(nonce=N)` 是幂等的：同私钥 + 同 nonce 永远返回同一套 credentials。
- 默认 nonce = 0；如需轮换 Key，传 `--api-key-nonce <N>`，工具会用 `dataclasses.replace` 覆盖 `Config.api_key_nonce`。
- credentials 不写磁盘、不进日志，仅在进程内存中传递给 `ClobClient`。

### 7.4 `highest_ask` 冲突策略

```python
# 多候选时：卖一价最高者优先；并列时按 token_id 字典序打破平局
candidates.sort(key=lambda c: (-c.best_ask, c.outcome.token_id))
```

若后续需增加 `first_token_id` 等策略，通过 `--conflict-strategy` CLI 参数暴露，不改核心逻辑。

### 7.5 错误处理与重试

- **网络 GET**（订单簿、Gamma）：当前未做重试；后续可加指数退避（上限 3 次）。
- **下单失败**：默认不重试；若遇 nonce 冲突或临时 5xx，记录错误后跳过，人工介入。

### 7.6 速率限制

- 对 Gamma 与 CLOB 请求加全局限速（建议 `asyncio.Semaphore` 或 `tenacity` 限频）；当前为顺序执行，下单量较小未触发限流。

---

## 8. CLI 参数参考

```
polymarket keygen
  （无参数）

polymarket deploy-wallet
  （环境与参数以实现为准；至少需要 `POLYMARKET_PRIVATE_KEY`）

polymarket trade
  --event-url TEXT       Event 页面 URL 或 slug              [必填]
  --execute              实际下单（默认为干跑预览）
  --min-prob FLOAT       价格过滤下限                          [默认: 0.80]
  --max-prob FLOAT       价格过滤上限                          [默认: 0.95]
  --api-key-nonce INT    CLOB API Key 派生 nonce              [默认: 0]
```

---

## 9. 安装与依赖

由 `pyproject.toml` 管理：

```toml
[project]
dependencies = [
    "py-clob-client-v2>=1.0.1",
    "py-builder-signing-sdk>=0.0.1",
    "eth-account>=0.13",
    "httpx>=0.27",
    "python-dotenv>=1.0",
]

[project.scripts]
polymarket = "polymarket_trade.cli:main"
```

本地开发：

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

---

## 10. 测试计划

| 类型 | 文件 | 覆盖内容 |
|------|------|---------|
| 单元 | `tests/test_selector.py` | 二元单侧、双侧冲突、无卖盘、边界 0.80/0.95、多 outcome 多候选、closed/archived/inactive 跳过。 |
| 单元 | `tests/test_keygen.py` | 输出合法私钥格式、EIP-55 地址、唯一性、警告文案。 |
| 单元 | `tests/test_config.py` | `signature_type` 锁定为 3；环境变量默认值；deposit wallet / nonce 读取。 |
| 单元（TODO）| `tests/test_deploy_wallet.py` | Relayer/mock：成功路径输出地址、「已部署」幂等语义、CLI 不传私钥时报错（随实现补充）。 |
| 集成（TODO）| —— | Mock Gamma + Mock CLOB HTTP，端到端验证 `trade` 流程。 |
| 手动验收 | —— | **`deploy-wallet` → 入账 / approve → `trade`** 小额真实链上演示；以及仅 `trade` 路径（预先配置 `POLYMARKET_DEPOSIT_WALLET`）。 |

---

## 11. 安全清单

- 私钥仅进程内存，不写日志，不写磁盘（`keygen` 输出完即丢弃）。
- CLOB credentials（secret/passphrase）仅内存流转，不落盘，不打印。
- 预览模式（dry-run）默认开启；`--execute` 需显式 flag。
- 日志脱敏：不打印完整私钥、Bearer token、secret。
- `.env.example` 不含真实值；`.env` 加入 `.gitignore`。

---

## 12. 参考链接

- [Polymarket Documentation](https://docs.polymarket.com)
- [Deposit Wallets Guide](https://docs.polymarket.com/trading/deposit-wallets)
- [Authentication](https://docs.polymarket.com/api-reference/authentication.md)
- [py-clob-client-v2](https://pypi.org/project/py-clob-client-v2/)
- [py-builder-relayer-client](https://pypi.org/project/py-builder-relayer-client/)

---

## 13. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| 0.1 | 2026-05-07 | 初版：架构、Gamma/CLOB、筛选与下单注意 |
| 0.2 | 2026-05-17 | 迁移至 POLY_1271 Deposit Wallet；API Key 动态派生；重构为多命令 CLI（`polymarket keygen / trade`）；更新 SDK 为 v2；移除旧版变量 |
| 0.3 | 2026-05-17 | 落地实现：包重命名 `polymarket_event_buy → polymarket_trade`；明确 Deposit Wallet 部署暂走 polymarket.com（Python SDK 0.0.1 限制）；补充「从零到第一笔交易」六步流程；新增 `tests/test_keygen.py`、`tests/test_config.py` |
| 0.4 | 2026-05-17 | 规划 **`polymarket deploy-wallet`**：架构树、`cli` 注册、Relayer `WALLET-CREATE` 接入清单（§3.5）；用户手册步骤 2 以 CLI 为首选；环境与 CLI §6/§8、测试与安全说明同步；不与 `trade` 耦合 |
| 0.5 | 2026-05-17 | 落地自实现：`deposit_wallet_derive`、`relayer_http`、`relayer_contracts`；移除对 PyPI `py-builder-relayer-client` Deposit Wallet API 的依赖 |
| 0.7 | 2026-05-17 | `deploy-wallet` 增加合并 `WALLET` 授权批次（`trading_contracts`、`deposit_wallet_approvals`、`deposit_wallet_sign`）；`--skip-approvals` |
| 0.6 | 2026-05-17 | 新增 `polymarket pick`：交互式选择 market/outcome、自定义份额、确认后下单；`interactive.py` + 测试 |
| 0.8 | 2026-05-17 | 新增 `polymarket positions`：Data API 持仓列表、全部/部分 FOK 卖出；`positions_api.py` |
