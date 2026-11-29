# 海洋环境监测数据分析系统

海洋学家、监测工程师和数据分析师共同管理海洋监测站点，记录水质与生物多样性数据，分析生态环境变化趋势后按监测周期编制评估报告。

这是一个前后端分离的管理平台：前端 Vue 3 + Vite + TypeScript，后端 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/views/EvidenceWorkbench.vue  取证工作台（站点核对单与证据受理）
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/routers/evidence.py  取证工作台接口（/api/evidence/*）
│   ├── app/services/evidence.py 核对单、旧站名归并、证据受理领域逻辑
│   ├── app/services/<key>.py     每个模块独立领域逻辑
│   ├── app/services/base.py      共享服务骨架
│   └── app/store.py              内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 站点登记 | `station_register` | 监测站点 | 站点编号、站点名称、所属海域 |
| 水质监测 | `water_quality` | 水质数据 | 监测站点、水温读数、盐度读数 |
| 浮游生物调查 | `plankton_survey` | 浮游生物记录 | 调查站点、网具型号、采样深度 |
| 底栖生物调查 | `benthos_survey` | 底栖生物记录 | 调查站点、底质类型、采样工具 |
| 沉积物分析 | `sediment_analysis` | 沉积物样品 | 采样站点、采样深度、粒度组成 |
| 营养盐监测 | `nutrient_monitor` | 营养盐数据 | 监测站点、硝酸盐浓度、磷酸盐浓度 |
| 赤潮预警 | `red_tide_alert` | 赤潮记录 | 发生海域、优势藻种、藻密度 |
| 海气观测 | `meteorological_obs` | 气象数据 | 观测站点、风速读数、风向数据 |
| 海流测量 | `current_measure` | 海流数据 | 测量站点、流速数据、流向数据 |
| 生物多样性评估 | `biodiversity_index` | 评估记录 | 评估区域、Shannon指数、Simpson指数 |
| 污染源排查 | `pollution_source` | 排查记录 | 排查区域、污染类型、疑似来源 |
| 栖息地制图 | `habitat_map` | 栖息地图层 | 图层名称、覆盖海域、底质类型 |
| 设备部署 | `equipment_deploy` | 设备记录 | 设备编号、设备类型、部署站点 |
| 数据校准 | `data_calibration` | 校准记录 | 仪器编号、校准项目、标准值 |
| 调查航次 | `research_voyage` | 航次档案 | 航次编号、调查海域、起止日期 |
| 模型模拟 | `model_simulation` | 模拟记录 | 模拟主题、模型类型、输入参数 |
| 评价报告 | `assessment_report` | 报告档案 | 报告标题、监测周期、评价海域 |
| 协作单位 | `cooperation_unit` | 协作档案 | 单位名称、协作内容、协作周期 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 每个模块仍保留独立`backend/app/services/<模块>.py`，用于承载各模块业务逻辑。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 取证工作台

前端入口 `/evidence`，后端接口前缀 `/api/evidence`。它解决三件事：

1. **站点核对单**：按监测周期圈定参与核对的站点与样本。样本优先按`原站号`
   归属；只写旧简称、且该简称被多个站点共用的样本停在`待核对`，不会自动
   归到任何一站。工程师可在核对单上补录/更正原站号。
2. **旧站名与站号归并**：站点可登记曾用简称；更名只改当前站名，旧名转为曾用
   简称并写入站点沿革。已发布报告的 `assessment_report_evidence` 快照冻结当时
   选中的站号和样本，更名、改原站号都不回写旧报告。
3. **报告证据受理**：评价报告工作台的`提交报告`动作会先凭核对单核对所选样本。
   有未确认样本时保留草稿、报告不推进，并列出要补齐的站号；全部确认后才把
   样本计入报告依据。受理按`报告 + 核对单 + 核对单版本`做幂等，重复提交只落
   一份相同采样证据；`/api/evidence/reports/{id}/submission` 和核对单视图都能
   回查第一次提交是否受理及当时计入的站号。

关键接口：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET/POST | `/api/evidence/stations` | 站点目录 / 登记站点（可带曾用简称） |
| POST | `/api/evidence/stations/{id}/rename` | 更名，旧名转为曾用简称 |
| POST | `/api/evidence/stations/{id}/aliases` | 归并旧站名 |
| GET/POST | `/api/evidence/samples`、`/samples/{id}/original-code` | 水样目录 / 更正原站号 |
| GET/POST/PATCH | `/api/evidence/sheets[/{id}]` | 核对单查询与建立 |
| GET | `/api/evidence/reports/{id}` | 报告草稿、核对单与冻结证据 |
| GET | `/api/evidence/reports/{id}/submission?sheet_id=` | 回查受理尝试与第一次结果 |
| PUT | `/api/evidence/reports/{id}/draft/samples` | 保存草稿勾选样本 |
| POST | `/api/{module}/{id}/actions` | `提交报告` 会走证据受理，可带 `sheet_id`/`sample_ids` |
