# comfyui-magi2

[中文说明](README.md) | English

ComfyUI nodes for the **Sand AI Open Platform**: **MAGI-2.5** (`magi-2-5`) video
generation. Calls the Sand AI API directly over HTTP and returns the generated
video as a ComfyUI `VIDEO` stream, ready to save, preview, or feed into other
nodes.

MAGI-2.5 supports text-to-video and reference-to-video (reference images,
videos, and audio), at 1080p, 4–30 seconds.

> **Why there is an Asset Manager and a Task History**: the Sand AI API has
> **no list endpoints** — it cannot list the assets you uploaded, nor the tasks
> you created. This project therefore keeps two local ledgers (`assets.json`
> and `tasks.json`), and the Asset Manager and Task History nodes read them to
> show a list. This is a hard API limit, not a design choice.

## Preview

![preview](image/example.jpg)

## Nodes

| Node | Description |
|---|---|
| **Magi2 Text to Video** | Generate a video from a text prompt |
| **Magi2 Reference to Video** | Generate from a prompt plus reference images, videos, and audio |
| **Magi2 Query Task** | Fetch a task by id and wait for its video |
| **Magi2 Asset Manager** | Upload local media, list uploaded assets, click to copy an id, delete, verify existence |
| **Magi2 Asset ID** | Type an asset id and get an `asset://` reference |
| **Magi2 Task History** | List successful tasks (resolution, duration, status, created time); click to query live and play the video; Copy ID / Copy Prompt buttons copy the task id and prompt; hover for details |
| **Magi2 Balance** | Show the organization's available balance, with a Refresh button; no outputs |

Other features:

- Blocking (wait for the video) and non-blocking (return the task id) modes
- References use `asset://` or a public HTTPS URL
- Generation nodes output `video`, `task_id`, `status`, and `seed`

## Generation node parameters

- **`safety_identifier`**: an optional Sand AI API parameter for content-safety
traceability (an end-user or business identifier, 1–64 printable ASCII
characters without whitespace). For personal use, **leave it empty**; an empty
value is not sent.
- **`storage_dir`**: where `tasks.json` is written on success. Empty uses the
default directory. **It must match the Task History node**; see "Local ledgers"
below.

## Media rules

MAGI-2.5 **does not accept inline base64**. A reference has only two sources:

- **`asset://<id>`**: upload a local file with **Magi2 Asset Manager**, get its
  id, then reference it. Local images, videos, and audio all go this way.
- **Public HTTPS URL**: fill in the address when the media is already online.

Reference slots therefore accept **strings only**. Local files are uploaded in
the Asset Manager; the generation node never uploads, so it never re-uploads on
every run.

Upload limits (from the official docs):

| Type | Formats | Per file | Per task |
|---|---|---|---|
| Image | JPEG / PNG / WebP / BMP / TIFF / GIF / HEIC / HEIF | < 30 MB | up to 50 |
| Video | MP4 / MOV (H.264 / H.265) | ≤ 200 MB, 2–30 s | up to 10, ≤ 30 s total |
| Audio | WAV / MP3 | ≤ 15 MB, 2–30 s | up to 10, ≤ 30 s total |

## Install

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/gornear/comfyui-magi2
pip install -r comfyui-magi2/requirements.txt
```

Restart ComfyUI. The nodes appear under `api node/Magi2`.

The only dependency is `httpx`, which ComfyUI already bundles.

## Credentials

Create `api_keys.json` under `comfyui-magi2/` (copy `api_keys.json.example`):

```json
[
  {
    "customName": "Sand-Main",
    "apiKey": "your Sand AI API key"
  }
]
```

- `customName` is the only value exposed in nodes; the secret is never written
  into a workflow.
- Create the API key in the Sand AI Open Platform console under API Keys.

## Local ledgers

`assets.json` and `tasks.json` default to ComfyUI's
`output/magi2_assets/`.

**All three nodes have a `storage_dir` input, and they must match:**

| Node | Reads / writes |
|---|---|
| **Magi2 Text to Video** / **Magi2 Reference to Video** | **writes** `tasks.json` on success |
| **Magi2 Task History** | **reads** `tasks.json` |
| **Magi2 Asset Manager** | **reads and writes** `assets.json` |

An empty value means the default directory. If you point it at a synced folder
(such as a Dropbox directory), **the generation nodes and Task History must use
the same path**, or the generation node writes to one directory while Task
History reads another and the task never appears. The Asset Manager's
`storage_dir` independently controls where `assets.json` lives.

- **`assets.json`**: written immediately after a successful upload. Because the
  server gives no list, the local record is the only way to manage assets. **If
  the local record is lost, the assets on the server cannot be enumerated,
  recovered, or deleted** — the official docs also require you to save the asset
  id yourself.
- **`tasks.json`**: written only when a task **succeeds**. Each record holds the
  prompt, duration, aspect ratio, resolution, seed, and video URL.

## Task History and task retention

Task History lists the locally recorded successful tasks, each row showing the
task id, status, resolution, duration, and creation time, with full details on
hover. **Clicking a row** queries the server live by task id
(`GET /v2/generations/{id}`), gets a fresh video link, opens a player, and
writes the returned fields (seed, width, height, actual duration) back to the
local record.

- **Sand AI does not publish a task retention window.** The docs mention a
  "task retention period" but give no number (unlike Volcengine Ark, which
  states 7 days). A task past its window returns `404 generation_not_found`;
  the row is then marked `expired` (greyed) and is not queried again.
- **A video link is valid for 60 minutes**, so every click queries live for a
  fresh link rather than caching one.
- Task queries allow **20 per 60 seconds**; one click per query cannot trip
  that limit.

## Asset Manager previews and rate limiting

When the Asset Manager opens, it fetches a **signed preview URL** for each
record, used to show image thumbnails, video first frames, and an audio icon.
Clicking a row opens a large preview: an image, a playable video, or a playable
audio clip.

- **A signed URL is valid for 60 minutes.** Rows whose link has expired show a
  `stale` badge; clicking one re-fetches that link before opening the preview.
  **Note: 60 minutes is a hard boundary** — the link fails at the moment it
  expires, so in rare cases a click may fail; click again.
- **Fetching is bound by the API rate limit**: asset queries allow **20 per 60
  seconds**. The Asset Manager uses a sliding-window limiter that fits this
  automatically — up to 20 records are fetched instantly, and more are spread
  out (for example, 100 records take about 5 minutes) without tripping the
  limit.
- **Verify against server** re-fetches only the **expired** links and reuses the
  fresh ones, avoiding needless requests.

## Same-name files

Uploads skip files whose name is already in the local ledger, and the status
line reports how many were skipped. Tick **Force upload** to ignore the check
and upload anyway (the server assigns a new id even for a same-name file).

## Retry policy

The Sand AI API distinguishes idempotent from non-idempotent calls:

- **Query, download, delete**: idempotent, retried automatically with backoff
  of 10/20/40/60 seconds plus jitter.
- **Create task, upload asset**: **non-idempotent, never auto-resent.** A resend
  would create a duplicate task (billed twice) or a duplicate asset.

## Update

```bash
cd ComfyUI/custom_nodes/comfyui-magi2
git pull
```

Then restart ComfyUI. Re-run `pip install -r requirements.txt` if it changed.

## Test environment

Developed and tested on **Debian 13**.
