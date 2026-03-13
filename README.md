# ticket

这是一个**合规抢票辅助脚本**（不是自动下单机器人）。

> 我不能帮你写绕过验证码、风控或平台限制的抢票软件。  
> 这个脚本用于：更快发现开售并提醒你立即手动下单。

## 运行前准备

1. 安装 Python 3（建议 3.9+）
2. 准备官方售票页面 URL（单个或多个）
3. 提前在 App/网页端登录并完成实名

## 如何运行

### 1) 最简单启动（单页面）

```bash
python3 ticket_watcher.py "https://官方售票页面URL"
```

### 2) 抢票模式（推荐）

命中关键词后，连续打开购票页面多次，帮助你更快切回下单页：

```bash
python3 ticket_watcher.py "https://官方售票页面URL" \
  --open-on-hit \
  --rush-open-count 3 \
  --open-interval-ms 250 \
  --countdown 30
```

### 3) 多页面监控

1) 新建 `urls.txt`：

```txt
# 一行一个 URL
https://example.com/show_a
https://example.com/show_b
```

2) 运行：

```bash
python3 ticket_watcher.py --urls-file urls.txt --interval 3 --open-on-hit
```

## 防呆设计（已内置）

- 不接受空 URL：未提供 `url` 或 `--urls-file` 会直接报错退出
- URL 合法性校验：仅允许 `http/https`
- `urls.txt` 不存在会提前报错
- URL 数量上限：最多 20 个，防止误填过多地址
- 频率保护：`--interval` 最小 2 秒，避免请求过密
- 参数校验：
  - `--timeout` 最小 2 秒
  - `--max-rounds` 不能为负数
  - `--countdown` 不能为负数
  - `--open-interval-ms` 最小 100ms
  - `--rush-open-count` 仅允许 1~6
- 支持 `Ctrl + C` 安全中断退出

## 常用参数

- `url`：单个售票页地址
- `--urls-file`：每行一个 URL，可写注释（`#`）
- `--keywords`：逗号分隔关键词（默认：`立即购买,购票,可购买,有票,立即预订`）
- `--interval`：轮询间隔秒数（最小 2，默认 3）
- `--timeout`：请求超时秒数（默认 8）
- `--max-rounds`：最大轮询轮次，0 表示不限
- `--open-on-hit`：命中后进入抢票模式（连续打开购票页）
- `--rush-open-count`：抢票模式连续打开次数（默认 3）
- `--open-interval-ms`：抢票模式打开间隔毫秒（默认 250）
- `--countdown`：启动前倒计时秒数（默认 0）
- `--webhook`：命中后发送 POST 通知到 webhook URL

## 实战建议（手动抢票）

- 开售前提前登录并完成实名
- 绑定好支付方式，减少确认步骤
- 开售前 1 分钟用 `--countdown 60` 启动
- 关键词建议包含：`立即购买,立即预订,提交订单,有票`
