# Faultline — Kubernetes 異常注入與 AI 調查平台

Faultline 是一個可部署到 Kubernetes 的 incident lab。使用者可以從前端注入 OOM 異常，再用自然語言要求 LangGraph agent 查詢 Loki、Prometheus 與 Kubernetes API，最後取得附帶證據的調查報告。

> **安全界線**：故障注入只應部署於隔離的 `fault-lab` namespace。`payment_api` 預設不允許故障注入；Kubernetes lab manifest 才會明確設定 `FAULT_INJECTION_ENABLED=true`。

## 服務與資料流

```mermaid
flowchart LR
  UI[fault_forestage<br/>Next.js] -->|POST OOM| IA[incident_api<br/>FastAPI]
  IA -->|202 background fault| PA[payment_api<br/>.NET 8]
  PA -->|memory > 128Mi| K8S[Kubernetes<br/>OOMKilled + restart]
  UI -->|natural language| FA[fault_agent<br/>LangGraph]
  FA --> L[Loki]
  FA --> P[Prometheus]
  FA --> K8S
  FA -->|evidence + verdict| UI
```

| 目錄 | 技術 | 用途 |
|---|---|---|
| `fault_agent` | Python, FastAPI, LangGraph | 由 LLM 逐步選擇工具並自行產生 LogQL／PromQL，最後彙整證據 |
| `incident_api` | Python, FastAPI | 列出實驗類型、建立事件、呼叫目標服務 |
| `payment_api` | C# / .NET 8 | Demo payment API 與受控 OOM 背景工作 |
| `fault_forestage` | React 19, Next.js 15 | 異常注入、自然語言調查與證據 UI |
| `deploy/k8s` | Kustomize | Namespace、RBAC、Deployments、Services、Ingress |

## 本機啟動

本機模式可以驗證 UI 與 API；若沒有 Loki、Prometheus 或 kubeconfig，agent 會把該 tool 標示為 `unavailable`，仍回傳保守的 fallback 分析。

```bash
docker compose up --build
```

若要直接啟動 Python fault agent，請從 monorepo 根目錄使用 package module path：

```bash
./scripts/setup-fault-agent.ps1
.venv/Scripts/python -m uvicorn fault_agent.main:app --host 0.0.0.0 --port 8080
```

VS Code workspace 已設定使用根目錄的 `.venv`。完成 setup 後，重新載入視窗或執行
`Python: Select Interpreter` 並選擇 `.venv/Scripts/python.exe`，即可解析 FastAPI、
LangChain Core、LangGraph 等 imports。

若 IDE 是直接開啟 `fault_agent/` 子目錄，請選擇 `../.venv/Scripts/python.exe`；
該子目錄也包含獨立的 `.vscode/settings.json` 與 `pyrightconfig.json`。

開啟 `http://localhost:3000`。預設 `FAULT_INJECTION_ENABLED=false`，所以本機誤按 OOM 不會消耗主機記憶體。若確定在隔離的、設有 container memory limit 的環境測試，再明確開啟此設定。

## GitHub Actions、GHCR 與 Argo CD

將本專案目錄（包含 `.github/` 和 `deploy/`）作為 GitHub repo 的根目錄，預設分支使用 `main`。

- 對 `main` 開 PR 時，Actions 會跑 Python 測試、渲染 Kubernetes manifests，並建置四個容器 image。
- 推送到 `main` 後，同樣的檢查通過才會將四個 `linux/amd64` image 推到 `ghcr.io/<owner>/<repo>-<service>:sha-<commit>`。四個 image 都成功上傳後，Actions 會建立或更新 `gitops` 分支的 `deploy/k8s`，把部署版本固定為 image digest。
- Argo CD 監看 `gitops` 分支並自動同步。日後要調整 Loki、Prometheus 或 Ingress，修改 `main` 上的 `deploy/k8s`。CI 使用內建的 `GITHUB_TOKEN` 推送 GHCR 和更新 `gitops` 分支，GitHub 的分支規則需允許 Actions 寫入 `gitops`。

### 首次部署

1. 安裝好 Argo CD 後，等第一輪 GitHub Actions 成功並建立 `gitops` 分支。將 `deploy/argocd/application.yaml` 的 `spec.source.repoURL` 換成實際的 repository URL。若 repo 是 private，先在 Argo CD 設定 Git 讀取權限。
2. GHCR 套件首次發布時預設為 private。保留 Application 上的 `ghcr-pull` 設定，使用對四個套件有讀取權限、具備 `read:packages` 的 classic PAT 建立 Kubernetes Secret：

   ```bash
   kubectl apply -f deploy/k8s/namespace.yaml
   kubectl -n fault-lab create secret docker-registry ghcr-pull \
     --docker-server=ghcr.io --docker-username="$GHCR_USER" \
     --docker-password="$GHCR_READ_TOKEN"
   ```

   如果四個 GHCR 套件都設為 public，可移除 Application 裡的 `spec.source.kustomize` 區塊並省略這個 Secret。若要啟用 LLM，可另外依下方手動部署步驟建立 `fault-agent-secrets`。
3. 建立 Argo CD Application，並觀察 Pod 啟動。如果 Argo CD 安裝在其他 namespace，先調整 Application 的 `metadata.namespace`。

   ```bash
   kubectl apply -f deploy/argocd/application.yaml
   kubectl -n argocd get application faultline
   kubectl -n fault-lab get pods -w
   ```

要回到上一版時，可在 `gitops` 分支 revert 對應的部署 commit，Argo CD 會依照還原後的 digest 同步。

## 手動部署到 Kubernetes

1. 建立四個 image，推送到你的 registry，並在 `deploy/k8s/kustomization.yaml` 修改 image 名稱或 tag。
2. 若要啟用 LLM，從範例建立 Secret（不要提交真正的 key）：

   ```bash
   kubectl apply -f deploy/k8s/namespace.yaml
   kubectl -n fault-lab create secret generic fault-agent-secrets --from-literal=OPENAI_API_KEY="$OPENAI_API_KEY"
   ```

3. 修改 `deploy/k8s/config.yaml` 內的 Loki、Prometheus service URL，然後部署：

   ```bash
   kubectl apply -k deploy/k8s
   kubectl -n fault-lab get pods -w
   ```

4. 若沒有 Ingress controller，可用 `kubectl -n fault-lab port-forward svc/fault-forestage 3000:80`。

## API 摘要

- `POST fault_agent/api/v1/investigations`：輸入 `query`, `namespace`, `pod`, `lookback_minutes`。
- `GET incident_api/api/v1/incidents/types`：取得可用實驗。
- `POST incident_api/api/v1/incidents/oom`：建立 OOM 事件並觸發 payment API。
- `POST payment_api/api/faults/oom`：受保護的底層 OOM 注入端點。

FastAPI 服務啟動後可從 `/docs` 查看 OpenAPI。第一版只開放 OOM；CPU、latency 與 error-rate 已在 UI/API 標示為後續項目。

## OOM 如何被查證

agent 的 LangGraph 採用逐步調查迴圈，而不是先執行寫死的故障查詢：

- 第一輪先以 Kubernetes tool 讀取中性的 pod status、container state 與 events。
- LLM 根據第一輪證據決定下一個診斷問題，並自行建立對應的 LogQL 或 PromQL。
- 每個 tool 結果會回到 LangGraph，讓 LLM 決定要縮小查詢、換一種訊號，或結束調查。
- 所有 model-generated query 都必須同時包含指定 namespace 與 pod，避免超出事件範圍。
- 達到證據充分或 tool-call 上限後，另一個 structured-output 階段才產生最終報告。

沒有 `OPENAI_API_KEY` 時只收集中性的 Kubernetes 狀態、未過濾 log 與 pod phase metric，並明確標示無法執行自適應調查；不會預設是 OOM、CPU 或其他故障類型。工具失敗不會讓整次 API 失敗，而會降低 confidence 並顯示於證據鏈。
