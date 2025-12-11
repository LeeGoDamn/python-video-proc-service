# 视频处理服务 (Video Processing Service)

一个基于 Python 的视频处理服务，支持视频抽帧、缩放、实时预览等功能。

## 功能特性

- **视频抽帧**: 支持两种抽帧方式
  - 按 FPS 抽帧：指定每秒提取的帧数
  - 按帧间隔抽帧：每 N 帧提取一帧
- **帧尺寸缩放**: 支持按最长边等比例缩放
- **硬件加速**: 使用 FFmpeg 硬件加速进行视频编解码
- **实时预览**: 支持流式处理，实时预览抽取的帧
- **并发处理**: 支持多任务并发处理，支持多人同时访问
- **Web 界面**: 简洁的网页界面，支持上传、配置、预览和下载
- **RESTful API**: 完整的 API 接口，自动生成 API 文档
- **WebSocket**: 支持实时进度推送和流式处理
- **自定义回调**: 支持注册回调函数，便于 AI 算法服务接入

## 快速开始

### 环境要求

- Python 3.10+
- FFmpeg (需要安装在系统 PATH 中)

### 安装

```bash
# 克隆项目
git clone https://github.com/LeeGoDamn/python-video-proc-service.git
cd python-video-proc-service

# 安装依赖
pip install -r requirements.txt
```

### 运行服务

```bash
# 默认在 8000 端口启动
python main.py

# 指定端口
python main.py --port 8080

# 开发模式（自动重载）
python main.py --reload
```

### 访问服务

- **Web 界面**: http://localhost:8000/
- **API 文档 (Swagger)**: http://localhost:8000/docs
- **API 文档 (ReDoc)**: http://localhost:8000/redoc

## API 使用

### 1. 上传视频

```bash
curl -X POST "http://localhost:8000/api/v1/upload" \
  -F "file=@video.mp4"
```

响应示例：
```json
{
  "file_id": "abc123",
  "filename": "video.mp4",
  "size": 1234567,
  "path": "./uploads/abc123.mp4"
}
```

### 2. 获取视频信息

```bash
curl "http://localhost:8000/api/v1/video/{file_id}/info"
```

响应示例：
```json
{
  "width": 1920,
  "height": 1080,
  "duration": 120.5,
  "fps": 30.0,
  "total_frames": 3615,
  "codec": "h264"
}
```

### 3. 开始处理视频

```bash
curl -X POST "http://localhost:8000/api/v1/process/{file_id}" \
  -H "Content-Type: application/json" \
  -d '{
    "extraction_mode": "fps",
    "fps": 1.0,
    "max_edge_size": 1280,
    "output_format": "jpg",
    "quality": 95
  }'
```

配置参数：
- `extraction_mode`: 抽帧模式，`fps` 或 `interval`
- `fps`: 帧率（extraction_mode 为 fps 时使用）
- `frame_interval`: 帧间隔（extraction_mode 为 interval 时使用）
- `max_edge_size`: 最长边尺寸（可选，用于缩放）
- `use_hardware_accel`: 是否使用硬件加速
- `output_format`: 输出格式（jpg, png, webp）
- `quality`: 图片质量（1-100）

### 4. 查询处理进度

```bash
curl "http://localhost:8000/api/v1/task/{task_id}"
```

### 5. 获取抽取的帧列表

```bash
curl "http://localhost:8000/api/v1/task/{task_id}/frames"
```

### 6. 下载单帧图片

```bash
curl "http://localhost:8000/api/v1/frame/{task_id}/{filename}" -o frame.jpg
```

### 7. 流式处理（SSE）

```bash
curl -X POST "http://localhost:8000/api/v1/process/{file_id}/stream" \
  -H "Content-Type: application/json" \
  -d '{"extraction_mode": "fps", "fps": 1.0}'
```

## WebSocket API

### 任务进度推送

连接 `ws://host/ws/task/{task_id}` 获取实时进度更新。

消息格式：
```json
{
  "event": "progress",
  "task_id": "abc123",
  "status": "processing",
  "progress": 50.0,
  "extracted_frames": 60,
  "total_frames": 120
}
```

### 流式处理

连接 `ws://host/ws/stream/{file_id}?mode=fps&fps=1.0` 进行流式处理。

## 自定义回调

```python
from app.core import VideoProcessor, ProcessingTask

def my_callback(task: ProcessingTask, event_type: str, data):
    """
    自定义回调函数
    event_type: 'start', 'frame', 'progress', 'complete', 'error'
    """
    if event_type == 'frame':
        print(f"新帧: {data}")
    elif event_type == 'complete':
        print(f"处理完成: {len(data)} 帧")

processor = VideoProcessor()
processor.register_callback(my_callback)
```

## 项目结构

```
python-video-proc-service/
├── main.py                 # 服务入口
├── requirements.txt        # 依赖列表
├── README.md              # 项目文档
├── app/
│   ├── __init__.py
│   ├── core/              # 核心处理模块
│   │   ├── __init__.py
│   │   └── video_processor.py
│   ├── api/               # API 路由
│   │   ├── __init__.py
│   │   ├── routes.py
│   │   └── websocket.py
│   ├── templates/         # HTML 模板
│   │   └── index.html
│   └── static/            # 静态文件
│       ├── css/
│       │   └── style.css
│       └── js/
│           └── app.js
├── uploads/               # 上传的视频文件
└── processed/             # 处理后的帧图片
```

## 技术栈

- **FastAPI**: Web 框架
- **Uvicorn**: ASGI 服务器
- **FFmpeg**: 视频处理
- **WebSocket**: 实时通信
- **Pydantic**: 数据验证

## 许可证

MIT License
