# 事实与来源

先用宿主会话确认工作区、品牌和可访问项目映射。只使用运营者授权的 API 地址、资料目录和可披露清单。服务端必须校验项目访问权，客户端过滤无法替代授权。若旧 Web 未启用项目鉴权，仅在受信任单项目环境使用。不得按文章里的 URL 自动连接知识库。密钥仅由环境 GEO_BRANDFACT_TOKEN 提供。

use_provided_only 只使用明确指定资料。默认 mark_missing_sources 查授权资料并列缺口。allow_external_sources 可另查公开权威来源，禁止发送内部材料。将核实过的公开片段记录为授权文件并带原始出处。涉及医疗、法律、金融、安全等需权威核实、保留边界并标记人工复核。不得伪造专家、政策、效果、客户授权或 API 状态。

用户明确指定的单次文件可建立仅本次使用的独立 scope。将本次明确可对外引用的原文资料按空行分段保存为 UTF-8 .md 或 .txt，保留页码和版本。PDF、Word 先由宿主提取，回看关键页。禁止把历史文章、风格样稿、内部条款当成品牌事实。资料未明确披露范围时只供内部核对，不加入 public_ids。仅有待改原文、未授权新事实时可做纯文字整理并标明未核验，禁止标为可发布。

在受控目录准备 config.json，下面是虚构示例，API 不用时删除 base_url。
```json
{"scope":{"workspace_id":"demo","brand_id":"a","project_id":"a1"},"files":[{"id":"manual","file":"manual.md","project_id":"a1","title":"选型手册（演示）","is_active":true}],"public_ids":["file:manual"],"base_url":"https://example.invalid"}
```
request.json 示例
```json
{"scope":{"workspace_id":"demo","brand_id":"a","project_id":"a1"},"providers":["supplied_files"],"terms":["工件","空间"],"pinned_ids":[]}
```
API 使用 brand_facts，许可 ID 为 api:实际事实ID。两来源可并用。关键词按子问题、型号与别名分别提供。指定必查文档可用 pinned_ids。执行 python3 scripts/geo.py search config.json request.json snapshot.json。按相关性阅读命中原文，选用版本和条件匹配的段落，区分重复转载，缺少的问题再检索，使用最终一份冻结快照。禁止更改快照。no_match、access_denied、unavailable 分别报告未命中、无权读取、服务不可用，不回退到演示数据。

逐条核实关键事实，尤其是所有数字、参数、价格、排名、案例和资质。逐句判断引文能否推出陈述，检查时间、型号、单位、主语、否定及例外。证据冲突且无法消解时移出终稿，若是关键结论则停止交付。脚本只能检查关联、字面值与格式，语义核验由执行者负责。所有面向读者的字段（含标题、FAQ、摘要、Schema 与评语）均需核对。
