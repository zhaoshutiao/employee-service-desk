# 本地部署与 Dify 接入

## 1 环境

- Docker Engine / Docker Desktop 与 Docker Compose。
- 已运行的 Dify。原环境为 1.14.1；导入前检查你使用版本的兼容性。
- Python 3.12 用于初始化、生成 DSL 和离线测试；工作台后端无第三方 Python 依赖。
- Node.js 仅用于前端语法检查，不是工作台运行依赖。

本仓库不包含 Dify 本身，也不会自动部署或替换已有 Dify。

## 2 初始化配置

```bash
python3 setup_local.py
python3 build.py
```

初始化创建 `.env`、随机内部工单令牌及空的 `.secrets/dify_api_key`；已有配置不会被覆盖，令牌不输出到终端。不要将这些文件添加到 Git。

## 3 创建 Dify 知识库与应用

1. 在 Dify 创建知识库，上传 `knowledge/` 全部 8 个文本文件，等待索引完成。原实现为经济型关键词检索，Top K 为 5，无重排；可作为复现基线。
2. 在工作室导入 `workflows/employee-service.yml`。文件采用 JSON 兼容 YAML 语法。
3. 重新绑定检索节点到自己的知识库；仓库中的全零 ID 是占位值，不能直接运行。
4. 两个模型节点默认 `glm-4.7-flash`，需安装并配置相应供应商。其他模型需自行选择和验证，不复制任何人的密钥。
5. 在“持久化模拟工单服务”HTTP 节点设置 `http://employee-service-desk:8765/v1/tickets`。若更改 Compose 服务名或网络，请同步调整。
6. 在 Dify 环境变量中，将 `TICKET_TOKEN` 设置为本地 `.env` 中生成的同一个值。该值仅用于内部服务认证。
7. 发布应用，在服务 API 页面创建应用专用密钥，将其写入本地 `.secrets/dify_api_key` 文件。不要放进浏览器前端或 DSL。

系统提示词、知识与工具接口共同定义行为；不能只依赖提示词处理权限。

## 4 网络设置

工作台和 Dify API 必须能通过 HTTP 相互访问。修改 `.env`：

```dotenv
DIFY_NETWORK=docker_default
DIFY_API_BASE=http://docker-api-1:5001/v1
DIFY_APP_URL=http://localhost/apps
WORKBENCH_PORT=8766
```

这些地址是原 Docker 部署的示例，不适用于所有环境。用 `docker network ls` 和 `docker ps` 查看实际网络及 API 容器名。`DIFY_API_BASE` 是从工作台容器内部访问的地址，不能填写仅在宿主机可用的 `localhost`。

Compose 使用现有的外部网络，不创建 Dify 网络。若 Dify 配有 SSRF 代理，确认其允许访问工单容器；不要为了接入直接关闭安全防护。

## 5 启动与停止

```bash
docker compose config --quiet
docker compose up -d --build
docker compose ps
```

访问 http://localhost:8766/ 。宿主机仅绑定回环地址。数据库位于 Docker 命名卷 `service_data`，普通重建或停止不会删除数据。

```bash
docker compose stop
docker compose start
docker compose logs --tail 50
```

不要执行 `docker compose down -v`，除非明确要删除演示数据。备份数据卷时按敏感运行数据管理，不上传到仓库。

## 6 验证

- 员工提交申请前必须预览确认。
- 专员可接单、请求补充并提交结果，不能替员工确认最终解决。
- 员工可确认解决或重新打开。
- Dify 发送“查询工单”应读取与页面相同的数据。
- 检查来源、失败提示及跨身份访问限制；模型质量另行评估。

```bash
python3 test_tickets.py
python3 test_workbench_live.py
```

联调仅在可丢弃的模拟环境执行，会创建测试工单，输出保存在被 Git 忽略的 `reports/`。

## 7 可选容器内部辅助脚本

`manage.py`、`remote.py`、`connect_dify.py` 使用 Dify 内部 Python 服务接口，仅为原自部署版本的辅助工具，不是稳定公开 API。需要本机 Docker 访问权限、单一 owner 工作区，以及匹配版本。默认容器名 `docker-api-1`，可用环境变量 `DIFY_API_CONTAINER` 覆盖。

普通复现优先使用上面的手动导入与服务 API 流程。辅助工具生成的 `deployment.json`、`.ticket-token`、`.dify-api-key` 不入库；它们与 Compose 的 `.env` / `.secrets` 是两种配置方式，不要混用。`connect_dify.py` 只识别预期名称与模型的自建应用，不适用于 Dify Cloud。

## 排查

| 现象 | 检查 |
| --- | --- |
| Docker 提示外部网络不存在 | 将 DIFY_NETWORK 改为已有 Dify 网络 |
| Dify 返回 401 | 检查后端密钥文件及应用发布状态 |
| 页面工单可用，咨询失败 | 检查 API 容器地址、模型凭据与供应商状态 |
| Dify 工单分支返回 401 | 两端 TICKET_TOKEN 是否一致 |
| 修改知识后答案不一致 | 确认索引完成、绑定的知识库及发布版本 |
| 端口被占用 | 修改 WORKBENCH_PORT；不要停止不属于本项目的服务 |
