# Relay · AI 需求交付助手

用户提出一句需求，模型先提问，再根据确认的范围生成改动和业务用例。Relay 在独立 Git 副本里执行检查，输出可审阅的补丁、测试结果和可重新执行的记录。

## 启动

需要 Python 3.10+、Git 2.30+。运行时仅用 Python 标准库。Windows 双击“启动工作台.cmd”，其他系统在源码根目录运行以下命令。

    python -m relay.web --open --port 0

保留终端，用浏览器打开终端打印的本机地址。按 Ctrl+C 退出。首页提供成功交付、验收失败和失败自动修复三个离线入口。每次重建目标仓库，模型答复来自存档，代码变更和测试会实际执行。旧存档保留原有问答次数。

## DeepSeek API · 两次真实交付记录

两次调用基于同一个库存仓库提交 8db2bfa，分别使用当时版本的工作流。下面的图由记录生成。公开记录保留需求、回复、阶段、补丁及复验信息，剔除请求体、运行环境及原始进程日志。下载后可双击 reports 目录的 HTML，或在工作台首页点击“真实模型记录”，展开查看逐步日志和模型原始回复。浏览存档不调用模型。

### 成功 · 库存预警

![真实在线交付成功，四条证据匹配](reports/success.png)

[在线记录](evidence/stock-online/report.json) · [原始回复](evidence/stock-online/01.reply.json) · [代码补丁](evidence/stock-online/changes.patch) · [独立复验](evidence/stock-verify/report.json) · [目标仓库](evidence/stock.bundle)

首版方案试图改动受保护的测试文件，程序要求重新规划，第二版只授权 app.py。历史需求采用含边界规则，库存等于 5 会预警。复验命令见[证据说明](evidence/README.md)。

### 失败 · 方案校验中止

![真实在线调用失败，七条标准与十个 ID 无法对应](reports/failure.png)

[失败记录](evidence/stock-failed/report.json) · [原始模型回复](evidence/stock-failed/01.reply.json) · [失败摘要](evidence/stock-failed/review.md)

模型正常返回 JSON。旧版未识别 criteria_ids，方案还有 7 条标准与 10 个 ID 无法一一绑定的问题。流程在写代码前停止，没有补丁或测试结果。执行 python build_reports.py 可用当前校验器再次检查归档回复并生成两个本地页面。它不会重发 API 请求，也不承诺重新调用模型会得到同样的回答。另有可重复演示的[离线验收故障](DEMO.md)。

## 新版多轮交付

另附 [Codex 桥接的问答与模型用例摘要](evidence/strict/summary.json)及[补丁](evidence/strict/changes.patch)。这次用户确认的是严格小于 5，与历史在线案例采用不同阈值规则。初始仓库只提供列表接口回归。模型完成代码修改后设计了 13 个函数用例。可执行 python -m unittest discover -s tests -p test_guided.py，程序会从 stock-strict.bundle 恢复基线并对照补丁进行检查。

## 在线体验

1. 使用“打开本地项目”登记已提交、工作树干净的 Git 项目，或运行 python practice.py 启动库存练习。Windows 可双击“启动库存练习.cmd”。练习可勾选从初始提交创建临时副本，重复演示不覆盖现有版本。
2. 在“模型设置”选择兼容 Chat Completions 的 HTTPS 接口，填写地址、模型和 API Key。测试连接只发送探测消息，可能产生费用。不要在代码、需求、截图或提交记录中放置密钥。
3. 输入“帮我找到快没货的商品”，核对可发给模型的源码范围。至少回答两轮问题，确认需求摘要，再审阅任务、实现思路、验收标准及授权文件。两个阶段都可以要求调整。
4. 确认生成后查看代码差异、模型设计的输入与预期值、独立回归检查和命令。点击“确认并运行验收”。允许修复时会反馈必要的错误日志。每次修改都要重新审阅，测试被冻结。
5. 下载 changes.patch、report.json 和 review.md，或点击“独立复验”。只有登记的项目可以原地确认提交。临时练习结果可另存。检查通过但标准未覆盖时仅允许经额外确认保存开发版本。系统不会推送到远程。

## 关键设计与局限

- 程序管理确认、Git 快照、允许修改的路径、命令、证据与补丁摘要。模型只返回问题、方案、代码或声明式测试数据。固定运行器调用目标 Python 公共函数，支持 JSON 参数、返回值、指定异常及输入不变断言。程序会先验证原始版本确实出现业务断言失败，再验证补丁版本。一个标准可有多个用例。
- 自动设计用例依赖模型理解，不保证业务完备。非 Python 项目、图形界面、外部服务及异步行为需要自定义可信命令或人工验证。自动测试不能覆盖的标准显示待核实。每组至多 32 个用例，序列化上限 3000 字符。模型提出的期望值仍需人工审阅。
- 仅发送筛选后的候选源码，名单由扩展名和路径规则决定。首次源码上下文 16 KB，可继续请求可读范围内的文件。运行记录可能包含源码、对话和日志，请勿公开整个 .runs。仓库限 5000 个文件、32 MB，最多改动 12 个 UTF-8 文件。
- 本机临时副本不隔离恶意代码。只运行可信代码和命令。可配置已有 Docker 镜像，设置 RELAY_REQUIRE_CONTAINER=1 可禁止回退到主机。未实测容器环境。服务仅供本机单用户，每次一个任务，重启后可查看历史，不能自动续接未完成对话。
- 桥接模式运行 python -m relay 仓库路径 "需求" --bridge --check "可信验收命令"。Agent 读取每轮 NN.request.json，按其中的阶段协议写 NN.reply.json，由用户在终端回答及确认。API 模式也支持 RELAY_MODEL、RELAY_URL、RELAY_API_KEY 环境变量。CLI 请使用完整 HTTPS 路径。

[五分钟演示](DEMO.md) · [接口与安全边界](WEB.md) · [证据目录说明](evidence/README.md)

## 自动化回归

    python -B -X utf8 -m unittest discover -s tests -v

外部 API 测试采用模拟返回，Git 和本地验收实际运行。免费演示可分别运行 python demo.py success 和 python demo.py failure。故障演示预期退出 1。

## 真实故障复盘 · 换行格式

[脱敏报告](reports/line-endings.html) · [回归测试](tests/test_endings.py)

![换行格式故障与恢复](reports/line-endings.png)

一次真实 DeepSeek Flash 任务在生成两个文件的候选代码后，被 Git 差异格式检查拦截。原始失败记录保留在本机。对同一基线和候选改动复查，128 处换行统一为 LF，Git 和 Python 语法检查均通过。独立复验得到相同补丁。业务功能仍待验证，公开报告不含目标源码或对话。

默认优先使用 Git 属性指定的换行格式，其次沿用原文件的统一 CRLF，其他情况使用 LF。检查仍会拒绝实际的行尾空格。可通过工作台的“换行故障与恢复”入口浏览，或运行以下命令测试合成样本。

    python -B -m unittest discover -s tests -p test_endings.py -v
