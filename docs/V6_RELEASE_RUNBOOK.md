# AD-Growth v6.0.0 GA 生产发布、宿主机分层巡检与业务验收 Runbook

适用目标：**`https://know.luteos.com`**（独立网关隔离部署实例 `ad-growth-know`，严禁影响同机 `aigc.sagegogo.com` 及其他容器）。

---

## 一、生产隔离架构基线（必须保持不变）

| 维度 | 生产标准值 | 安全约束 |
| :--- | :--- | :--- |
| Compose 项目名 | `ad-growth-know` | 仅操作单服务 `ad-growth`，禁止 `docker compose down` 全局清理或改动其他容器 |
| Compose 文件 | `deploy/docker-compose.isolated.yml` | 独立编排，不与根目录旧 `docker-compose.yml` 叠加 |
| 私有网关监听 | `172.20.0.1:18100 -> 8000` | 仅宿主机共享 Nginx 反代访问，严禁暴露 `0.0.0.0:18100` 或 `8000` 到公网 |
| 独立环境文件 | `/opt/ad-growth-know/shared/env.prod` | 权限 `0600`；`APP_PUBLIC_ORIGIN=https://know.luteos.com`、`AUTH_ENABLED=true`、`COOKIE_SECURE=true` |
| 独立数据目录 | `/opt/ad-growth-know/shared/runtime_data` | 属主 `10001:10001`；单 Uvicorn worker 独占，禁止拷贝开发机 `.duckdb` |
| 独立备份目录 | `/opt/ad-growth-know-backups` | 权限 `0700`；每次升级自动冷备多槽 DuckDB、WAL 与 `env.prod` |
| MCP 域名隔离 | `https://know.luteos.com/mcp` | 投放诊断/雷达/合规引擎（68 工具）；严禁与知识库 `https://ad.sagegogo.com/mcp/` 混用 |

---

## 二、`know.luteos.com` 标准不可变 SHA 滚动升级步骤

### 1. 本地门禁通过后打包不可变 `linux/amd64` 镜像（推荐离线镜像包传输）
```bash
export ADG_RELEASE_SHA="<已验收40位完整Commit_SHA>"
docker build --platform linux/amd64 \
  --build-arg ADG_RELEASE_SHA="${ADG_RELEASE_SHA}" \
  -t momcozy-ad-growth:6.0.0 .
docker save momcozy-ad-growth:6.0.0 | gzip > /tmp/ad-growth-v6.0.0-${ADG_RELEASE_SHA:0:12}.tar.gz
shasum -a 256 /tmp/ad-growth-v6.0.0-${ADG_RELEASE_SHA:0:12}.tar.gz
```
（若服务器直连 GitHub 受阻，同时导出 `git bundle create /tmp/ad-growth-v6.0.0.bundle main` 并传至服务器做 `git fetch /tmp/ad-growth-v6.0.0.bundle main:remotes/origin/main && git merge --ff-only refs/remotes/origin/main`。）

### 2. 服务端加载镜像并执行一键隔离滚动升级
```bash
docker load -i /tmp/ad-growth-v6.0.0-${ADG_RELEASE_SHA:0:12}.tar.gz

cd /opt/ad-growth-know/repo
ADG_RELEASE_SHA="${ADG_RELEASE_SHA}" \
COMPOSE_PROJECT_NAME="ad-growth-know" \
ENV_FILE="/opt/ad-growth-know/shared/env.prod" \
ADG_DATA_DIR="/opt/ad-growth-know/shared/runtime_data" \
ADG_BACKUP_DIR="/opt/ad-growth-know-backups" \
ADG_BIND_ADDR="172.20.0.1" \
ADG_BIND_PORT="18100" \
ADG_IMAGE="momcozy-ad-growth:6.0.0" \
PUBLIC_ORIGIN_EXPECTED="https://know.luteos.com" \
./deploy/rollout_know_luteos_v60.sh --no-fetch
```

### 3. 脚本内置自动验收项（全部通过才签署成功）
1. 校验 `HEAD`、`origin/main` 与 40 位 `ADG_RELEASE_SHA` 完全一致，拒绝任何脏工作区、弱 `SESSION_SECRET` 或误拷 `.duckdb`。
2. 停机冷备 `na_main / eu_main / sandbox` 全部 DuckDB 槽位与 WAL 至 `/opt/ad-growth-know-backups`。
3. 核验 `/healthz` 返回 `{"status":"ok","version":"6.0.0","auth_enabled":true}` 且匿名业务 API 返回 `401`。
4. 在 `sandbox` 槽执行 `$0` 零外呼自检：确认 **`68` 个 EMG-MCP 工具（`15` 个异步重型工具）**、**`4` 大战略品类（含 `baby_monitor_bm04`）**、**`3` 家官方 Google 实名法人（香港 `HK` / 美国 `US` / 深圳 `CN`）** 全部就绪。

---

## 三、宿主机 B 档（`$220/月` 硬上限）分层定时巡检 Crontab 模板

Web 容器内无任何后台自动烧钱循环（页面首启 `0` 外部 HTTP 请求）。定时巡检统一由宿主机 `crontab -e` 驱动容器内 `patrol_v6.py`，每轮先过根库 `$220` 月度熔断锁与单日预算锁，并自动清理超 7 天过期原始缓存：

```cron
# 1. 每日 03:15 多槽位 DuckDB 热备（保留 14 天）
15 3 * * * BACKUP_DIR=/opt/ad-growth-know-backups /opt/ad-growth-know/repo/deploy/backup_duckdb.sh >> /var/log/adg-backup.log 2>&1

# 2. T0 美区夜间/周末品牌词防劫持高频巡检（UTC 02:00 / 06:00 / 10:00，对应北美夜间盗刷高发段，单次上限 $0.25）
0 2,6,10 * * * docker exec ad-growth-know-ad-growth-1 python /app/patrol_v6.py --job brand-guard-9m --tier T0_US_NIGHT --workspace na_main --max-run-usd 0.25 >> /var/log/adg-patrol-t0.log 2>&1

# 3. T1 核心四国（UK/DE/FR/CA）每日品牌词巡检（UTC 07:30，单次上限 $0.35）
30 7 * * * docker exec ad-growth-know-ad-growth-1 python /app/patrol_v6.py --job brand-guard-9m --tier T1_CORE --workspace eu_main --max-run-usd 0.35 >> /var/log/adg-patrol-t1.log 2>&1

# 4. T2 扩展四国（AU/PL/IT/ES）每周一/三/五巡检（UTC 08:30，单次上限 $0.30）
30 8 * * 1,3,5 docker exec ad-growth-know-ad-growth-1 python /app/patrol_v6.py --job brand-guard-9m --tier T2_EXT --workspace eu_main --max-run-usd 0.30 >> /var/log/adg-patrol-t2.log 2>&1

# 5. 全品类竞对双口径变化率与独立站双源新品雷达（每周一/四 UTC 09:00，单次上限 $0.40）
0 9 * * 1,4 docker exec ad-growth-know-ad-growth-1 python /app/patrol_v6.py --job velocity-launch --category ALL --workspace na_main --max-run-usd 0.40 >> /var/log/adg-patrol-velocity.log 2>&1
```

> **退出码监控集成**：传入 `--fail-on-p0` 时，`0` = 正常完结，`1` = 参数或运行异常，`2` = 检出 P0 直跳劫持或竞对真新片 `>50%` 激增（可直接对接运维告警钩子）。

---

## 四、应急回滚预案（分钟级无损回退）

1. **自动回滚**：若新镜像健康检查或身份校验失败，`rollout_isolated.py` 自动读取本次备份目录中的 `rollback.json`（保留旧镜像不可变 `sha256` 与旧有效环境变量）恢复服务。
2. **手动镜像回滚**（不覆盖生产 DuckDB 数据）：
   ```bash
   LATEST_BK="$(ls -td /opt/ad-growth-know-backups/* | head -n 1)"
   docker compose -p ad-growth-know -f "${LATEST_BK}/rollback.json" up -d --no-build --no-deps ad-growth
   curl -fsS http://172.20.0.1:18100/healthz
   ```
3. **数据回滚**（仅在明确批准回退数据库文件时执行）：先 `docker compose -p ad-growth-know stop ad-growth`，将 `${LATEST_BK}/ad_growth*.duckdb*` 拷回 `/opt/ad-growth-know/shared/runtime_data` 并确认 `chown 10001:10001` 后再启动。
4. **网关层**：升级不修改共享 Nginx 配置；如需临时摘除新域名入口，仅注释 `know.luteos.com` 独立 `server` 块并在 `nginx -t` 通过后 `nginx -s reload`，绝不重启共享网关容器。

---

## 五、业务方 10 分钟验收演示剧本（李睦 · 张观佳）

1. **第 1–2 分钟 · `01 今日决策` 三大主轴驾驶舱与高管周报**：
   - 登录 `https://know.luteos.com`，顶栏切至 `[沙盒]` + `[品类：BM04 婴儿监视器 ▾]`。
   - 查看 `01 今日决策` 下方三张 v6 战略卡片（品牌词防劫持 / 竞对风向与新品 / 词池与策略交付），点击右上角 `导出周报` 展示新增的「v6.0 三大主轴战略攻防专章」。
2. **第 3–5 分钟 · 面向张观佳（`02 → 品牌词违规抓捕` & `05 → 品类战略与官方法人`）**：
   - 在 `05 参数口径 → 品类战略与付费白名单` 展示预置的 **香港路特科技 (`HK`)、美国路特创新科技 (`US`)、深圳路特创新科技 (`CN`)** 三大官方 Google 实名认证主体（零点击排己省 85% 代理费，自动拦截 `TIAN, YU` 与异国同名伪造壳公司）。
   - 切至 `02 → 品牌词违规抓捕`，点选违规工单查看 **7 大联盟（Webgains/Fosho/Recomsale/Awin/Impact/CJ/Rakuten）区域项目 `Sub-ID` 与流量主 `Publisher ID` 精准拆解**、盗用横幅洗白标记及一键生成的英文官方拒付清退函（Dossier）。
3. **第 6–8 分钟 · 面向李睦（`03 → 竞对风向与新品雷达` Stitch `08.2`）**：
   - 展示 `eufy Baby` 近 8 周 **实线去重真新片 vs 虚线广告组实例** 双口径趋势（消除旧素材重发伪激增）、单落地页 `/products/eufy-e21` 7 日 `24` 条变体集中轰炸预警，以及底部官网 `/products.json` + 新落地页双源共振新品清单；现场点击 `推送选品群` 与 `生成截流词单`。
4. **第 9–10 分钟 · 面向李睦（`03 → 词池与策略交付舱` Stitch `08.3` & `/tools`）**：
   - 展示 `BM04` 12 个月双波峰季节曲线（`1.68x`）、`HelloBaby / VTech` 纯搜索收割 vs `eufy` 双线强攻错位表、`SpaceView (-56%)` 老机换购池、5 类承接漏斗与 `自有在投素材漏讲卖点：20人共享、智能安全区检测`。
   - 点击 `导出 12 组投放词单 CSV`（现场打开第 12 组确认 `prevent SIDS / HSA / FSA` 合规否定词与 `breathing -> BM08` 跨款排除词）与 `推送策略草稿至 AD-Agent 知识库`；最后打开 `/tools` 确认 `https://know.luteos.com/mcp` 动态配置、`68 Tools / 15 Heavy Async` 与 `$220` 月度硬预算熔断条。
