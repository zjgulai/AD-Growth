---
title: 已合并分支与遗留工作树整理方案
doc_type: analysis
module: repository
topic: branch-consolidation
status: draft
created: 2026-12-17
updated: 2026-12-17
owner: self
source: ai
---

# 结论与范围

2026-12-17重新执行`git fetch origin`、`git ls-remote --heads origin`，对所有本地/远程分支逐一计算`origin/main...ref`并验证祖先关系。

- `main`与`origin/main`同为`4c43796f962a28f3aaccc124036594e63aa7138b`。
- 11个非main本地分支、9个非main远程分支，**独有提交均为0，全部已被main包含**。分支名字仍在，不代表未合并。
- 仓库现有4个PR全部MERGED，无待合并PR。
- 真正未收尾的是3个旧工作树的6处未提交文件改动、1个stash，以及主目录的3个未跟踪文件；它们不会因再次merge而自动保留或整合。
- 方案制定阶段只调查，不合并、不提交、不删除分支、worktree或stash；后续仅按用户明确选择执行备份与测试迁移，见末节执行记录。

## 分支处置清单

| 对象 | 当前事实 | 建议 |
|---|---|---|
| `feat/live-category-gemini`、`fix/category-blitz-release-verification` | 本地及远程均已入main，对应PR已合并 | 不再merge；核对无新提交后可清理两端分支 |
| `docs/release-evidence-20261217` | 本地及远程均已入main | 可清理两端 |
| `docs/live-acceptance-20261217` | 本地与main同SHA，未建远程分支 | 可清理本地 |
| `task/v46-data-hub`、`task/v47-mcp-standard` | 仅远程保留，已入main | 可清理远程 |
| `task/v481-signature-craft` | 两端均已入main | 可清理两端 |
| `task/v490-live-autopilot` | 仅本地保留，已入main | 可清理本地 |
| `task/v500-category-blitz`、`task/v501-category-corpus` | 两端各自分支尖端不同，但全部是main祖先 | 不需两端互相merge；均可按已合并分支处理 |
| `origin/develop` | 无独有提交，落后main44个提交；默认分支和CI目标是main | 暂保留，不自动删除长期分支；若将来恢复双分支流程，再把main快进到develop |
| `worktree-wf_b1d5a2ea-9ed-1/2/3` | 分支提交已合并，但绑定工作树有脏改动 | 先保全并逐项判定，禁止直接删除 |

另发现本地`task/v501-category-corpus`错误跟踪`origin/main`；若保留该本地分支，应修正上游，不能据此误判其与远程同名分支一致。

## 遗留对象

- 工作树1：`ad_growth/category_corpus.py`，+55/-9。
- 工作树2：`category_blitz.py`、`category_blitz_router.py`、`category_corpus.py`、`tests/test_step25_v50_category_blitz.py`，合计+109/-22。
- 工作树3：`tests/test_step25_v50_category_blitz.py`，+229。
- 三者共同基线`92ca908`，落后main23个提交。只读逐项核对完成：工作树1/2的功能已被main覆盖或更严格实现取代；工作树3存在值得适配的独有测试断言。不能直接复制覆盖main。

### 残留审查结论

| 工作树 | 结论 | 最小处置 |
|---|---|---|
| 1 | 32个主域名与16/8/8分区与main一致；main已使用唯一注册表及区域域名生成 | 备份旧补丁，不迁移第二套品牌表 |
| 2 | 品类/区域过滤、元数据及SSE用途已实现；旧`category/region`参数和逐广告事件不符合当前`zone/locale`及批次协议；旧后缀判定弱于当前品牌白名单 | 不迁移旧实现；不恢复固定认知标签、虚构费用或猜测国家域名 |
| 3 | 229行并非全部重复，但旧语料结构、接口、SSE解析和Ardo域名拼写不适用 | 只保留4类断言意图，按当前协议改写，不原样导入 |

应定向迁移到现有测试文件的4类断言：

1. 独立锁定32个预期主域名及16/8/8分区，并明确排除Bravado，避免仅验证唯一性/总数却漏过错误品牌替换。
2. 逐品牌核对默认合成广告落地页域名来自对应注册信息；这是生成规则测试，不冒充官网联网真实性验证。
3. 逐广告核对`region_valid`正反标记，不只验证总计600个合法项。
4. 扩充Perifit、Ardo、Baby Brezza、Babymoov、Cake的品牌/locale白名单用例，修正旧测试的`ardemedical`拼写，不放宽现有授权规则。

上述为静态覆盖差异，不代表已运行新测试。当前仓库未发现旧`category/region`参数调用者；不为假设的仓库外旧客户端增加兼容层。若后续提供真实外部依赖，再单独判断是否需要参数适配。
- `stash@{0}`：`191b0b952014d27d7668553f0e4a47160db8e942`，基于`8146f6f`，只删除旧注册表import和`category_queries.build_search_query()`共4行。该stash不在main祖先链，但不是功能分支；不可直接`stash pop`到新版文件。
- 主目录未跟踪：`.claude/launch.json`、两个`drafts/`文档。launch包含本机绝对路径及`tmp/debug/release-preview.py`引用，不适合原样提交作为团队配置；草稿保留原分类，不混入代码提交。
- 两个审查副本`tmp/checkouts/live-verification`、`tmp/checkouts/release-verification`是detached且tracked/untracked状态干净；实际分别有29、119个ignored文件，包含`data/`与测试/字节码缓存。`data/`未逐个确认用途前不得删除，不能凭git status干净直接移除。
- main错误跟踪3个`.claude/worktrees/*` gitlink（mode160000），没有`.gitmodules`；这不是产品模块，应与残留工作树数据保全分开处理。
- 工作树2/3各有4458个ignored文件，位于`.venv`、`.pytest_cache`、`momcozy_ad_growth.egg-info`；不能因git status干净或没有untracked就认为工作树为空。

# 推荐执行顺序（待确认）

## A. 保全与复核

1. 再fetch并冻结origin/main与待处理分支SHA；若发现新增独有提交，暂停该分支清理并重新审查。
2. 创建Git bundle保留refs及stash；分别导出三个旧工作树的binary patch、实际修改文件和HEAD记录，保留校验摘要。未跟踪文件单独备份；不提交真实数据库、.env或密钥。
3. 检验备份可恢复、patch与工作树内容一致，再进入后续步骤。禁止`git clean`、`reset --hard`或`git add .`。

## B. 只迁移仍有价值的最小改动

- 从最新main建立一个整理分支，不合并旧工作树整包代码。
- 对残留逐项判定：已覆盖/新架构取代的只归档；确有独有价值的测试或功能，以当前接口重写最小补丁，单独提交，并写明验证目标。
- stash仅作历史补丁保留；旧import已被新版注册表替代，当前辅助函数是否删除是另一个维护决定，不为清stash顺手删代码。

## C. 仓库结构治理与门禁

- 单独治理提交：仅从Git索引移除3个错误gitlink，实际磁盘目录先保留；在`.gitignore`只加入`.claude/worktrees/`，不忽略整个`.claude/`。
- 新增迁移测试先跑专项，再在隔离环境跑完整pytest；静态检查、diff检查、密钥模式检查及审查通过后，以一个PR合并main。沿用`tests/conftest.py`临时库隔离，不运行付费采集。
- 不回滚到旧品牌表、旧随机分类或旧接口契约；不因“减少分支数”改变产品行为。

## D. 清理已合并引用

- PR完成后，对每条普通旧分支再次验证当前tip是origin/main祖先，确认无新工作，才删除本地/远程旧分支；保留main和develop。候选为8条普通本地旧分支、8条远程旧分支，另3条worktree分支须等对应工作树处置完成。
- 删除是独立执行授权范围；用户仅批准“备份和测试迁移”时，不删除任何分支、工作树或stash。
- 3个脏worktree先完成保全和残留处置，再在用户明确授权清理的范围内移除；不能直接用强制删除代替备份。
- 两个干净审查副本先确认ignored内容仅可重建产物，再移除。
- stash只有在备份通过、唯一内容已处置后才删除；可先保留，不妨碍主分支整洁。

## 验收标准

- main无遗漏的已提交分支内容；所有迁移均有最小范围说明和测试证据。
- 根仓库不再跟踪嵌套worktree gitlink，主目录不再显示它们为修改。
- 所有删除对象均有恢复方式；保留的develop、草稿及本机配置均明确列出。
- 生产代码不因整理回退；若只增加测试/忽略规则/文档，不需要重新部署或发起付费验收。

## 证据

- [分支祖先关系及工作树快照](../../tmp/outputs/branch-audit-20261217/branch-inventory.json)
- [本次实时版本PR](https://github.com/zjgulai/AD-Growth/pull/4)
- [发布验收报告](../../docs/workflows/release-acceptance-20261217.md)

## 2026-12-17 执行记录：先备份与测试迁移

用户本轮仅授权“先备份并迁移测试”，不执行本方案C/D中的gitlink治理、删除、PR合并或部署。

- 备份完成于`20261217T090108Z`：[manifest](../../tmp/outputs/branch-backup-20261217/20261217T090108Z/manifest.json)、[恢复说明](../../tmp/outputs/branch-backup-20261217/20261217T090108Z/recovery-guide.md)。
- 保存24条Git refs、1个stash、6个工作树状态/patch、10份文件快照；35个备份载荷SHA256逐一复核。
- bundle通过完整性检查并在独立bare clone恢复refs；临时index逐项应用暂存与未暂存patch，恢复文件hash与快照相同。stash索引树和工作树也单独重建校验通过。
- 原分支、stash及三个脏worktree的6处改动均未变化。ignored数据库、.env、密钥、虚拟环境与缓存没有复制，原件不删除。
- 测试迁移在独立分支`test/branch-residue-migration`，目录`tmp/checkouts/test-residue-migration`，基于`4c43796`进行，不覆盖旧工作树或main。
- 四类断言已迁入现有测试文件：只改`tests/test_step25_v50_category_blitz.py`，+38/-1，最终348行；原15个测试函数全部保留。专项测试95项通过（基线54项，新增参数化41项）。
- 父会话复核diff、独立旧域名常量、原测试保留及产品/隔离文件未变化；在迁移工作树运行完整`.venv/bin/python -m pytest -q`，**556 passed / 87.30s**（原基线515，增加41个参数化用例）。结果绑定基线`4c43796f962a28f3aaccc124036594e63aa7138b`及未提交测试文件SHA256 `7af926ddf17fee345151a911c396d0b52fb1162579355dfa12657410abd6f068`，不是新提交级结果。
- 追加4类隔离故障注入：唯一但错误域名、样例错误host、逐ad标记反转、错品牌域名放行，均触发对应新增断言失败；注入仅发生于pytest monkeypatch，生产源码未修改。首轮取证脚本因多行assert输出截断误判1项，核对日志并修正检测后4/4确认有效，未修改测试断言来迎合结果。
- [完整pytest日志](../../tmp/outputs/branch-audit-20261217/test-migration-full-pytest.log)、[执行回执](../../tmp/outputs/branch-audit-20261217/test-run-receipt.json)、[差异核对](../../tmp/outputs/branch-audit-20261217/test-migration-diff-review.json)、[故障注入结果](../../tmp/outputs/branch-audit-20261217/test-migration-mutation-check.json)、[迁移补丁](../../tmp/outputs/branch-audit-20261217/test-migration.patch)。
- **本阶段完成**：没有暂存、提交、push、合并、删除或部署。变更只在新工作树测试文件中，main未变；旧工作树和stash保持原状。提交级Kander审查未运行，需后续提交授权后执行，不以未提交diff复核冒称正式门禁。
