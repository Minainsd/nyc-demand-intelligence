# 工作记录：2026-11-15 晚 至 11-16（Week 8 check-in）

> 按时间顺序记录今天做的每一步：做了什么、为什么这样做、命令、遇到的问题和解决办法、结果。
> 标注规则：**[本地]** = 在 Mac 上用 Spark local mode 运行；**[Dataproc]** = 在课程的 GCP 集群上实际运行。

---

## 第 1 步：理清作业要求，确认题目

- Week 8 check-in 要交一份 slides（PDF 或 PPTX），覆盖 4 部分：数据模型、已完成的工作、EDA 和初步结果、还没解决的问题和后续计划。截止 11/16 23:59 CT，11/17 课上演示
- 评分标准："数据模型合理且足够" + "能展示的真实进展，而不是关于计划的 slides"
- 题目沿用 10/27 交的 proposal（`Final/ScalableData_FinalProject_ZifeiQu.pdf`）：**按 NYC taxi zone 预测下一小时的上车量，并找出需求热点**，数据是 TLC 的 Yellow Taxi + HVFHV（Uber/Lyft）
- 决定：check-in 用 **2024 全年**数据（一年已经算完整结果，几十分钟能跑完，出错还来得及重跑）；2023–2025 全量留给 final

## 第 2 步：检查环境

| 检查项 | 结果 | 处理 |
|---|---|---|
| gcloud 默认项目 `scalabledata` | **没开 billing**，所有 API 都报错 | 改用课程项目 `project-87dfb9d5-1269-40d5-a17`，每条命令都显式加 `--project`，不改默认配置 |
| 课程项目 | billing 已开启；区域 us-east1；vCPU 配额 32 | 沿用 Week 2 的设置 |
| GCS bucket | `gs://project-87dfb9d5-1269-40d5-a17-adsp32030-east1` 已存在 | 本项目数据放在其中的 `final/` 下 |
| 数据大小 | HVFHV 每月约 473 MB，Yellow 每月约 50 MB | 2024 全年约 6.5 GB |
| 本地 Python | 系统默认是 3.14 | 改用 **3.12**，和 Dataproc 2.2（Spark 3.5）更接近 |

## 第 3 步：建立项目结构和本地环境 [本地]

- 目录：`Final Project/{jobs, scripts, tests, slides, figures, data}`
- 虚拟环境：`Final Project/.venv`（Python 3.12），装了 `pyspark==3.5.3`、pandas、pyarrow、matplotlib、pytest
- `data/` 和 `.venv/` 已被根目录的 `.gitignore` 忽略，不会提交
- 下载了 2024-01 的 Yellow 和 HVFHV 各一个文件，以及 `taxi_zone_lookup.csv`，放到 `data/raw/`，用来看 schema（原始文件只读，不修改）

**看 schema 时的发现：**
- 两种服务的列名不同：Yellow 是 `tpep_pickup_datetime` / `trip_distance` / `fare_amount`，HVFHV 是 `pickup_datetime` / `trip_miles` / `base_passenger_fare`
- 有些月份的列类型会变（比如 `Airport_fee` 的大小写），所以**不能一次性读 12 个月再合并 schema**，要每个月单独读、选列、转换类型，再 union
- zone 编号 264 和 265 分别是 Unknown 和 Outside of NYC，只有 1–263 是有效 zone

## 第 4 步：写主 Spark job `jobs/build_tables.py`

**数据流：** raw Parquet → `trips_clean`（silver）→ `zone_hour_demand`（gold）→ `features_zone_hour`（gold）→ `summaries/`

1. **读取**：按月逐个读取，把两种服务映射到统一的 schema：`service, src_month, pickup_ts, dropoff_ts, pu_zone, do_zone, miles, fare`
2. **清洗**：5 条规则，每行只记录**第一条**不通过的规则，按原因计数：
   - `null_timestamp`：上车或下车时间为空
   - `pickup_outside_file_month`：上车时间不在文件所属的月份（TLC 文件里会混入其他日期）
   - `pickup_zone_unknown`：上车 zone 不在 1–263
   - `bad_duration`：时长 ≤ 0 或 > 6 小时
   - `bad_distance`：距离 < 0 或 > 200 英里（0 英里保留）
3. **写 silver**：`trips_clean`，按 service 和 month 分区
4. **聚合**：按 `(service, pu_zone, pickup_hour)` 分组，计算 pickups、平均距离、平均车费、平均时长
   - 这个分组键就是 **shuffle 的 intermediate key**。Spark 会先在 map 端做部分聚合（相当于 combiner），所以跨过 shuffle 的只是部分计数，而不是 2.8 亿条行程
5. **补零**：services × 263 zones × 当年每个小时做 cross join，再 left join 实际计数，没有上车的小时填 0
   - 原因：不补零的话，"上一小时"实际上可能是 3 小时前，lag 特征会错
6. **时区**：Spark session 设为 UTC。TLC 的时间是纽约当地时间（没有时区），用 UTC 计算可以避免夏令时造成的缺失或重复小时
7. **特征**：按 (service, zone) 分区、按小时排序的窗口函数：`lag_1h`、`lag_24h`、`lag_168h`、`roll_mean_24h`
8. **Baseline**：最后一个月（12 月）作为 holdout，计算 3 个朴素预测的 MAE：上一小时、昨天同一小时、上周同一小时
9. **汇总表**：每小时规律、每日总量、各 zone 总量（CSV），以及 `run_report`（JSON，含行数、质量统计、MAE、运行时间）

## 第 5 步：手算样本测试 `tests/test_build_tables.py` [本地]

- 造了 12 笔行程（Yellow 9 笔 + HVFHV 3 笔），每条清洗规则都覆盖到，还包括整点边界（08:59:59 算 08 点）、补零的小时、正好相隔 168 小时的两笔行程
- 每个预期值都**先手算好写进测试**，比如 Yellow zone 237 在 01-15 08:00 有 3 笔，平均距离是 (1.5 + 2.5 + 0) / 3
- 5 个测试：质量计数、grid 是否完整（2 × 263 × 744 = 391,344 行）、手算的格子、lag 值、总数守恒

**遇到的问题：** 第一次跑有 2 个失败，看到 `pickup_hour=08:00` 但 `hour_of_day=14`
- 原因：PySpark 用 Mac 的本地时区（芝加哥，UTC−6）转换测试里用来查找的 Python datetime，而 job 是用 UTC 算的。**job 本身没有问题**，Dataproc 的机器也是 UTC
- 解决：测试开头设置 `TZ=UTC`
- **结果：5 / 5 通过**（约 16 秒）

## 第 6 步：用真实数据做本地验证 `scripts/local_checks.py` [本地]

用 2024-01 Yellow（2,964,624 笔）跑完整的 job，用时 11.7 秒，然后做了两项检查：

1. **Spark 和独立的 pandas 实现对比**：用 pandas 从头重写同样的清洗和 (zone, hour) 计数，不复用 Spark 的代码，逐个格子对比
   - 结果：**76,162 个格子，0 个不一致**，两边总数都是 2,950,081
2. **加 combiner 和不加 combiner**：同样的计数，分别用 RDD 的 `reduceByKey`（map 端合并）和 `groupByKey`（不合并）
   - 结果：**76,162 个 key 完全相同**，总数相同
   - shuffle 写入量 0.86 MB vs 1.04 MB。差距不大，因为数据会压缩，而且 PySpark 的 groupByKey 也会在 Python 端分批处理
- 1 月的 baseline（只有 Yellow）：上一小时 4.27，昨天同一小时 4.95，**上周同一小时 3.27 最好**

**遇到的问题：** `toPandas()` 报错 `No module named 'distutils'`
- 原因：PySpark 3.5 依赖 `distutils`，Python 3.12 已经把它移除了
- 解决：`pip install setuptools`（提供兼容的 distutils）

## 第 7 步：准备 Dataproc 脚本

- `jobs/ingest.py`：一个 PySpark job，每个文件是一个 Spark task，在 worker 上**并行**执行 `curl TLC CDN | gcloud storage cp - gs://…`，文件不经过 Mac
- `scripts/dataproc.sh`：子命令 `create | ingest | build | pull | status | delete`，用环境变量 `YEAR`、`MONTHS` 控制范围
- 集群：1 master + 3 workers，都是 n2-standard-4（16 vCPU），约 $1/小时，空闲 30 分钟自动删除
- 不指定 zone，让 Dataproc 自动选择（Week 2 遇到过 zone 资源不足）
- 加了 `--public-ip-address`：Dataproc 2.2 默认只有内网 IP，访问不了外网，也就下载不了 TLC 数据
- **你同意后**才建集群

## 第 8 步：建集群 + 导入数据 [Dataproc]

```bash
./scripts/dataproc.sh create     # 集群放在 us-east1-c
./scripts/dataproc.sh ingest
```
- gcloud 提示 default 网络的防火墙允许 0.0.0.0/0 入站。这条规则项目里本来就有，没有改动，跑完马上删了集群

**遇到的问题：** 第一次 ingest，24 个文件全部失败："Permission denied … write to the parent directory"
- 原因：不是 GCS 权限问题。Spark task 以 `yarn` 用户运行，它的 home 目录不可写，`gcloud` 建不了配置目录
- 解决：命令前加 `export CLOUDSDK_CONFIG=$(mktemp -d)`
- **结果：24 / 24 成功，共 6.47 GB**。之后又逐个和 TLC 源文件核对大小，**0 个不一致**

## 第 9 步：跑 2024 全年 [Dataproc]

```bash
./scripts/dataproc.sh build
```

| 指标 | 结果 |
|---|---|
| 原始行程 | 280,640,168（Yellow 41,169,720 + HVFHV 239,470,448） |
| 清洗后 | 280,437,768（删掉 0.07%） |
| zone_hour_demand | 4,620,384 行 = 2 × 263 × 8,784，**和补零后的 grid 完全一致** |
| 运行时间 | 387 秒（6.5 分钟） |
| Spark 版本 | 3.5.3 |

**数据质量（按原因删掉的行数）：**

| 原因 | Yellow | HVFHV |
|---|---|---|
| 上车 zone 未知 | 146,199 | 9,451 |
| 时长异常 | 34,187 | 10,251 |
| 距离异常 | 1,091 | 801 |
| 上车时间不在文件月份 | 420 | 0 |
| **保留** | 40,987,823（99.56%） | 239,449,945（99.99%） |

**Baseline MAE（holdout：2024 年 12 月，所有 zone-hour）：**

| | 平均值 | 上一小时 | 昨天同一小时 | 上周同一小时 |
|---|---|---|---|---|
| HVFHV | 107.7 | **20.5（19%）** | 26.1（24%） | 26.2（24%） |
| Yellow | 18.7 | **4.9（26%）** | 5.5（29%） | 6.6（35%） |

- 发现：1 月是"上周同一小时"最好，12 月却是"上一小时"最好，因为节假日打乱了每周的规律。所以模型需要节假日特征

## 第 10 步：拉回结果，删除集群

```bash
./scripts/dataproc.sh pull      # 汇总表 + gold zone_hour_demand → data/out/dataproc/
./scripts/dataproc.sh delete
```
- GCS 存储：raw 6.47 GB → silver 5.10 GB → gold 0.12 GB（约缩小 50 倍）
- 删除后确认集群列表为空

## 第 11 步：EDA 图 `scripts/make_figures.py` [图在本地画，数据来自 Dataproc]

- 配色先用 dataviz 的校验脚本检查过，色盲情况下也能区分：HVFHV 固定蓝色 `#2a78d6`，Yellow 固定橙色 `#eb6834`
- 4 张图（`figures/`）：
  1. 一天内每小时的占比（工作日 / 周末）：工作日 HVFHV **早上 8 点**有高峰（6.0%），Yellow 的高峰在**傍晚 6 点**（7.5%）
  2. 2024 每日总量：HVFHV 大约是 Yellow 的 6 倍，占全部行程的 **85%**
  3. 前 10 名 zone：Yellow 的前 10 占 **38%**（集中在曼哈顿和机场），HVFHV 只占 **13%**（布鲁克林也有 zone 上榜）
  4. 3 个 baseline 的 MAE 占均值的百分比
- 第一版有标签重叠，修好后重新画了一遍

## 第 12 步：做 slides `slides/` [内容来自 Dataproc 结果]

- `prep_data.py`：从 run_report 和汇总表生成 `deck_data.json`，**slides 里的数字都从这里自动读取，没有手抄**
- `build_deck.js`：用 pptxgenjs 生成 14 页，图表都是原生 PowerPoint 图表（可编辑）
- 结构：标题 → 问题和进度 → ① 数据模型（3–5 页）→ ② 已完成（6–7 页）→ ③ 数据发现（8–12 页）→ ④ 缺口和计划（13–14 页）
- 加之前先核实了两个说法：24 个文件大小都和源文件一致；每周数据确实在新年、7 月 4 日、8 月下旬、感恩节（Yellow）、圣诞这几周下降
- 渲染出来逐页检查后，改了：标题改成左对齐，第 7、13、14 页的卡片空白太多，压缩了高度并补上内容
- 根据你的检查，又改了 **3 处说得过满的措辞**：
  1. 第 3 页 "byte-for-byte" → "sizes match the TLC source"（只核对过大小，没有核对内容）
  2. 第 5 页的 combiner 检查加上 "(local test, Jan 2024 yellow)"
  3. 第 3–4 页 dim_zone 和 hour spine 注明 "built in-job, not persisted"
- 文件校验通过；你在 PowerPoint 里导出了 PDF，我检查过：14 页，字体是真的 Cambria / Calibri，3 处修改都在

## 第 13 步：Git

- 新建分支 `final-project-week8`（原来在 main 上，main 还没有任何 commit）
- `b96265c`：Final Project 的代码、测试、脚本、图、slides（14 个文件）
- `ee4b40a`：`.gitignore` 加上 `env.sh` 和 `Neo4j-*.txt`
- 扫描了其他未跟踪文件，没有发现真实密钥（都是占位符；真正的 Neo4j 密码在 `.env` 里，已被忽略）
- **没有推送到任何远程仓库**；最后的措辞修改、WORKLOG.md、PLAN.md 还没提交

## 第 14 步：费用检查（11/16）

- 全部为 0：Dataproc 集群、虚拟机、磁盘、静态 IP、Composer、Cloud Run、Cloud Functions、Pub/Sub 订阅、BigQuery 数据集
- 还在计费的只有 GCS，约 13.3 GB，每月约 $0.3（raw 和 silver 故意保留，12 月可以复用）

---

## 今天产生的文件

| 文件 | 作用 |
|---|---|
| `jobs/ingest.py` | 并行把 TLC 文件导入 GCS |
| `jobs/build_tables.py` | 主 pipeline：清洗 → 聚合 → 补零 → 特征 → baseline → 汇总 |
| `tests/test_build_tables.py` | 12 笔行程的手算测试 |
| `scripts/local_checks.py` | 和 pandas 对比 + combiner 对比 |
| `scripts/dataproc.sh` | 集群操作 |
| `scripts/make_figures.py` | 4 张 EDA 图 |
| `slides/prep_data.py`、`slides/build_deck.js` | 生成 slides |
| `slides/Week8_Checkin_ZifeiQu.pptx` / `.pdf` | 要提交的 slides |
| `data/out/`（git 忽略） | 运行报告、汇总表、日志 |
| `PLAN.md` | 剩余步骤的计划 |

---

# 2026-11-27: scaling up to 3 years + a second data source + big-data evidence (following the professor's feedback)

## 1. Rewrite PLAN.md
- Mapped every item of the professor's feedback and the final requirements to a specific step. Budget approved at $15; GitHub repo will be public; Atlas will reuse the existing cluster.

## 2. Schema check `scripts/check_schemas.py` [local, reads only Parquet footers]
- 72 files (2023–2025 × 12 months × 2 services): the required columns are present in all of them.
- PULocationID is int32 in some files and int64 in others. The job casts each file before union, so this has no effect.
- **843,752,700 rows, 19.71 GB in total.**

## 3. Second data source: weather `jobs/ingest_weather.py` [local]
- Open-Meteo historical archive, Central Park, hourly temperature, precipitation, snowfall and wind speed.
- 26,304 hours with 0 missing values. Labels are New York local time, with no gaps or duplicates at DST changes, the same convention as TLC, so it joins 1:1.
- 6.6% of hours are "rainy" (≥ 0.5 mm).

## 4. `build_tables.py` refactor [local]
- `--year/--months` replaced by `--start/--end`, so lags cross year boundaries.
- Silver is partitioned by service/src_year/src_month.
- New persisted tables:
  - `gold/dim_zone`
  - `gold/dim_holiday`: US federal holidays computed by rule, including the weekday observed when the holiday falls on a weekend
  - `gold/dim_hour`: calendar, holiday, day before / day after holiday, weather, is_rain
- New features: lag_2h, same_hour_mean_4w, calendar, holiday and weather columns.
- Regression check: Jan 2024 yellow re-run with the new code. Row counts, quality counts and MAE are exactly the same as before.

## 5. Tests [local] — 9/9 passed
- The fixture now covers 2023-12 + 2024-01:
  - cross-year lag_168h (12-31 23:30 → 01-07 23:30)
  - MLK Day and the day before / after it
  - weather join and is_rain
  - same_hour_mean_4w = 0.25
  - lag_2h
- New `tests/test_hotspots.py`: 4 zones with hand-computed mean and σ, including the edge cases "exactly equal to the threshold is not a hotspot" and "fewer than 10 pickups is not a hotspot".
- Problem: the Spark worker's Python version differed from the driver's (3.11 vs 3.12). Fix: tests set `PYSPARK_PYTHON` to the venv's Python.

## 6. Ingest 2023 + 2025 [Dataproc]
- 48/48 files ok, every size equal to TLC. GCS raw now holds 72 files, 19.7 GB.

## 7. Big-data evidence [Dataproc]
| Data | single-node n2-standard-4 (4 vCPU / 16 GB) | 1 master + 3 workers (n2-standard-4) |
|---|---|---|
| 2024-01 (1 month) | 164 s ✓ | – |
| 2024-01..03 | **killed for memory** | – |
| 2024-01..06 | **killed for memory** | – |
| 2024 full year (280M rows) | **killed for memory** (after about 5.5 min) | **397 s ✓** |
| 2023–2025 (844M rows) | – | **1,179 s ✓** |

- Cause of the failures: the job failed with no Spark error. Over ssh, syslog shows `earlyoom: sending SIGTERM … java` and `ProcessKilledDueToMemoryPressure`: the OS memory protection killed the Spark driver when memory hit 0.4%.
- Caveat: these are default Dataproc settings. Tuning, such as not caching, might let a single node finish slowly.
- 3-year Spark metrics (History Server REST API, `jobs/collect_metrics.py`):
  - 7 executors / 14 cores
  - 78 GB bytes scanned (raw + silver + gold reads combined)
  - shuffle 0.92 GB (thanks to map-side partial aggregation, 844M trips shrink to under 1 GB crossing the shuffle)
  - **disk spill 4.1 GB**, peak executor heap 5.5 GB
- 2024, 3 workers: shuffle 0.31 GB, no spill.

## 8. 3-year build hard checks [Dataproc] — all passed
- raw 843,752,700 = the schema-check total
- clean 842,405,157; per service, raw − rejected = kept
- zone_hour_demand 13,835,904 = 2 × 263 × 26,304
- Σ pickups = clean trips
- Weather present for all 26,304 hours; 840 holiday hours
- Kept: HVFHV 99.991%, yellow 99.001%
  - Yellow bad_duration jumped to 639k, much higher than 2024. **Next: check whether this comes from the 2025 data.**
- Dec 2025 holdout baseline MAE:
  - HVFHV mean 113.0 → last-hour 21.4 / yesterday 26.8 / last week 27.8
  - yellow mean 21.7 → 5.6 / 6.4 / 7.6

## 9. Written and run end-to-end locally (not yet run on the cluster)
- `jobs/train_model.py`:
  - GBT, GBT without weather, LinearRegression, plus 4 baselines
  - time split; target encoding from the training period only
  - hotspots; outputs forecasts, hotspots, model and metrics
- `queries/q1–q7*.sql` + `jobs/run_queries.py`:
  - congestion pricing, rain, model vs baseline, hotspot ranking, airports, holidays, market share
  - all 7 run locally
- `jobs/export_serving.py`: Mongo documents (zone_daily with 24 hours embedded, forecasts_daily, hotspots) + Spark totals for the cross-check
- `jobs/stream_forecast.py` + `jobs/replay.py`:
  - Structured Streaming: 1-hour windows + watermark, foreachBatch forecasts the next hour
  - Locally the live-path lag_1h matches the batch features, 789/789.
  - Fixed a bug where timestamps shifted by the Mac's time zone.
- `scripts/load_mongo.py`: bulk upsert, indexes, Atlas Search autocomplete, Spark-vs-Mongo cross-check. **Not tested: no real Atlas connection string yet.** The week5 .env only holds a placeholder.

## 10. Agent documentation (requested by the professor)
- `CLAUDE.md` (project rules)
- `.claude/skills/dataproc-run`, `.claude/skills/validate-pipeline`
- `docs/AI_USAGE.md`

## 11. Cost
- Clusters ran about 35 min (3 workers) + about 30 min (single node), roughly $1–1.5.
- Both clusters deleted, 0 VMs.
- GCS is now 41.5 GB (including the bench/ test outputs), about $0.9/month.

## 12. Connect MongoDB Atlas [local, free] (2026-11-27, later the same day)
- Installed the Atlas CLI (`brew install mongodb-atlas-cli`); the user ran `atlas auth login` once.
  - The browser showed "127.0.0.1 refused to connect" afterwards. That is normal: the CLI closes its local callback server as soon as it receives the authorization code. The login had succeeded.
- Reused the existing free cluster **Cluster0 (M0, AWS us-east-1, 512 MB)**.
- Created a dedicated database user `nyc_demand_app` with readWrite on the `nyc_demand` database only. The password is random and was written straight into `Final Project/.env` (git-ignored, permissions 600). It never appeared in the chat.
- Network Access: added `0.0.0.0/0`, with the comment "remove after grading", because Dataproc and Cloud Run IPs are not fixed.
- Problem: the connection failed with `DNS query name does not exist`. Cause: Cluster0 had been **paused automatically** after a long period without use, and a paused cluster's DNS records are removed. Fix: the user clicked Resume on the web page.
- Verification: `scripts/load_mongo.py stats` returned `{"db": "nyc_demand", "collections": 0, ...}`, so the connection works and the database is empty.
- Code change: `scripts/dataproc.sh create` now installs `pymongo` on the cluster (`dataproc:pip.packages`), so the streaming job can write to Atlas.

## 13. Step B: MLlib model training [Dataproc] (job 28753b38, 01:50–02:43 UTC, 52 minutes)
- Data: gold/features_zone_hour, time split. train 7,713,264 rows (2023-01-29 to 2024-09-30) / valid 1,161,408 (2024 Q4) / **test 4,607,760 (all of 2025)**.
- Fit time: GBT 1,516 s, GBT without weather 1,374 s, LinearRegression 17 s.
- **Test-set (2025) MAE, pickups per zone-hour:**

| Model / baseline | HVFHV (mean 105.7) | Yellow (mean 20.9) |
|---|---|---|
| **GBT (with weather)** | **13.22** | **3.92** |
| GBT without weather | 13.19 | 3.91 |
| LinearRegression | 13.58 | 4.21 |
| last hour | 20.57 | 5.69 |
| same hour yesterday | 25.41 | 6.66 |
| same hour last week | 18.20 | 5.30 |
| 4-week same-hour mean | 15.58 | 4.66 |

- **Conclusion 1: the model clearly beats every naive baseline.** HVFHV MAE is 36% lower than last hour and 27% lower than the best baseline (last week). Yellow is 31% / 26% lower.
- **Conclusion 2: weather has almost no effect on the overall error.** 13.22 vs 13.19. In rainy hours there is a small gain, HVFHV 15.79 vs 15.95 (about 1%), and no gain for yellow. Reason: for next-hour forecasting, weather is already reflected in the lag of the previous hour or two. To be reported honestly, as a "negative but informative" finding.
- **Conclusion 3: holidays are where the weekly baseline breaks down.** On holidays, HVFHV last-week MAE jumps to 32.9 while GBT stays at 16.6. The holiday flags plus the near-term lags keep the model stable.
- RMSE caveat: for HVFHV, LinearRegression has a lower RMSE than GBT (25.1 vs 28.3). GBT does better on typical errors (MAE) but makes larger errors on a few very large zone-hours (likely limited by maxBins/depth). Mention in limitations; try larger depth or a log target if time allows.
- Feature importance: same_hour_mean_4w 0.80, lag_1h 0.04, hour_of_day 0.03, lag_2h 0.02 …
- **Hotspots (2025):** HVFHV has 171,057 actual hotspot zone-hours; the model predicted 63,853, of which 31,390 were correct. **precision 49%, recall 18%.** Yellow: precision 53%, recall 11%. Interpretation: when the model flags a hotspot it is right about half the time, but most sudden surges cannot be predicted from history alone.

## 14. Step C: 7 analysis queries [Dataproc] (job e8539267, 02:48–02:50 UTC, about 2 minutes)
- All 7 succeeded. Results were copied automatically to `queries/results/*.csv` (they go into the GitHub repo).
- **Q1 congestion pricing** (2025 vs 2024, Jan 5 to Dec 31; "Manhattan core" = Manhattan Yellow Zone, a proxy for the tolled area):
  - HVFHV: Manhattan core **−3.9%**, rest of NYC **+4.3%**, a difference of about 8 points. Consistent with the surcharge's effect on ride-hail in the tolled area.
  - Yellow: Manhattan core +12.1%, rest of NYC **+51.3%**.
  - Caveat: yellow 2025 shows unusually large growth outside Manhattan, together with the 2025 jump in bad_duration rejects. **Check whether the 2025 yellow data changed** (new recording rules / new type of trip) before concluding.
- **Q2 rain** (same hour and weekday/weekend, rainy vs dry):
  - HVFHV Manhattan +10.2%, Brooklyn +6.8%, Queens +4.7%.
  - Yellow is roughly flat (Manhattan +1.9%); Bronx −12.5%.
  - Meaning: rain moves demand to ride-hail. But the model's weather ablation showed this is already captured by the previous-hour lag.
- **Q3 where the model gains most** (MAE improvement over last hour):
  - Night and early morning gain the most: HVFHV 06:00 −68%, 01:00 −60%; yellow 00:00–07:00 about −50%.
  - Afternoon gains the least: HVFHV 15:00–16:00 about −7%, 21:00 −3%.
  - Meaning: last hour breaks down when demand rises or falls sharply (start/end of the morning peak); the model handles turning points with the 4-week same-hour pattern.
- **Q4 hotspot ranking (2025):**
  - HVFHV hotspots are concentrated in Queens and Brooklyn residential zones (Corona 1,314 hours, Elmhurst, East New York …), where the model catches 25–45%.
  - Yellow hotspots are in upper Manhattan / Harlem / Astoria (about 2–3× normal when they happen), where the model catches only 4–12%.
- **Q5 airports:**
  - Yellow's JFK share keeps falling: 5.25% → 4.85% → 4.26%; LGA 3.44% → 2.65%.
  - HVFHV's LGA share rises: 1.88% → 2.02%.
  - Peak hours: yellow airport pickups peak in the afternoon (14–16); HVFHV peaks at night (22–23).
  - Newark is almost entirely outside the TLC data (not an NYC zone).
- **Q6 holidays** (versus the same weekday 2 and 1 weeks before and after):
  - Christmas: HVFHV −27%, **yellow −58%**. Thanksgiving: −11% / −47%. July 4: −16% / −43%.
  - Yellow is much more sensitive to holidays (more commuting and business trips). This explains why "same hour last week" fails on holidays.
- **Q7 market share:**
  - Yellow's share of Manhattan pickups rises: 26.4% → 28.1% → 31.4% (2023→2025).
  - Yellow pickups in the outer boroughs grow fast from a tiny base: Brooklyn 0.47% → 2.63%, Bronx 0.24% → 1.19%.

## 15. Step D1: export Mongo documents [Dataproc job c7d69fff, about 2 minutes] + download to local
- Document counts: zones 263, zone_daily 576,496 (= 2 × 263 × 1,096 days ✓), forecasts_daily 191,990 (2025 test period), hotspots 274,269.
- Problem: during the download, macOS Gatekeeper blocked `gcloud-crc32c` (popup "Apple could not verify…"). The checksum of large files computed as 0 (`AAAAAA==`), gcloud reported `Source hash … does not match`, and 3 folders were deleted.
- Fix: `xattr -d com.apple.quarantine /opt/homebrew/share/google-cloud-sdk/bin/gcloud-crc32c` (removes the quarantine flag Homebrew added), then re-downloaded those 3 folders without rerunning Spark.
- Local sizes: zone_daily 125 MB, forecasts_daily 99 MB, hotspots 75 MB, zone_daily_check 14 MB, zones 28 KB.

## 16. Step D2: first Atlas load hit the space quota → slim down (option 1)
- First load: zones 263 ✓, zone_daily 576,496 ✓ (1,537 s, about 360 docs/s), then forecasts_daily failed at 40,000 with `you are over your space quota, using 512 MB of 512 MB. Writes are blocked`.
- Cause: **the free M0 cluster's 512 MB is shared by every database on Cluster0** (earlier assignments' databases are also on it), and indexes count too. My estimate before loading was wrong.
  - At the time nyc_demand held zone_daily data 200 MB + indexes 50 MB, and forecasts 36 MB.
- Decision (user chose option 1): Atlas only serves a recent window; the full history stays in GCS / Spark (gold tables + queries/results).
  - zone_daily: 2025 only (191,990 docs = 2 × 263 × 365 ✓, about 50 MB JSON)
  - forecasts_daily + hotspots: 2025-10-01 to 12-31 only (48,392 + 94,144 docs, about 24 + 28 MB JSON)
  - Removed the forecasts `last_hour` array (= actual shifted by one hour; the dashboard recomputes it). Removed 3 unused secondary indexes, keeping one per collection.
- Code: `scripts/load_mongo.py` gains `plan` (preview without touching Atlas), `reset` (drop our collections — dropping is allowed even while writes are blocked), and the date windows. The crosscheck uses the same window.
- Report wording: "the serving layer holds the most recent window because of the free-tier limit; batch analysis runs over the full 3 years".
- Reload succeeded (after `reset`): zones 263, zone_daily 191,990 (517 s), forecasts_daily 48,392 (140 s), hotspots 94,144 (252 s). All counts match `plan` exactly.
- `stats`: 334,789 docs; data 126.3 MB (uncompressed), storage on disk 48.0 MB, indexes 20.1 MB. Well within the quota.

## 17. Step D4: Atlas Search index [Atlas, free]
- `zones` gets search index `zone_search`: zone_name autocomplete (edgeGram 2–15) + string; borough string/token.
- Status READY. Test query "times sq" → Times Sq/Theatre District (230) first, then Union Sq (234) and Hudson Sq (125); ranking is sensible.

## 18. Step D5: Spark vs MongoDB cross-check [Atlas + local] ✅
- Same metric computed by two engines: daily pickups per service × zone × day (2025).
  - Spark: `SUM(pickups) GROUP BY service, pu_zone, date` on the hourly gold table (Dataproc, export_serving.py).
  - MongoDB: an aggregation pipeline `$sum` over the 24 hourly counts embedded in each zone_daily document.
- Result: 191,990 keys compared, **0 mismatches**; every document has exactly 24 hours; spark_sum = mongo_sum = **291,622,271**. Saved to `data/out/mongo_crosscheck.json`.

## 19. Step E: live streaming forecast demo [Dataproc + Atlas] ✅
- Code:
  - `stream_forecast.py` gains `--mongo-env-gcs`: the Atlas connection string is placed temporarily in our private GCS bucket and read by the job, so it never appears in the Dataproc console's job arguments. The script deletes it after the run (`Removing …/secrets/mongo.env` confirmed).
  - `dataproc.sh stream` starts replay (async) + streaming in one command.
- Run: replay of real trips from 2025-12-20 (Saturday) 16:00–23:00, one hour every 30 s. Structured Streaming trigger 20 s, ran 12 minutes.
- Output: 7 forecasts (target hour 17:00, 19:00 … 00:00), each for 526 zones; 11–16 hotspots per hour. Each micro-batch's forecast took about 21–28 s (the first 43 s, including warm-up).
- Atlas: `live_status` updates to the latest hour; `live_forecasts` holds 3,682 docs = 7 × 526 ✓.
- **Live vs batch consistency check:** for the same 3,682 zone-hours, the streaming forecasts were compared with the batch GBT forecasts (forecasts_daily):
  - mean |live − batch| = 0.06 pickups (rounding and similar)
  - MAE against actuals: live 14.18 vs batch 14.20
  - So the live path uses the same model and the same features as batch.
- Known limitation: when two hours finish in the same micro-batch (here 17:00 and 18:00 together), the code only forecasts the hour after the newest one, so target hour 18:00 is missing. Possible improvement: loop over every completed hour. Otherwise just state it in the report.

## 20. Step F1: Streamlit dashboard `app/streamlit_app.py` [local]
- Data source: reads only from MongoDB Atlas (live_status / live_forecasts / zones + Atlas Search / zone_daily / forecasts_daily / hotspots), plus small static results in `app/static/` (model metrics, benchmark table, the 7 query CSVs, all from Dataproc).
- 4 tabs (both services switchable):
  1. **Live forecast**: latest complete hour, the hour being forecast, the 15 busiest zones, the predicted hotspot list (from the streaming job).
  2. **Zone explorer**: Atlas Search autocomplete → daily pickups in 2025 → for a chosen day (Oct–Dec), 24 hours of actual vs GBT vs last hour.
  3. **Hotspots**: Q4 2025 hotspot ranking + precision/recall, computed live with a Mongo aggregation pipeline (`$group`).
  4. **Model & scale**: 2025 test MAE (models vs baselines), improvement by hour, single node vs cluster table.
- Smoke test (streamlit AppTest, both services): 0 exceptions. Sample values: HVFHV Q4 hotspot zone-hours 62,902, precision 54%, recall 24%.
- `app/requirements.txt` written (used by the Cloud Run deploy).
- User review of the screenshots → fixes:
  - Zone explorer: the "Actual" line (dark navy) was almost invisible on the dark theme → changed to green #22a06b.
  - Hotspots chart: legend colors were swapped (alphabetical order), and the ordering was not by hotspot hours → fixed the color domain explicitly and sorted by hotspot hours.
  - Model chart: half of the y-axis labels were hidden because they overlapped → taller chart and labelOverlap=False.
  - Long zone names truncated → labelLimit 260.
  - AppTest re-run: 0 exceptions.
- **Finding from the dashboard (data check):** Times Sq/Theatre District HVFHV on 2025-12-31 was 1,568 pickups (about 6,000 on normal days). Normal in the morning, collapsing from the afternoon, close to 0 after 18:00. That day citywide HVFHV was 769,227, the highest at year end. Explanation: Times Square is closed for the New Year's Eve ball drop. Demand does not disappear; it moves to nearby zones. A good example of "event-driven anomalies that lags cannot predict".
- Fixed the "Where the model helps most" chart title being cut off (moved it into a markdown title).

## 21. Step F2: Cloud Run deployment preparation
- `app/Dockerfile`: python:3.12-slim + requirements, Streamlit listening on $PORT=8080. `.dockerignore` excludes .env.
- `scripts/deploy_cloudrun.sh`:
  1. Enable Secret Manager.
  2. Copy MDB_URI from the local .env into Secret Manager `nyc-mdb-uri` (never printed).
  3. Grant the runtime service account read access to that secret.
  4. `gcloud run deploy --source app`: Cloud Build builds the image; min-instances 0, max 2, 1 vCPU / 1 GiB, public access.
  5. Print the URL and run a health check.
  - `delete` removes the service (after grading).
- Checked: run / cloudbuild / artifactregistry APIs already enabled (used in Assignment 3); secretmanager is enabled by the script.
- First deploy failed: the image built successfully but the push failed with `Permission 'artifactregistry.repositories.uploadArtifacts' denied`. Cause: newer projects run Cloud Build as the default compute service account, which is no longer granted Artifact Registry write access automatically. Fix: the script grants that account `artifactregistry.writer`, `logging.logWriter` and `storage.objectViewer` (project level).
- **Second deploy succeeded**: revision nyc-demand-dashboard-00001-nrb serving 100% of traffic.
  - **Public URL: https://nyc-demand-dashboard-875391735355.us-east1.run.app** (equivalent: https://nyc-demand-dashboard-hr7ahdsxqa-ue.a.run.app)
  - health check HTTP 200. Secret now at version 2 (version 1 was created by the first, failed deploy; same content).
- So far the cloud components are: GCS + Dataproc (Spark batch + Structured Streaming) → MongoDB Atlas (serving + Atlas Search) → Cloud Run (Streamlit). That is ≥ 3 course platforms.

## 22. Investigating the 2025 yellow anomaly [local, June 2024 vs June 2025 original files]
- Script: `scripts/investigate_yellow_2025.py` (output in `data/out/yellow_2025_investigation.json`).
- **Finding 1, the jump in bad_duration has a single cause: the new vendor 7 = Helix.**
  - June 2025: Helix had 67,573 trips (1.6% of the month), **and all 67,573 have dropoff time = pickup time** (duration 0), while distance (median 1.56 mi) and fare (median $12.1) are normal.
  - So these are real trips; only the dropoff timestamp is not recorded. 92% of them are in Manhattan core.
  - Our rule "duration ≤ 0 → bad_duration" rejects all of them, so **2025 yellow pickups are undercounted by about 1.6%, concentrated in Manhattan core**.
  - Vendors 1 and 2 have bad_duration rates similar to 2024 (about 0.03–0.1%).
- **Finding 2, the +51% outside Manhattan core is a real change, not a new vendor.**
  - Rest of NYC, vendors 1 + 2: 471,514 (June 2024) → 799,181 (June 2025), **+69%**. Their share outside the core rose from 13.3% to 18.7%.
  - New vendors are tiny (Myle 1,060, Helix 5,110).
  - Total trips for Curb (vendor 2) +27%. Plausible explanations (not verified): app e-hail / platform partnerships sending yellow cabs to the outer boroughs; drivers avoiding the toll zone after congestion pricing. The report should only say "observed shift; causes not identified".
- Myle (vendor 6): 1,516 trips, 70% outside the core, median fare $2.9 (odd), negligible.

## 23. Fix the cleaning rule (user chose "Fix and rerun")
- New rule in `add_reject_reason` (`jobs/build_tables.py`): `dropoff_missing` = duration == 0 **and** distance > 0 **and** fare > 0 → **kept** (quality category `kept_no_dropoff_time`), with duration set to NULL in silver (so avg_duration_min ignores it). Duration ≤ 0 with no distance or no fare is still `bad_duration`.
  - The rule does not depend on VendorID, so it also covers other vendors with the same recording defect.
- Fixture: original row 6 changed to 0 miles (still bad_duration). New row 10 (01-15 11:30→11:30, zone 161, 2.0 mi, $12) → kept_no_dropoff_time; zone 161 @11:00 pickups = 1, avg_miles = 2.0, avg_duration_min = NULL. **pytest 10/10**.
- Local checks with real data:
  - June 2025 yellow: kept_no_dropoff_time **66,312**; bad_duration drops from about 70k to **3,376**; clean 4,310,750 / raw 4,322,960 (99.72%).
  - Jan 2024 yellow (regression): kept unchanged at 2,950,081; only 39 newly kept rows, so 2024 is barely affected.
- Next: on Dataproc, rerun the 3-year build → train → queries → export → stream, then reload Atlas and redeploy Cloud Run.

## 24. 3-year build rerun with the new rule [Dataproc job 57a04671, 04:41–05:01 UTC, 1,177 s] ✅
- raw 843,752,700 (unchanged); **clean 842,934,781** (previous run 842,405,157, **+529,624**).
- New category kept_no_dropoff_time: yellow **529,619**, fhvhv 5.
- Yellow bad_duration: 639,077 → **109,363**.
- Hard checks all pass:
  - kept + kept_no_dropoff_time = clean
  - Σ pickups = clean = 842,934,781
  - zone_hour 13,835,904 = grid
- Yellow pickups by year: 2023 37,877,558 / 2024 40,988,522 / **2025 48,585,055** (+18.5% vs 2024).
- New Dec 2025 baselines: yellow mean 21.94 (previously 21.66), last hour 5.64; HVFHV unchanged.

## 25. Part 2 chain stopped after queries (2026-11-28)
- Training (job 65440fee, 05:10–06:04) and queries (job b59337fc) both succeeded on the cluster.
- But the step that copies query results to `queries/results/` failed: `gcloud storage ls` also listed a placeholder object for the parent "folder" `summaries/queries/` (a side effect of the GCS connector's directory repair), the loop tried `cat .../queries/part-*.csv`, it failed, and because of `set -e` the export/stream/delete steps after it did not run.
- Fix: `dataproc.sh queries` now only copies folders matching `/qN_*/`.

## 26. Part 2 finished (training, queries, export, streaming) and the cluster was deleted
- Training (job 65440fee, 54 min) with the corrected data. **Results almost unchanged** (the 1.6% of 2025 yellow trips added back has little effect on the model):

| 2025 test MAE | HVFHV before → now | Yellow before → now |
|---|---|---|
| GBT | 13.22 → 13.22 | 3.92 → 3.95 |
| GBT without weather | 13.19 → 13.15 | 3.91 → 3.94 |
| last hour | 20.57 → 20.57 | 5.69 → 5.74 |
| last week | 18.20 → 18.20 | 5.30 → 5.34 |

  - Yellow mean 20.86 → 21.09 (the recovered trips).
  - Hotspot precision/recall: yellow 53% / 11%, HVFHV 49% / 18%.
  - Conclusions unchanged: the model beats the best baseline by about 26–27%; weather barely helps; holidays are where the weekly baseline breaks down.
- Queries: Q1's yellow numbers changed: Manhattan core **+13.5%** (previously +12.1%), rest of NYC **+52.0%** (previously +51.3%). HVFHV unchanged (−3.9% / +4.3%).
- Export: zone_daily 576,496, forecasts_daily 191,990, hotspots 274,983. Downloaded with no errors.
- Streaming: 7 forecasts again (target 17:00, 19:00–00:00), 526 zones each, 10–17 hotspots; secret cleaned up.
- The cluster was deleted automatically at the end (`Listed 0 items`).
- `app/static/` updated with the new model_report.json and 7 query CSVs, ready for the redeploy.
- `load_mongo.py reset` now drops only zone_daily / forecasts_daily / hotspots by default, keeping zones (+ Atlas Search index) and the streaming live_* collections; `--all` drops everything.

## 27. Atlas reload + Cloud Run redeploy (with the corrected data) ✅
- reset (dropped only zone_daily / forecasts_daily / hotspots) → load: zone_daily 191,990 (480 s), forecasts_daily 48,392 (115 s), hotspots 94,209 (217 s).
- **Cross-check: 191,990 zone-days, 0 mismatches**, spark_sum = mongo_sum = 292,150,488 (previously 291,622,271; +528,217 trips recovered in 2025).
- Cloud Run: revision nyc-demand-dashboard-00002-dmc serving 100% of traffic, health check HTTP 200. Secret at version 3 (each deploy writes a new version with the same content).
- **The whole pipeline now runs end to end on the corrected data**: raw → silver → gold → model → queries → Atlas → live streaming → Cloud Run dashboard.

## 28. ⚠️ Correction: "how much better than the best baseline"
- Sections 13 and 26 said "the model is about 26–27% better than the best baseline" — **wrong**. "Same hour last week" was taken as the best baseline, but among the 4 naive baselines in the test the strongest is **the 4-week same-hour mean** (HVFHV 15.58, yellow 4.70).
- Correct wording (2025 test, MAE):
  - vs the strongest naive baseline (4-week same-hour mean): HVFHV 13.22 vs 15.58 = **15.1% lower**; yellow 3.95 vs 4.70 = **16.0% lower**
  - vs last hour (the best of the 3 Week 8 baselines in December): HVFHV −35.7%, yellow −31.2%
  - vs same hour last week: −27.4% / −26.0%
- From here on, FINDINGS / README / slides use the correct numbers above.

## 29. Drafted FINDINGS.md and README.md (in English, as course deliverables)
- `FINDINGS.md`: the opening question answered directly → forecast results (with the corrected "15–16% better than the strongest baseline"), whether the second data source helps, hotspots, market findings (congestion pricing, market share, airports, holidays), the Helix data-quality finding, scale evidence, limitations, future work.
- `README.md`: headline numbers, mermaid architecture diagram, the 3 platforms, data model table, repo layout, reproduce-from-scratch commands, query list, validation, cost and cleanup.
- Self-check: every number traced back to model_report.json / queries/results / run_report. Corrected 3 places in the drafts:
  - hourly gain range: 40–68% for 0–8h, 3–27% for 12–22h
  - HVFHV hotspot capture range: 13–47%
  - test count: 10
  - Also removed MCP from the platform list (not done yet), and changed the cost estimate to about $5.
- Not done: read-only MongoDB MCP from the proposal (optional).

## 30. Preparing the GitHub repo
- Security check (scanned the files that will be published): no Atlas connection strings with passwords, no Atlas hostname, no API keys / private keys / GitHub tokens; no file over 2 MB; `.env`, `data/`, `.venv` all ignored.
- Added a standalone `Final Project/.gitignore` (data/, .env, .venv, caches) to protect people who clone the repo.
- Approach: commit in the course repo → `git subtree split --prefix="Final Project"` to split out just this folder (with its history) → push to the new public repo `Minainsd/nyc-demand-intelligence`.
- Commit identity: the course repo had no git user configured; commits showed `mina@MinadeMacBook-Air-2.local`. Recommended setting the repo-local identity to the GitHub noreply address, so the school email is not exposed and commits link to the account.

## 31. Public GitHub repo is live ✅
- **https://github.com/Minainsd/nyc-demand-intelligence** (public; anonymous visitors get HTTP 200)
- Steps:
  1. Set the course repo's git identity to `Minainsd <118333983+Minainsd@users.noreply.github.com>`.
  2. Commit 1585121 (56 files).
  3. `gh repo create --public`.
  4. `git subtree split --prefix="Final Project" -b nyc-export`, then push to `main`.
- Problem: the first push failed with `HTTP 400 RPC failed` (default HTTPS upload buffer too small). Fix: `git -c http.postBuffer=524288000 -c 'credential.helper=!gh auth git-credential' push …`.
- Checked after the push: 79 files in the repo; no .env / data / .venv / caches; README is recognized; history is 2 commits (Week 8 + final).
- How to update later: commit in the course repo → `git subtree split --prefix="Final Project" -b nyc-export` (delete the old branch first, or use a new branch name) → push with the same command.

## 32. Final deck + recording script
- `slides/build_final_deck.js` → `slides/Final_NYC_Demand_ZifeiQu.pptx` (16 slides, same theme as Week 8). Every number is read from model_report.json / run_report_3yr_v2.json / queries/results / benchmark.json, nothing typed by hand.
- Order follows what the professor asked for:
  1. title
  2. problem
  3. approach
  4. data sources
  5. architecture
  6. layers
  7. big data
  8. validation + Helix bug
  9. model
  10. results
  11. where it helps / weather / holidays
  12. hotspots
  13. market findings
  14. conclusions
  15. live demo
  16. repo + Claude controls
- validate.py passed. Rendered with LibreOffice and checked page by page. Fixed:
  - 5 titles that wrapped to two lines
  - crossing arrows in the architecture diagram
  - a note overlapping a label on the data sources slide
  - rotated x-axis labels on the results chart
  - the negative bar label on the market chart
  - the 3-year runtime unified to the latest run, 1,177 s (app/static/benchmark.json updated too; the dashboard needs a redeploy to show it)
- `slides/final_recording_script.md`: about 12 minutes, timed per slide, demo steps (including the Times Sq 12-31 example) and repo walkthrough steps.

## 33. EDA notebook with DuckDB (local) ✅
- New file: `notebooks/eda_duckdb.ipynb` (31 cells), run with `jupyter nbconvert --execute --inplace`, about 30 s. **Local DuckDB 2.0.1 on the Mac, not Hadoop/Dataproc.** It reads:
  - the TLC footers over HTTPS (cached in `data/out/eda/`);
  - 3 local sample months;
  - the 3-year gold table pulled down from GCS (`data/out/dataproc/zone_hour_demand_3yr/`).
- Writes `figures/eda1`–`eda7`.
- **"Ask it twice" (DuckDB vs Spark/Dataproc), all equal:**
  - raw rows 843,752,700;
  - clean counts fhvhv 2024-01 19,662,979 / yellow 2024-01 2,950,120 / yellow 2025-06 4,310,750, diff 0;
  - gold rows 13,835,904 = 2×263×26,304, Σpickups 842,934,781.
- Main findings:
  - **Nulls:** 0 in the six pipeline columns. Yellow `passenger_count` (and 4 others) null on the same 13.27% of rows, rising from 2.3% to 22–28% in 2025. HVFHV `originating_base_num` 27%, `on_scene_datetime` 19% (0% from 2025-04).
  - **Schema drift:** INT32/INT64 zone ids; `Airport_fee`/`airport_fee`; DOUBLE/INT64 `passenger_count`; `cbd_congestion_fee` from 2025.
  - **Helix vendor 7:** 100% of its trips have dropoff = pickup.
  - **Yellow zone-hours:** 51.9% zero, 81.2% under 10. 50% of pickups come from 15 zones (HVFHV: 57 zones, 4.4% zero).
- The last cell has the "findings → design" table: read_month casts, the reject rules, `kept_no_dropoff_time`, the zero-filled grid, `MIN_HOTSPOT_PICKUPS=10`, the weekly lags, and per-service hotspot thresholds.
- Problems hit and fixed:
  - **36 of the 72 footers have no null stats** → resumable per-month column scan.
  - **CDN 403 rate limit** → retry 60 s, sleep 2 s.
  - **nbconvert 1800 s timeout** → `timeout=-1`.
  - **macOS "Too many open files"** → load the scan once into a table.
  - **DuckDB 2.0 `ResourceInUseException`** (`execute().fetchone()` leaves a result open; the error shows up at the *next* query) → `con.sql(...).fetchall()`.
- The notebook is generated by `make_eda_nb.py` (currently in the Claude scratchpad, not in the repo).

## 34. EDA slides, README, recording script ✅
- **Deck:** `slides/build_final_deck.js` → 19 slides; the new "EDA" section is slides 5–7, after Data sources.
  - Slide 5: missing values (eda2) + 843,752,700 = Spark / 0 nulls in the pipeline columns / 4 schema changes.
  - Slide 6: outliers (eda3) + extreme values + reject rules (yellow 0.6%, HVFHV 0.01%; DuckDB = Spark diff 0).
  - Slide 7: zone-hour distribution (eda5) + weekly heatmap (eda7) + "finding → design" table + 15 / 57 zones.
- **Other deck changes:** section numbers after EDA shifted +1; the repo page gained a `notebooks/` row.
- **Checks:** validate.py passed; rendered with LibreOffice and checked page by page (filled the empty area on slide 7).
- **Build:** pptxgenjs is not in the project. Install it in a temporary directory (`npm install pptxgenjs`), then run with NODE_PATH pointing there. Node 26 needs `Module._initPaths()` before NODE_PATH takes effect.
- **README additions:**
  - "Who it is for and what a good answer changes";
  - a tools table with **why each tool** (including DuckDB);
  - an EDA section (cross-checks + finding → design);
  - notebooks/ in the repo layout;
  - duckdb/matplotlib/nbconvert/ipykernel in the requirements, plus the steps to pull the gold table and run the notebook;
  - data sources and licenses (TLC public data, Open-Meteo CC BY 4.0 + ERA5, aggregates only in Atlas).
- **Recording script:** rewritten as 19 segments, about 10:45, adding 3 EDA segments; shortened architecture/layers/big data/validation/demo/repo.

## 35. Final deck redesigned: 19 → 11 slides ✅
- **Goal:** a 10-minute talk with a cleaner look. The 19-slide version is still in git (commit 685d26d).
- **Structure:**
  1. title
  2. problem
  3. data sources
  4. EDA: raw data quality
  5. EDA → design
  6. architecture
  7. scale & correctness
  8. model
  9. results (hour-of-day gains + hotspots + weather/holidays)
  10. market queries (q1, q7)
  11. conclusions (with the dashboard / repo links)
- **Design changes:**
  - Removed the rounded cards and the numbered circle badges.
  - Each slide now has: a small kicker above the title, a title that states the slide's message, and thin rules with small uppercase labels marking each block.
  - Dark navy title and conclusion slides, white content slides; blue = HVFHV, orange = yellow, kept consistent across the deck.
  - Architecture diagram redrawn with square boxes and no crossing arrows, plus a "Why each tool" row.
  - Benchmark and check tables use bottom hairlines only.
- **Figures:**
  - EDA figures in `slides/assets/` have their embedded titles cropped off (the slide title does that job): eda2, eda7.
  - All other charts are native PowerPoint charts, with numbers read from the JSON/CSV outputs.
- **Speaker notes on every slide.** `slides/final_recording_script.md` rewritten:
  - slides 7:55 + demo/repo 1:30 = 9:25;
  - 817 spoken words before the demo, about 100 words a minute.
- **Checks:** validate.py passed; rendered with LibreOffice and checked page by page. Fixed the duplicated numbering on slide 2, arrows crossing on slide 6, titles wrapping on slides 7 and 10, and the recall format "11–18%".
- **README:** repo layout gained a `slides/` row.

## 36. Rubric gaps closed on slides 4 and 10 (2026-12-07) ✅
- A requirements check against the final brief found two items that were only spoken, not shown:
  - EDA "outliers": slide 4 now has a fifth stat, 312,722 mi (longest trip; also a $325,478 fare and negative durations, each with a reject rule). Numbers from `notebooks/eda_duckdb.ipynb`.
  - Queries "complex": slide 10 now shows a 7-line excerpt of `queries/q6_holiday_effect.sql` (self-join with `datediff IN (-14, -7, 7, 14)`), and the source line says all 7 queries run on the gold table in < 20 s each (Dataproc job b59337fc, `data/out/dataproc/queries.log`: 3.5–17.4 s).
- Speaker notes and `slides/final_recording_script.md` updated to match. validate.py passed; slides 4 and 10 render-checked (the "4 schema changes" stat wrapped, so it became "4 changes").
- Detailed ~10-minute script with demo steps written to a Word file on the Desktop (not in the repo).
