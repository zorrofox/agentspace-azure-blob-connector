# Agentspace 自定义连接器：用于 Azure Blob Storage

此连接器用于从 Azure Blob Storage 容器中获取数据，将其转换为 Google Agentspace Discovery Engine 的 `Document` 格式，并注入数据以供企业搜索使用。

它支持基于文本的文件（例如 `.txt`, `.md`, `.html`, `.json`）和 PDF 文件，并会根据配置文件，为所有注入的文档应用统一的访问控制列表（ACL）。

## 先决条件

- Python 3.8+
- 一个有效的 Azure 账户，并已创建存储账户和容器。
- 一个已启用 Discovery Engine API 的 Google Cloud 项目。
- 拥有访问 Azure（连接字符串）和 Google Cloud（应用默认凭据）的相应权限。

## 1. GCP 先决条件

在配置和运行连接器之前，您必须先准备好您的 Google Cloud 环境。

### 1.1. 创建 GCS 存储桶
连接器使用 Google Cloud Storage (GCS) 存储桶来暂存数据，然后再将其导入 Agentspace。这是一个必需的步骤。

请使用 `gcloud` 命令行工具创建一个存储桶。请注意，存储桶名称必须是全局唯一的。
```bash
# 将 'your-unique-bucket-name' 替换为您自己的、全局唯一的存储桶名称
gcloud storage buckets create gs://your-unique-bucket-name --project="your-gcp-project-id" --location="us-central1"
```
您需要在下一步中，将这个存储桶名称添加到 `config.yaml` 配置文件中。

### 1.2. 命名您的 Agentspace 数据存储
您不需要手动创建数据存储。连接器脚本 (`ingestor.py`) 会在第一次运行时，如果发现数据存储不存在，就会自动为您创建。您只需要在 `config.yaml` 文件中决定一个唯一的 `data_store_id` 即可。

### 1.3. 部署所需的 IAM 权限
当连接器被部署为 Cloud Run Job 时，它会使用一个服务账号 (Service Account) 来运行。这个服务账号需要被授权才能与其他 GCP 服务交互。请确保 Cloud Run 使用的服务账号拥有以下 IAM 角色：

-   `roles/discoveryengine.admin`: 用于创建和管理 Agentspace 数据存储。
-   `roles/storage.objectAdmin`: 用于向 GCS 存储桶写入暂存数据。
-   `roles/secretmanager.secretAccessor`: 用于访问存储在 Secret Manager 中的 Azure 连接字符串。

## 高级主题

### 文档 ID 的生成
为了确保唯一性并防止导入错误，文档 ID 并非直接使用原始的 blob 名称。连接器会使用 blob 完整名称（例如 `folder/document.pdf`）的 **MD5 哈希值**作为最终的 `document.id`。这保证了每个文档都有一个唯一的、格式合法的 ID。原始的、人类可读的文件名则被保留在文档的 `title` 字段中，以供搜索和显示。

### 安全链接生成 (SAS 令牌)
为了确保从 Agentspace 搜索结果中可以访问私有的 Azure blob 文件，连接器会自动为每个文档的 URL 生成一个**共享访问签名 (SAS) 令牌**。

-   您可以在 `config.yaml` 文件中，通过 `sas_token_expiry_hours` 参数来配置这些令牌的有效期（默认为 24 小时）。
-   这为直接从搜索结果页面访问文件提供了安全的、有时间限制的只读权限。

### 动态 ACL (未来可扩展方向)
当前，本连接器会对所有文档应用一个统一的 ACL（基于 `acl.readers` 的配置）。如果需要更细粒度的、针对每个文档的权限，则需要对 `AzureBlobEntity` 类进行扩展。实现动态 ACL 的常见策略包括：

1.  **基于路径的规则**: 在 `config.yaml` 中定义规则，将 blob 名称的前缀（例如 `finance/`）映射到特定的读者群组。
2.  **伴随元数据文件**: 在 Azure 中，为每个 blob 存储一个伴随的 `.acl.json` 文件，用以指定其独特的权限。
3.  **调用外部权限 API**: 在处理每个 blob 时，调用一个外部服务来检索该文件的正确 ACL。

## 2. GCP 先决条件

完成 GCP 的准备工作后，请在 `config.yaml` 文件中配置您的设置。

```yaml
# config.yaml

# Google Cloud Platform 设置
gcp:
  project_id: "your-gcp-project-id"
  location: "global"
  data_store_id: "your-chosen-data-store-id" # 如果不存在，将会被自动创建
  gcs_bucket: "your-unique-bucket-name"     # 您在上一步中创建的存储桶名称

# Azure Blob Storage 设置
azure:
  # 在本地运行时，请将连接字符串放在此处。
  # 在云端部署时，此项将被忽略，脚本会从一个安全的 Secret 中读取该值。
  connection_string: "DefaultEndpointsProtocol=https..."
  container_name: "your-container-name"

# 访问控制列表 (ACL) 设置
acl:
  readers:
    - "user:your-user@example.com"
    - "group:your-team@example.com"
```

## 3. 安装

本项目使用的 Python 包已在 `requirements.txt` 文件中列出。为了确保构建环境的可复现性，所有依赖都已锁定到精确版本。强烈建议您使用虚拟环境。

```bash
# 创建并激活一个虚拟环境 (推荐)
python3 -m venv venv
source venv/bin/activate

# 安装所有已锁定的依赖
pip install -r requirements.txt
```

## 3. 运行连接器

完成配置和安装后，您可以运行数据注入流程。

```bash
# 确保您位于项目的根目录下
# 并且您的虚拟环境已被激活。

python -m main
```

脚本将会连接到您的 Azure 容器，处理支持的文件，并将它们上传到您指定的 Agentspace 数据存储中。

## 4. 运行单元测试与覆盖率分析

项目中包含了一套完整的测试，用于验证连接器的核心逻辑。测试使用了 `pytest` 和 `pytest-cov`。

运行测试：

```bash
# 确保您位于项目的根目录下
# 并且您的虚拟环境已被激活。

python -m pytest
```

运行测试并生成覆盖率报告：

```bash
# --cov 参数会生成一份详细的测试覆盖率报告。
python -m pytest --cov=.
```

## 5. 生产部署与自动化
```

## 3. 运行连接器

完成配置和安装后，您可以运行数据注入流程。

```bash
# 确保您位于 azure_object_storage 目录下
# 并且您的虚拟环境已被激活。

python -m azure_object_storage.main
```

脚本将会连接到您的 Azure 容器，处理支持的文件，并将它们上传到您指定的 Agentspace 数据存储中。

## 5. 生产部署与自动化

为了让连接器能够按计划自动运行，我们将其部署为无服务器的 Cloud Run Job，并使用 Cloud Scheduler 进行触发。

### 第 1 步：设置环境变量
设置这些变量可以简化后续的命令。
```bash
export GCP_PROJECT_ID="your-gcp-project-id"
export GCP_REGION="us-central1" # 例如 us-central1
export ARTIFACT_REGISTRY_REPO="agentspace-connectors"
export CLOUD_RUN_JOB_NAME="agentspace-azure-connector"
export AZURE_SECRET_NAME="azure-storage-connection-string"
export IMAGE_NAME="${GCP_REGION}-docker.pkg.dev/${GCP_PROJECT_ID}/${ARTIFACT_REGISTRY_REPO}/${CLOUD_RUN_JOB_NAME}:latest"
```

### 第 2 步：安全地存储 Azure 凭据
将您的 Azure Storage 连接字符串存储在 Google Cloud Secret Manager 中。Cloud Run Job 将在运行时安全地访问此凭据。
```bash
# 启用 API
gcloud services enable secretmanager.googleapis.com --project=${GCP_PROJECT_ID}

# 创建一个 Secret
gcloud secrets create "${AZURE_SECRET_NAME}" \
  --replication-policy="automatic" \
  --project=${GCP_PROJECT_ID}

# 将您的连接字符串作为新版本添加到 Secret 中
echo -n "在此处粘贴您的AZURE连接字符串" | \
gcloud secrets versions add "${AZURE_SECRET_NAME}" --data-file=-\
  --project=${GCP_PROJECT_ID}
```

### 第 3 步：构建并推送 Docker 镜像
此命令会根据源代码构建 Docker 镜像，并将其推送到 Artifact Registry。
```bash
# 启用 API
gcloud services enable artifactregistry.googleapis.com cloudbuild.googleapis.com --project=${GCP_PROJECT_ID}

# 创建一个 Artifact Registry 代码库 (如果它不存在)
gcloud artifacts repositories create "${ARTIFACT_REGISTRY_REPO}" \
    --repository-format=docker \
    --location=${GCP_REGION} \
    --project=${GCP_PROJECT_ID} || echo "代码库已存在。"

# 构建并提交镜像
gcloud builds submit . --tag="${IMAGE_NAME}" --project=${GCP_PROJECT_ID}
```

### 第 4 步：部署 Cloud Run Job
创建一个使用该容器镜像的 Cloud Run Job，并配置它从 Secret Manager 中访问 Azure 凭据。
```bash
# 启用 API
gcloud services enable run.googleapis.com --project=${GCP_PROJECT_ID}

# 部署 Job
gcloud run jobs create "${CLOUD_RUN_JOB_NAME}" \
  --project="${GCP_PROJECT_ID}" \
  --region="${GCP_REGION}" \
  --image="${IMAGE_NAME}" \
  --set-secrets="AZURE_STORAGE_CONNECTION_STRING=${AZURE_SECRET_NAME}:latest" \
  --task-timeout=1800 # 30 分钟
```

### 第 5 步：手动运行 Job (用于测试)
您可以手动触发 Job 来测试端到端的流程。
```bash
gcloud run jobs execute "${CLOUD_RUN_JOB_NAME}" --region="${GCP_REGION}" --project="${GCP_PROJECT_ID}" --wait
```

### 第 6 步：使用 Cloud Scheduler 实现自动化 (可选)
创建一个 Cloud Scheduler 作业来自动运行连接器（例如，每天一次）。
```bash
# 启用 API
gcloud services enable cloudscheduler.googleapis.com --project=${GCP_PROJECT_ID}

# 为调度器创建一个服务账号
gcloud iam service-accounts create scheduler-run-invoker --project=${GCP_PROJECT_ID}

# 授予该服务账号调用 Cloud Run Job 的权限
gcloud run jobs add-iam-policy-binding "${CLOUD_RUN_JOB_NAME}" \
  --project="${GCP_PROJECT_ID}" \
  --region="${GCP_REGION}" \
  --member="serviceAccount:scheduler-run-invoker@${GCP_PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/run.invoker"

# 创建调度器作业
gcloud scheduler jobs create http "${CLOUD_RUN_JOB_NAME}-schedule" \
  --project="${GCP_PROJECT_ID}" \
  --schedule="0 2 * * *" \ # 每天凌晨 2 点运行
  --uri="https://${GCP_REGION}-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/${GCP_PROJECT_ID}/jobs/${CLOUD_RUN_JOB_NAME}:run" \
  --http-method=POST \
  --oauth-service-account-email="scheduler-run-invoker@${GCP_PROJECT_ID}.iam.gserviceaccount.com"
```
