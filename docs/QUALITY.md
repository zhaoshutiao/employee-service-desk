# 知识治理、检索评测与发布门禁

## 本次能力

1. `knowledge/*.txt` 是内容唯一来源，`build.py` 不再重复维护制度正文。
2. `knowledge/manifest.json` 声明记录身份、负责人、版本、适用范围、生效区间、发布状态及 SHA256。
3. 证据节点检查资料是否已登记、已发布、当前有效、处于检索数据集范围，且片段确实来自登记正文。通过后才向生成节点传递。
4. `evaluation/golden_cases.json` 提供24道开发检索题与4道边界行为题。边界题不混入检索正确率，需另做答案/对话验收。
5. 固定评测、参数、资料和构建代码形成快照。报告不匹配当前快照时不能作为发布证据。
6. 内部追踪接口保存查询、检索词、候选内容、来源和版本，管理员页面可查看。离线导入会明确标记为离线评测，不冒充线上会话。

这些字段描述模拟业务适用范围，不是生产级ACL。当前仅支持现行资料；历史制度选择、组织权限及知识审核界面未实现。实体图谱和复杂文件解析不在本次范围。

## 元数据更新

编辑资料后，更新manifest中的版本、生效信息、负责人和内容指纹，再运行校验。不要修改正文而沿用旧指纹，加载器会拒绝。

负责人使用模拟岗位名称；生效日期为模拟规则，不是对真实企业政策的断言。每个文件当前对应一条稳定record_id，文件可以切成多个片段，评测按正确证据判断。

## 不调用模型的真实检索评测

```bash
python3 evaluation/run_retrieval.py --dataset-id YOUR_DATASET_ID --output reports/retrieval-run-01.json
```

脚本需要本机Dify容器访问权限，只调用原生关键词检索，不重建索引、不调用LLM、不发布。自部署内部服务API与Dify版本相关；Dify Cloud不支持此脚本。

判分要求：正确record_id、必需事实同时出现在同一有效候选中，元数据条件也要匹配。返回空、执行失败均计失败。Hit@1/3、MRR、有效证据率、元数据匹配率按全部24道题计算；噪声率按返回候选数加权计算。

本基线的问题直接进入检索，未评估LLM问题重写，不能代替端到端评测。候选正文与manifest匹配后补充元数据，不声称已在Dify原生metadata中配置这些字段。

## 快照和门禁

```bash
python3 scripts/quality_release.py snapshot --output releases/YOUR_RELEASE.json
python3 scripts/quality_release.py check --report reports/retrieval-run-01.json
python3 scripts/quality_release.py compare --baseline reports/old.json --candidate reports/new.json
```

snapshot是显式写入，拒绝覆盖已有文件；check和compare只读。check重新计算指标，拒绝过期报告或不达标结果，不会自动发布。`manage.py publish` 必须提供 `--quality-report`；`connect_dify.py` 首次发布新应用也要求通过报告，连接已有发布应用时不会重新发布。Dify管理界面的手动发布不受本CLI控制，操作者仍须遵守门禁。compare要求案例ID集合相同；数据或判分标准改变时仍需人工核对可比性。

门槛在真实基线前固定：Hit@1≥75%、Hit@3≥90%、MRR≥0.8、有效证据率≥90%、元数据匹配率≥95%、噪声率≤80%。当前真实基线未达标，见 `evaluation/baseline_summary.json`。不通过时保留失败题，不能删题、改预期或降门槛来声称通过。

## 草稿与回退

新增13节点治理/追踪流程在Dify中只更新草稿，当前已发布的12节点流程保持不变，模型配置保持不变。新草稿未过检索门禁，不发布为工作台默认服务。

```bash
python3 scripts/deploy_quality_draft.py --state-file PATH_TO_LOCAL_DEPLOYMENT_JSON --ticket-url http://employee-service-mvp:8765/v1/tickets --backup reports/dify-before-quality.json
```

该脚本先保存原图和发布版本指针，再更新证据节点并增加追踪节点，保留其他节点和模型。备份、部署ID及运行报告都不提交Git。

回退方式：在Dify版本历史选择原已发布版本恢复草稿，核对知识库绑定与环境变量后测试；未发布新版本时，工作台仍使用原发布版本。代码回退使用对应Git提交，并同步其manifest、资料与DSL。本文不提供自动覆盖生产状态的回滚命令。

## 管理端与运行追踪

管理员打开“知识与检索质量”，查看知识资产及最近30条证据追踪。资料未通过内容校验会被拒收，并显示原因。追踪接口采用内部令牌认证且拒绝错误快照；普通员工无权查询完整追踪。

离线报告可显式导入，命令会写入本地运行数据库：

```bash
python3 evaluation/import_traces.py --report reports/retrieval-run-01.json --token-file PATH_TO_TOKEN_FILE
```

如需展示当前门禁结果，将对应原始报告复制到后端 `reports/latest-retrieval.json`，或通过QUALITY_REPORT_FILE指定路径。报告过期时页面显示“报告已过期”，不冒充当前通过结果。Docker镜像不包含本机报告。

报告、追踪和失败信息可能包含员工问题，仍属于运行数据，保持在被忽略的数据库及reports中；公开仓库只包含模拟知识、案例和无环境标识的汇总。
