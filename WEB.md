# 本地工作台接口与复验

## 运行边界

执行 `python -m relay.web --open` 或双击启动脚本。浏览器通过同源 HTTP 请求使用本机服务，外部模型请求由 Python 服务发起。服务固定监听 127.0.0.1，检查 Host、POST Origin 和 X-Relay 请求头。页面载入时获取本次进程的随机令牌。令牌防止外部网页直接提交，不能防止本机其他程序或用户。每个进程使用一套配置，每次只允许一个任务执行，浏览器可轮询进度。不要在共享服务器或不可信网络代理后运行。

## 模型接口

模型服务需支持 HTTPS、Bearer 鉴权、OpenAI 格式的 Chat Completions、多轮 messages 和 JSON 对象响应。网页可填基础地址或完整路由。DeepSeek 预设采用 https://api.deepseek.com/chat/completions 及 deepseek-flash，可按账户调整。参考 [DeepSeek 调用说明](https://api-docs.deepseek.com/) 和 [JSON 输出说明](https://api-docs.deepseek.com/guides/json_mode)。

连接测试只发送一条要求返回 ok 为 true 的消息，不读取项目代码。连接成功后服务器保存会话内配置，返回值仅包含模型 ID 和服务地址。开始新交付后会先展示可读文件和目标地址，用户选择同意才调用模型。需求、仓库内容和反馈日志会进入请求及本地运行记录。不要在需求、文件、脚本和命令中填入密钥。新服务连接失败时原来的有效配置保持不变，切换供应商时请核对地址。对不再使用的服务点击“断开连接”。

| 路径 | 用途 |
| --- | --- |
| GET /api/state | 返回任务列表、示例、已登记仓库和不含密钥的模型配置 |
| POST /api/connect | 接收 url、model、key，真实发一条测试消息。测试通过才替换运行配置 |
| POST /api/disconnect | 清除新任务使用的配置 |
| POST /api/projects/pick | 在运行服务的电脑打开系统目录选择器，失败时可手动输入路径 |
| POST /api/projects/prepare | action 为 new、import 或 fork，传入 path，新建或另存时传 name，另存时传 task。仅预览并生成一次性 ticket |
| POST /api/projects/confirm | 传入最新的 ticket 和 confirm=true。十分钟内重新检查目录后执行。另存时还要传 manifest |
| POST /api/projects/files | 提交 pid，读取 HEAD、分支、脏状态和已提交文件列表 |
| POST /api/projects/read | 提交 pid、head 和 name，按该提交的 Git 对象预览允许的文件 |
| POST /api/projects/save | 提交 id、manifest 和 confirm=true。待核实版本的保存和另存还需 acceptDraft=true |
| POST /api/start | 本地项目使用 mode=online、kind=project、pid、need。可选 unitTests=true。支持原有 custom、内置回放及 mode=verify 按 id 复验 |
| GET /api/task/{id} | 返回阶段、待答复提示、Git 差异和执行结果 |
| POST /api/respond | 提交 id、一次性 prompt 标识和 answer。取消时提交 id 与 cancel=true |
| GET /api/task/{id}/{file} | 允许下载已结束任务的 changes.patch、review.md、report.json |

所有 API 都需要 X-Relay。/reports/success.html、/reports/failure.html 和公共样式是随源码发布的只读页面，不读取 .runs。POST 采用 application/json 且 Origin 必须与页面一致。用户可以通过验收设置提供自定义命令，执行前必须确认。用户确认后服务可在本机新建文件夹、初始化仓库、写入补丁并提交。不会执行远程推送。请只选择可信项目，检查本地 Git 配置和钩子。

## 在线交互协议

POST /api/start 的在线路径使用两轮以上的 clarify、单独的 confirm 需求确认、go 方案确认和 test 运行授权。confirm 与 go 也接受修改意见。test_design 阶段以 current 中的实际改动和 approved 中的标准为输入，调用模型生成数据，验收失败后只允许修代码。报告的 plan.cases 可供用户审查。已有回归证据另存于 plan.regression，测试前不向模型发送。

GET /api/state 的 profiles 按已登记项目 ID 返回启动配置。用 --practice-base 路径 提交SHA 指定练习基线，fresh=true 可从该版本生成临时副本，禁止原地保存。对于配有 test_base 和 test_feature 的练习，默认只附加原接口回归。practiceRules=true 可启用额外固定标准，确认新需求与旧练习一致再开启。

首页离线演示分别使用 mode=offline 和 kind=search、fault、repair_demo。修复演示对照归档的故障摘要和错误名称，再加载归档编辑并二次确认。旧存档未包含 red_check 时，独立复验保持该项为空。

## 测试与局限

- Windows 使用 python -B -X utf8 -m unittest discover -s tests -v 运行回归测试。真实业务记录及模拟 HTTP 测试的来源见 evidence/README.md。
- 本机验收使用当前用户权限。Docker 只验证过命令参数和禁止回退逻辑。取消时，正在等待的网络或 Git 调用可能延迟结束。

## 项目验收与复验

同一工作台中，导入启动时授权的仓库会继承其 checks、evidence、red。启动器可重复传入 --project-evidence 仓库路径 规则文件，已登记且路径匹配的项目共享启动命令和基线序号，使用各自的规则文件。其他项目在“验收设置”可提供下列 JSON，也可经 POST /api/start 的 acceptance 字段提交。配置仅作用于本次任务，独立复验沿用原命令。自定义命令会替代默认检查，请只填写可信命令，确认执行前核对完整参数。

    {"checks":[["python","-m","unittest","-v","test_base"],["python","-m","unittest","-v","test_feature"]],"red":2,"evidence":[{"id":"C01","criterion":"默认返回副本","check":1,"contains":"test_original"},{"id":"C02","criterion":"按姓名搜索","check":2,"contains":"test_match"}]}

证据通过 criterion_ids 与方案逐项对应。没有 ID 的历史规则仍按原文匹配。在线模型会在修改完成后设计 Python 函数用例，每项包含 id、module、function、args、expected，使用 JSON 值。可用 unchanged=true 检查运行后输入内容不变。同一 ID 可绑定多个不同用例，全部通过才匹配该标准。异常断言使用 raises 替代 expected，支持 ValueError、PermissionError、TypeError、KeyError、IndexError。方案兼容 criteria_ids 别名，ID 冲突或数量不符时会反馈给模型重新规划。方案纠错和代码修复各自受修复次数设置限制，设为 0 可关闭。整组数据作为单个参数，最多 3000 字符。当前只支持授权 Python 模块的同步公共函数。固定程序运行原版和补丁版，原版至少一项断言失败、补丁版全通过且所有标准有证据才能显示验收通过。手工测试项须另行核实。用例有效性仍需人工审查。

可在服务或 CLI 启动前设置 RELAY_REQUIRE_CONTAINER=1 来禁止在宿主机直接执行验收。请预先安装镜像并配置镜像名称，默认语法检查需要镜像内具备 Python 和 Git。未启用时，本机临时副本中的程序仍有当前用户权限。

重启后历史任务从输出目录恢复。中断任务显示失败，有完整补丁时可手动复验。模型凭据和待确认操作不会恢复。复验报告记录运行平台、宿主 Python、Git 和指定镜像，不保证镜像标签、依赖或系统完全相同。清单摘要用于一致性检查，无法防止能同时修改全部本地记录的人伪造结果。

## 恢复应用阶段的历史失败

对项目模式中已确认方案、首次应用被 Git 行尾检查拦截且保留了对应请求和回复的在线记录，可向 POST /api/start 提交原任务 id 以及下列 mode。工作台会在新的副本中重建原始提交，重新校验候选改动和路径。原任务不被覆盖。

- format 仅在本机复查 Git 差异格式和改动的 Python、JSON 语法，需审阅并确认运行。结果标为待核实，禁止通过该记录保存或另存。
- recover 要求已连接模型。重新确认发送范围后，使用已确认的需求、方案和保存的候选改动设计业务用例，无需重复开发。再次确认运行后才执行检查。模型调用可能产生费用。

旧记录需保留原基线、对应的模型输入输出及任务索引。无法恢复已删除的文件或缺少原提交的任务。应用错误会展示在新记录中。真实的行尾空格仍需处理，系统不会批量删除可能有语义的空白。
