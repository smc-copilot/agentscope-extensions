# 旁路部署 Extension → 192.168.99.69（不改现网 AgentScope）

**目标：** 在测试机旁路起一套 Extension **0.7.0**，只读调用现网 AgentScope，做冒烟联调。  
**禁止：** 改 nginx / `agentscope-*` 容器 / 现网数据卷 / Octop `8092` / 重启现网服务。

探测基线（2026-12-13）：

| 项 | 值 |
| --- | --- |
| AgentScope API | host 网络 `http://127.0.0.1:18080`（可用 `X-User-ID`） |
| 公网 Gateway | `https://192.168.99.69:18081`（nginx Basic） |
| Basic 密码文件 | `/data/agentscope/gateway/initial-admin-password`（用户 `admin`） |
| 占用端口 | `8080`=opensandbox；`18080`/`18081`=AgentScope |
| 推荐 Extension 端口 | **`18090`**（当前空闲） |
| 可选 Redis（旁路） | **`6380`**（勿用现网 `agentscope-redis`） |

---

## 0. 前置（本机操作员）

```bash
# SSH
ssh smc@192.168.99.69

# 只读确认现网仍在、勿 stop
docker ps --format '{{.Names}} {{.Status}}' | grep agentscope

# 读取网关密码到环境变量（勿 echo 进日志/脚本入库）
export ASEXT_GW_PASS="$(sudo cat /data/agentscope/gateway/initial-admin-password | tr -d '\r\n')"
export ASEXT_GW_USER=admin

# 冒烟：Gateway schema（应 200）
curl -sk -u "${ASEXT_GW_USER}:${ASEXT_GW_PASS}" \
  -H 'Accept: application/json' \
  -o /dev/null -w '%{http_code}\n' \
  https://192.168.99.69:18081/agent/schema/v2
```

工作目录建议（独立，勿进现网数据树）：

```bash
export ASEXT_HOME=/home/smc/workspace/asext-side
mkdir -p "$ASEXT_HOME"/{src,data,logs}
```

---

## 1. 拉取代码（旁路目录）

```bash
cd "$ASEXT_HOME"
# 任选其一：
# git clone https://github.com/smc-copilot/agentscope-extensions.git src
# 或从已有镜像/打包 scp 到 src/
cd "$ASEXT_HOME/src"
git fetch origin && git checkout main && git pull --ff-only
git rev-parse --short HEAD   # 期望含 63c57b4 或更新的 0.7.0+
```

---

## 2. 环境变量（写入旁路 env 文件，勿提交 git）

```bash
cat > "$ASEXT_HOME/asext.env" <<'EOF'
ASEXT_ENV=development
ASEXT_AUTH_MODE=mock
ASEXT_SQLITE_PATH=/data/experts.db
ASEXT_CORS_ORIGINS=["*"]
ASEXT_EXTENSION_BASE_URL=http://192.168.99.69:18090

# --- 模式 A：直连本机 AgentScope API（推荐首轮冒烟）---
ASEXT_AGENTSCOPE_BASE_URL=http://127.0.0.1:18080
ASEXT_AGENTSCOPE_IDENTITY_MODE=forward_subject
ASEXT_AGENTSCOPE_TLS_VERIFY=false
ASEXT_AGENTSCOPE_TIMEOUT_SECONDS=60
ASEXT_NATIVE_UI_BASE_URL=https://192.168.99.69:18081

# 可选旁路 Redis（未起则 epoch 仅本地）
# ASEXT_REDIS_URL=redis://127.0.0.1:6380/0
EOF
chmod 600 "$ASEXT_HOME/asext.env"
```

### 模式 B（经 nginx Gateway，更接近真实）

在 `asext.env` 中改为：

```bash
ASEXT_AGENTSCOPE_BASE_URL=https://192.168.99.69:18081
ASEXT_AGENTSCOPE_IDENTITY_MODE=gateway_service_account
ASEXT_AGENTSCOPE_BASIC_USER=admin
# 密码运行时注入，不要写进文件：
# ASEXT_AGENTSCOPE_BASIC_PASSWORD 由 docker -e 传入
ASEXT_AGENTSCOPE_ORIGIN=https://192.168.99.69:18081
ASEXT_AGENTSCOPE_TLS_VERIFY=false
```

---

## 3. 启动（Docker 旁路，host 网络以便访问 18080）

```bash
# 可选旁路 Redis（独立容器名，勿占用现网）
docker rm -f asext-side-redis 2>/dev/null || true
docker run -d --name asext-side-redis --restart=no \
  --network host \
  redis:7.4.1-alpine \
  redis-server --port 6380 --save '' --appendonly no

# Extension API（镜像内 pip 安装，数据卷独立）
docker rm -f asext-side-api 2>/dev/null || true
docker run -d --name asext-side-api --restart=no \
  --network host \
  --env-file "$ASEXT_HOME/asext.env" \
  -e ASEXT_REDIS_URL=redis://127.0.0.1:6380/0 \
  -e ASEXT_AGENTSCOPE_BASIC_PASSWORD="${ASEXT_GW_PASS}" \
  -v "$ASEXT_HOME/src:/app" \
  -v "$ASEXT_HOME/data:/data" \
  -w /app \
  python:3.12-slim \
  bash -lc 'pip install -q -e ".[dev,enterprise]" && \
    python -m uvicorn agentscope_extensions.api.app:create_app --factory \
      --host 0.0.0.0 --port 18090'
```

> 若坚持用模式 A（`forward_subject`），可省略 `ASEXT_AGENTSCOPE_BASIC_PASSWORD`。  
> host 网络下 Extension 监听 **18090**，不与 8080/18080/18081 冲突。

等 30～90s 装依赖后继续。

---

## 4. 健康检查

```bash
# 进程
docker ps --filter name=asext-side --format '{{.Names}} {{.Status}}'
docker logs --tail 80 asext-side-api

# Extension OpenAPI / 健康类端点
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:18090/docs
curl -s http://127.0.0.1:18090/api/v1/auth/identity-contract | head -c 400; echo

# Mock 取 token 并查 me（ASEXT_AUTH_MODE=mock）
TOKEN=$(curl -s -X POST http://127.0.0.1:18090/api/v1/auth/mock-token \
  -H 'Content-Type: application/json' \
  -d '{"subject":"side-admin","roles":["platform_admin"],"name":"SideAdmin","actor_context":"admin"}' \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')

curl -s http://127.0.0.1:18090/api/v1/auth/me \
  -H "Authorization: Bearer $TOKEN" | head -c 400; echo

# 经 Extension 触达 AgentScope（创建 Expert 会调原生 create agent）
# 失败时看 asext-side-api 日志；不要去重启 agentscope-api
```

最小调用冒烟（需模型可用时才有完整 chat 结果）：

```bash
# 1) admin 创建专家（actor_context=admin）
# 2) 给 runtime 员工 grant expert:invoke
# 3) runtime token 调 POST /api/v1/invocations
# 详见 scripts/runtime_invocation_client.py（把 BASE_URL 指到 :18090）
```

局域网访问：`http://192.168.99.69:18090/docs`（若防火墙仅内网 ACL，与 18081 同策略即可）。

---

## 5. 回滚 / 清理（只删旁路资源）

```bash
docker rm -f asext-side-api asext-side-redis 2>/dev/null || true
# 可选保留数据以便复测：
# rm -rf "$ASEXT_HOME/data" "$ASEXT_HOME/logs"
# 全清旁路目录（慎用）：
# rm -rf "$ASEXT_HOME"

# 确认现网未动
docker ps --format '{{.Names}} {{.Status}}' | grep -E 'agentscope-|agentos-'
```

**不要** `docker stop agentscope-*` / `nginx -s reload` / 改 `/data/agentscope`。

---

## 6. 联调边界（本轮预期）

| 可验证 | 暂不宣称通过 |
| --- | --- |
| Extension 进程、mock 登录、identity-contract | 真实 Casdoor / 多员工 |
| 经 API 或 Gateway 的 Expert CRUD | 正式 G-02 验收 |
| invoke 链路（有模型时） | WeKnora / 真实 MCP / 四 Skill |
| 旁路 Redis epoch（可选） | runsc 物理隔离 |

---

## 7. 密码与凭据纪律

- 密码只从 `/data/agentscope/gateway/initial-admin-password` 读取或注入环境变量。
- **禁止**写入仓库、PR、交付包、compose 明文、聊天记录二次粘贴到 git。
- 本文件不保存明文密码。
