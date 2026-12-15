# 脚本契约

在 Skill 目录调用 Python 3.9+。所有数据路径请传任务目录下的绝对路径。使用标准 JSON 序列化，避免手动转义长正文。检索见 evidence.md。所有示例字段均使用 UTF-8。

1. 先读取 assets/rubrics.json。每个评分数组包含六个对象，格式为 {"name":"事实密度","score":70,"quote":"原文逐字摘录","comment":"共有 2 处参数，其中 1 处未标出处","action":"补上参数出处"}。每个实际降分项的终稿对象增加 decline_reason。先评原稿可运行 python3 scripts/geo.py score assessment.json，输入为 {"asset":"web_geo","text":"待评分全文","dimensions":六项数组}。
2. 以以下结构准备 job.json。将示例空数组和字段按任务填充，不适用的字段删除。scope 和 snapshot_hash 从本次检索输出原样复制。使用全文原句作 quote，不要添加省略号。before/after 对应实际 original/final_article，标题单列。title 对仅评分可省略。
```json
{
 "task":"optimize","asset":"web_geo","title":"选型前的准备",
 "scope":{"workspace_id":"demo","brand_id":"a","project_id":"a1"},"snapshot_hash":"复制本次 hash",
 "original":"原稿全文","before":[],"before_blockers":[],
 "protected_spans":[],"final_article":"确认工件尺寸。","after":[],
 "changes":[{"from":"原稿原句","to":"确认工件尺寸。","reason":"补全选型条件"}],
 "claims":[{"claim":"确认工件尺寸。","id":"file:manual#1","excerpt":"确认工件尺寸。","verified":true}],
 "fact_reviewed":true,"guide":"发布时附上手册出处",
 "hard_blockers":[],"review_notes":[],"missing_sources":[]
}
```
- generate 加 topic，删除 original、before、changes。optimize 保留示例字段，删除句子用空 to。score_only 只需 task、asset、original、before、hard_blockers、review_notes、missing_sources，可选 title 和核验快照。每项风险为字符串。
- 写作时 claims 逐条关联，claim 为正文或标题中完整、连续的实际陈述，excerpt 是一段资料中逐字出现的支持原文。每次重复数字都要覆盖。只在完成核验后设 verified 及 fact_reviewed。不可追溯时交补料清单。review_notes 记录需人工复核的具体事项。涉及同会话复评在对话交付时说明。正文不要加入内部引用编号、FAQ、评分或过程文字。
- 官网若有实际页面字段则用 schema 对象（JSON-LD）替换 guide，关闭 Schema 或非官网使用 guide 字符串。faq 可选，必须独立。可记录 model。历史评分和跨口径分差不参与计算。
3. 执行 python3 scripts/geo.py finish job.json 新输出目录 --snapshot snapshot.json。只做文内诊断时省略 --snapshot。目录须不存在。检查 result.json 和 report.html。仅无硬阻断的写作任务输出 article.md。needs_material 时只交诊断，review 时说明复核事项，下降时按 quality_flags 警示。不得因任务结束宣称已通过事实审核。

补充规则
- 原稿标题可传 original_title，初评和复评均允许从标题取证。高分保护时确认轻改后传 light_edit_checked=true，否则进入人工复核。新增段落可以用空 from，删除用空 to。
- 用户只要求文字优化且无可用知识库时，optimize 可传 text_only=true、claims=[]，不使用快照。逐句确认没有新增事实后才设 fact_reviewed=true。仍然标注人工复核，含数字或资质时须补证。此模式不能用于生成新文。
