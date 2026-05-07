# HeyFun Tools

HeyFun 内部效率工具平台，基于 FastAPI + React + Ant Design 构建。

## 背景

HeyFun 是一款游戏社交产品，运营过程中涉及大量道具素材（头像框、聊天气泡、麦位光圈、入场特效、座驾等）的配置与管理。这些素材的配置信息分散在飞书云文档中，资源文件存储批量检测资源是否已上传到 OSS，快速定位缺失项在 OSS 上。

在日常工作中，团队经常需要核对：文档中配置的资源文件是否已经上传到 OSS。以往只能手动逐个拼接 URL 在浏览器中验证，效率低且容易遗漏。

## 目标

- 自动读取飞书云文档中的道具配置表，提取资源文件名
- 
- 提供 Web 界面，团队成员通过浏览器即可使用，无需本地环境
- 支持 AI 智能解析，适配不同格式的文档
- 可扩展架构，后续可接入更多内部工具

## 项目结构

```
heyfun-tools/
├── backend/                        # 后端（Python FastAPI）
│   ├── main.py                     # API 入口与路由
│   ├── requirements.txt            # Python 依赖
│   ├── .env                        # 环境变量（飞书密钥，不提交 git）
│   └── tools/
│       ├── oss_checker.py          # OSS 资源可访问性检测
│       ├── feishu_reader.py        # 飞书云文档读取与规则解析
│       ├── llm_parser.py           # Qwen 大模型智能解析
│       ├── feishu_sheet_viewer.py  # 飞书电子表格查看
│       ├── test_feishu.py          # 飞书 API 连通测试
│       ├── test_llm.py             # 大模型 API 连通测试
│       └── debug_feishu_raw.py     # 飞书文档原始数据调试
├── frontend/                       # 前端（React + Vite）
│   ├── index.html
│   ├── package.json
│   ├── vite.config.js              # Vite 配置（含 API 代理）
│   ├── public/
│   │   └── logo.png                # HeyFun Logo
│   └── src/
│       ├── main.jsx                # React 入口
│       ├── App.jsx                 # 全局布局、路由、深色模式
│       └── pages/
│           ├── Home.jsx            # 首页
│           └── OssChecker.jsx      # OSS 资源检查页
└── .gitignore
```

## 技术栈

| 层级 | 技术 | 版本 |
|------|------|------|
| 后端框架 | FastAPI | 0.135+ |
| 前端框架 | React | 18.3 |
| UI 组件库 | Ant Design | 5.20 |
| 构建工具 | Vite | 5.4 |
| 异步 HTTP | aiohttp（后端）/ axios（前端） | - |
| AI 大模型 | Qwen 3.5-122B-A10B | - |
| 文档接口 | 飞书 Open API v3 | - |

## 环境要求

- Python 3.11+
- Node.js 18+
- npm 9+

## 配置

### backend/.env

```env
FEISHU_APP_ID=飞书应用 APP_ID
FEISHU_APP_SECRET=飞书应用 APP_SECRET
FEISHU_DOC_URL=默认文档地址（可选）
```

### 飞书应用权限

在飞书开放平台为应用开启：

- `wiki:wiki:readonly` — 知识库读取
- `docx:document:readonly` — 云文档读取

并在知识库设置中将应用添加为成员。

## 启动

终端 1 — 后端：

```bash
cd heyfun-tools/backend
pip install -r requirements.txt
python -m uvicorn main:app --reload --port 8000 --host 0.0.0.0
```

终端 2 — 前端：

```bash
cd heyfun-tools/frontend
npm install
npm run dev
```

访问 `http://localhost:3000`，局域网用户通过 `http://你的IP:3000` 访问。

## 功能

### OSS 资源检查

检查资源文件是否已上传到 `https://basic-album.heyfun.club/gl_ba/`。

输入方式：
- 飞书文档：填入文档地址，自动读取表格并提取指定字段
- Excel 上传：上传 .xlsx 文件按列名提取

页面配置项：
- 检查字段 — 逗号分隔，如 `prop_icon,prop_effect`，模糊匹配表头
- 数据行特征 — 识别数据行的关键词，默认 `v1_`
- AI 智能体 — 开启用 Qwen 解析（支持任意字段），关闭用规则解析（仅资源文件字段）

规则解析依赖 `prop_id` 作为表头标记，通过文件扩展名（.png/.zip）识别资源。非资源字段需开启 AI。

### 通用功能

- 深色 / 浅色模式切换
- 结果按分组标签归类，支持筛选
- 自然排序（数字按数值排）
- 飞书密钥从 .env 自动加载，页面无需手动填写

## API

### GET /api/tools

获取所有可用工具列表。

响应示例：
```json
[
  {
    "id": "oss-checker",
    "name": "OSS 资源检查",
    "description": "上传 Excel 或输入飞书文档地址，检查资源是否已上传到 OSS",
    "icon": "CloudUploadOutlined"
  }
]
```

### POST /api/tools/oss-checker

通过上传 Excel 文件检查 OSS 资源。

请求：`multipart/form-data`，字段 `file`（.xlsx/.xls）

响应示例：
```json
{
  "results": [
    {"field": "prop_icon", "filename": "avatar_frame_charm_1_10.png", "url": "https://...", "uploaded": true, "status_code": 200}
  ],
  "summary": {
    "prop_icon": {"total": 45, "uploaded": 45, "missing": 0},
    "prop_effect": {"total": 18, "uploaded": 18, "missing": 0}
  },
  "total_checked": 63
}
```

### POST /api/tools/oss-checker/feishu

通过飞书云文档检查 OSS 资源。

请求体：
```json
{
  "app_id": "飞书 APP_ID（页面自动从 .env 读取）",
  "app_secret": "飞书 APP_SECRET（页面自动从 .env 读取）",
  "doc_url": "飞书文档地址",
  "use_ai": false,
  "fields": ["prop_icon", "prop_effect"],
  "row_prefix": "v1_"
}
```

参数说明：
| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| app_id | string | 必填 | 飞书应用 ID |
| app_secret | string | 必填 | 飞书应用密钥 |
| doc_url | string | 必填 | 飞书文档 URL（支持 wiki/docx） |
| use_ai | bool | false | 是否启用 AI 解析 |
| fields | string[] | ["prop_icon","prop_effect"] | 要提取的字段名，模糊匹配表头 |
| row_prefix | string | "v1_" | 数据行特征关键词 |

响应格式同 Excel 检查接口，额外包含 `modules` 字段。

### POST /api/tools/feishu-sheet

读取飞书电子表格数据用于展示。

请求体：
```json
{
  "app_id": "飞书 APP_ID",
  "app_secret": "飞书 APP_SECRET",
  "doc_url": "飞书表格地址"
}
```

### GET /api/config/feishu

获取 .env 中的默认飞书配置，前端页面自动加载。

响应示例：
```json
{
  "app_id": "cli_xxx",
  "app_secret": "xxx",
  "doc_url": "https://xxx.feishu.cn/wiki/xxx"
}
```

### GET /api/debug/check-url

调试接口，测试单个 URL 是否可访问。

参数：`url`（query string）

响应示例：
```json
{
  "url": "https://basic-album.heyfun.club/gl_ba/avatar_frame_charm_1_10.png",
  "status": 200,
  "ok": true
}
```

### POST /api/debug/feishu-raw

调试接口，查看飞书文档的原始解析结果（block 类型分布、文本列表等）。

请求体同飞书文档检查接口。

## 扩展新工具

1. `backend/tools/` 新增模块
2. `backend/main.py` 注册路由，`list_tools` 添加工具信息
3. `frontend/src/pages/` 新增页面
4. `frontend/src/App.jsx` 添加路由和菜单项
