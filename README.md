# 企知 · 企业内部知识与服务 AI 助手

面向中型企业的员工服务台原型。使用 **Dify RAG + Python 业务后端 + SQLite + 原生 Web 前端**，将内部知识问答、基础故障排查和人工工单连接起来。

本项目以一家约 300 人、两地及远程办公的虚构软件公司为背景。全部制度和员工身份为模拟设定，适合产品设计、流程验证和求职展示，不代表已上线的企业系统。

## 功能

| 使用者 | 已实现能力 |
| --- | --- |
| 员工 | 智能咨询、历史会话、依据查看、回答反馈、工单预览确认、列表筛选、补充信息、确认解决与重新打开 |
| 服务专员 | 接单、沟通回复、请求补充、提交处理结果、查看操作记录 |
| 管理员 | 实际服务数据、咨询任务状态、知识原文、Dify 工作流入口 |

AI 工作流包含问题补全、原生知识检索、来源整理、依据回答、基础 VPN 排障和确定性工单操作分支，共 12 个节点。知识库包含 IT、人事、费用、行政等 8 份模拟资料。

## 架构

```mermaid
flowchart LR
    UI[员工 / 专员 / 管理员工作台] --> API[Python 业务后端]
    API --> DB[(SQLite)]
    API --> Dify[Dify Chatflow 服务 API]
    Dify --> KB[模拟知识库]
    Dify --> Ticket[带令牌认证的工单接口]
    Ticket --> DB
```

业务后端负责身份、访问检查、状态迁移、持久化和真实操作回执；Dify 负责检索、模型调用和对话编排。模型生成的“成功”不代替业务系统结果。

## 快速开始

需要 Docker Compose、已部署的 Dify，以及模型供应商配置。已验证的原开发环境为 Dify 1.14.1；其他版本需要验证 DSL、插件和节点兼容性。

```bash
python3 setup_local.py
python3 build.py
```

随后按 [部署说明](docs/DEPLOYMENT.md) 完成：

1. 将 `knowledge/` 资料导入 Dify 知识库。
2. 导入 `workflows/employee-service.yml`，绑定自己的知识库与模型供应商。
3. 配置工单服务地址与内部令牌，发布应用并取得应用 API 密钥。
4. 将密钥写入 `.secrets/dify_api_key`，确认 `.env` 中的 Dify 网络和接口地址。
5. 启动本地工作台：

```bash
docker compose up -d --build
```

打开 **http://localhost:8766/**。所有身份均为可自由切换的演示账号，**不是企业 SSO 或生产认证**；不要直接暴露到公网。

| 演示身份 | 编号 | 用途 |
| --- | --- | --- |
| 林晓 | E001 | 员工咨询及申请 |
| 陈远 | S001 | 统一服务队列处理 |
| 周宁 | A001 | 管理概览 |

## 一条可演示的完整流程

员工询问“VPN 无法连接” → 查看基础排障指引 → 在工作台填写人工申请 → 预览确认 → 专员接单、补充信息、提交处理结果 → 员工确认解决；仍有问题可以重新打开。

也可通过 Dify 对话发送 `转人工：具体问题` 生成待确认草稿，再发送 `确认提交` 创建工单；`查询工单` 查看当前模拟员工的记录。

## 目录

```text
web/                    工作台前端
knowledge/              8 份虚构企业资料
workflows/              脱敏 Dify DSL
workbench_server.py     工作台 API、会话、Dify 连接与工单处理
 ticket_server.py       内部工单接口与服务入口
build.py                DSL 生成器
workflow_helpers.py     项目内独立 DSL 构建工具
compose.yaml            本地 Docker 部署
setup_local.py          本地配置初始化，不输出令牌
manage.py / remote.py   可选 Dify 容器内部辅助工具
connect_dify.py          可选本机应用发布与接口接入工具
scripts/                仓库边界检查
```

## 验证

```bash
python3 -m compileall -q .
node --check web/app.js
python3 test_tickets.py
python3 build.py
python3 scripts/check_repository.py
```

运行中的演示环境可执行：

```bash
python3 test_workbench_live.py
```

联调会创建带“联调测试”标记的模拟工单，并调用一次 Dify 的“查询工单”分支。原本地环境曾通过 19 项接口检查，以及浏览器中的申请、接单、结果提交和员工确认流程；这些记录不代表正式模型准确率或性能验收。GitHub CI 只运行不需要密钥的离线检查。

## 范围与限制

- 演示员工固定为 E001，专员使用统一队列；尚未实现生产级组织权限、多租户和 SSO。
- 知识原文在工作台可读；知识编辑、重新索引和发布继续在 Dify 完成。
- 不执行正式请假、付款、报销审批或账号权限修改。
- 当前 DSL 预设 `glm-4.7-flash`，可自行配置其他模型；模型繁忙和延迟需要实际验证。
- 不宣称已达到 PRD 中的正确率、P95 性能或企业降本目标。

## 凭据与数据

仓库不包含 API 密钥、内部令牌、本地数据库、会话记录、部署 ID 或评测输出。`.gitignore` 与 `.dockerignore` 均排除这些内容，DSL 使用占位知识库 ID 和空令牌。详见 [凭据与数据说明](docs/SECURITY.md)。

Dify 是独立的第三方依赖，不随本仓库分发；使用时遵循其许可与模型供应商条款。
