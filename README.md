# comfyui-magi2

[English](README_EN.md) | 中文说明

用于 **Sand AI 开放平台** 的 ComfyUI 节点：**MAGI-2.5**（`magi-2-5`）视频生成。通过 HTTP
直接调用 Sand AI API，把生成的视频接回 ComfyUI 的 `VIDEO` 流，可保存、预览
或继续接其他节点。

MAGI-2.5 支持文生视频和参考生视频（参考图片 / 视频 / 音频），输出 1080p，
时长 4–30 秒。

> **为什么有 Asset Manager 和 Task History**：Sand AI 的 API **没有列表
> 接口**——既不能列出你上传过的素材，也不能列出你创建过的任务。所以本项目
> 在本地维护两份账本（`assets.json` 和 `tasks.json`），Asset Manager 和
> Task History 节点读取它们来显示列表。这是 API 的硬限制，不是设计选择。

## 预览

![预览](image/example.jpg)

## 功能

| 节点 | 说明 |
|---|---|
| **Magi2 Text to Video** | 文生视频 |
| **Magi2 Reference to Video** | 参考生视频，参考图片 / 视频 / 音频 |
| **Magi2 Query Task** | 按任务 ID 查询并等待出片 |
| **Magi2 Asset Manager** | 上传本地素材、列出已上传素材、点击复制 ID、删除、校验存在性 |
| **Magi2 Asset ID** | 手动填写 asset id，输出 `asset://` 引用 |
| **Magi2 Task History** | 列出成功任务（分辨率、时长、状态、生成时间），点击实时查询并播放视频，Copy ID / Copy Prompt 按钮复制任务 ID 和提示词，悬浮显示详情 |
| **Magi2 Balance** | 显示组织可用余额，带 Refresh 按钮，无输出 |

其他特性：

- 阻塞（等待出片）与非阻塞（立即返回任务 ID）两种模式
- 参考素材用 `asset://` 引用或公网 HTTPS URL
- 生成节点输出 `video`、`task_id`、`status`、`seed`

## 生成节点的参数

- **`safety_identifier`**：Sand AI API 的可选参数，用于内容安全追溯（终端用户
  或业务侧标识，1–64 个不含空白的可打印 ASCII 字符）。个人使用**留空即可**，
  留空时不会发送该字段。
- **`storage_dir`**：任务成功时 `tasks.json` 写到哪里。留空用默认目录。
  **必须和 Task History 节点填一致**，详见下面的“本地账本”。

## 素材规则

MAGI-2.5 **不接受内联 base64**。参考素材只有两种来源：

- **`asset://<id>`**：先用 **Magi2 Asset Manager** 上传本地文件，拿到 id，
  再引用。本地图片、视频、音频都走这条路。
- **公网 HTTPS URL**：素材已经在网上时直接填地址。

所以生成节点的参考槽位**只接受字符串**。本地文件统一在 Asset Manager 里
上传，生成节点本身不上传，也就不会每次运行都重复上传。

上传限制（来自官方文档）：

| 类型 | 格式 | 单文件 | 每任务 |
|---|---|---|---|
| 图片 | JPEG / PNG / WebP / BMP / TIFF / GIF / HEIC / HEIF | < 30 MB | 最多 50 张 |
| 视频 | MP4 / MOV (H.264 / H.265) | ≤ 200 MB，2–30 秒 | 最多 10 段，共 ≤ 30 秒 |
| 音频 | WAV / MP3 | ≤ 15 MB，2–30 秒 | 最多 10 段，共 ≤ 30 秒 |

## 安装

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/gornear/comfyui-magi2
pip install -r comfyui-magi2/requirements.txt
```

重启 ComfyUI。节点出现在 `api node/Magi2` 分类下。

唯一依赖是 `httpx`，ComfyUI 已自带。

## 配置凭证

在 `comfyui-magi2/` 下新建 `api_keys.json`（可复制 `api_keys.json.example`）：

```json
[
  {
    "customName": "Sand-Main",
    "apiKey": "你的 Sand AI API Key"
  }
]
```

- `customName` 是节点里唯一暴露的值，密钥本身不会写进工作流。
- API Key 在 Sand AI 开放平台控制台 · API Keys 创建。

## 本地账本

`assets.json` 和 `tasks.json` 默认放在 ComfyUI 的
`output/magi2_assets/` 下。

**三个节点都有 `storage_dir` 参数，必须填一致**：

| 节点 | 读/写 |
|---|---|
| **Magi2 Text to Video** / **Magi2 Reference to Video** | 任务成功时**写** `tasks.json` |
| **Magi2 Task History** | **读** `tasks.json` |
| **Magi2 Asset Manager** | **读写** `assets.json` |

留空表示用默认目录。如果改成同步盘路径（如 Dropbox 目录），**生成节点和
Task History 必须填同一个路径**，否则生成节点写到 A 目录、Task History 读
B 目录，就看不到任务记录。Asset Manager 的 `storage_dir` 独立控制
`assets.json` 的位置。

- **`assets.json`**：上传成功后立即写入。因为服务器不给你列表，本地记录是
  唯一能管理素材的手段。**如果本地记录丢了，服务器上的 asset 就无法枚举、
  无法找回、无法删除**——官方文档也明确要求你自己保存 asset id。
- **`tasks.json`**：只在任务**成功**时写入。记录包含 prompt、时长、宽高比、
  分辨率、seed、视频 URL 等。

## Task History 与任务保留期

Task History 列出本地记录的成功任务，每行显示 task id、状态、分辨率、时长和
生成时间，悬浮显示完整详情。**点击一行**会用该 task id 实时查询服务器
（`GET /v2/generations/{id}`），拿到新的视频链接并弹出播放器，同时把返回的
字段（seed、宽高、实际时长等）回写到本地记录。

- **Sand AI 未公开任务保留期**。文档只提到“任务保留期”这个概念，没有给具体
  时长（对比火山方舟明确写 7 天）。所以任务过期后查询会返回
  `404 generation_not_found`，此时该行被标记为 `expired`（灰色），不再重复
  查询。
- **视频链接有效期 60 分钟**，所以每次点击都实时查询拿新链接，不缓存。
- 查询限流为**每 60 秒 20 次**，点一次查一次不会撞限流。

## Asset Manager 的预览与限速

Asset Manager 打开时会为每条记录拉取一个**签名预览链接**，用来显示图片缩略
图、视频首帧和音频图标。点击任意一行会弹出大图预览、可播放的视频或音频。

- **签名链接有效期 60 分钟**。列表里对已过期的记录显示 `stale` 标记；点击
  时会先重新拉取该条链接再打开预览。**注意：60 分钟是硬边界**，链接在到期
  瞬间失效，所以极少数情况下点击可能刚好失败，再点一次即可。
- **拉取受 API 限流约束**：查询资产是**每 60 秒合计 20 次**。Asset Manager
  用一个滑动窗口限速器自动贴合这个限制——20 条以内瞬间拉完，超过 20 条会
  自动摊开（例如 100 条约需 5 分钟），不会撞限流。
- **Verify against server** 只重新拉取**已过期**的链接，未过期的直接复用，
  避免无谓请求。

## 同名文件

上传时默认**跳过本地账本里已存在的同名文件**，状态栏会提示跳过了几个。
勾选 **Force upload** 可以无视同名检查强制上传（服务器端同名也会分配新
id）。

## 重试策略

Sand AI 的 API 区分幂等与非幂等调用：

- **查询、下载、删除**：幂等，自动重试，退避 10/20/40/60 秒 + 抖动。
- **创建任务、上传素材**：**非幂等，绝不自动重发**。重发会重复创建任务
  （重复计费）或重复上传素材。

## 更新

```bash
cd ComfyUI/custom_nodes/comfyui-magi2
git pull
```

然后重启 ComfyUI。`requirements.txt` 有变动时再跑一次
`pip install -r requirements.txt`。

## 测试环境

本项目在 **Debian 13** 上开发并测试。
