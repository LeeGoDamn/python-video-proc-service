"""
Video Processing Service - Main Entry Point

This is the main entry point for the video processing service.
Run with: python main.py [--host HOST] [--port PORT]
"""

import argparse
import uvicorn
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware

from app.api import router as api_router
from app.api.websocket import router as ws_router, set_processor
from app.core import VideoProcessor

# Application metadata
APP_TITLE = "视频处理服务 (Video Processing Service)"
APP_DESCRIPTION = """
## 视频处理服务 API

这是一个用于视频处理的服务，主要功能包括：

### 功能特性

- **视频抽帧**: 支持按 FPS 或帧间隔两种方式抽取视频帧
- **帧尺寸缩放**: 支持按最长边等比例缩放
- **硬件加速**: 支持 GPU 硬件加速编解码
- **实时预览**: 支持流式处理，实时预览抽取的帧
- **并发处理**: 支持多任务并发处理
- **自定义回调**: 支持注册回调函数用于 AI 算法服务接入

### API 使用流程

1. 上传视频文件 (`POST /api/v1/upload`)
2. 获取视频信息 (`GET /api/v1/video/{file_id}/info`)
3. 开始处理视频 (`POST /api/v1/process/{file_id}`)
4. 查询处理进度 (`GET /api/v1/task/{task_id}`)
5. 获取抽取的帧 (`GET /api/v1/task/{task_id}/frames`)
6. 下载单帧图片 (`GET /api/v1/frame/{task_id}/{filename}`)

### WebSocket 支持

- 任务进度实时推送: `ws://host/ws/task/{task_id}`
- 流式处理: `ws://host/ws/stream/{file_id}`
"""

APP_VERSION = "1.0.0"

# Create FastAPI app
app = FastAPI(
    title=APP_TITLE,
    description=APP_DESCRIPTION,
    version=APP_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files
static_path = Path(__file__).parent / "app" / "static"
templates_path = Path(__file__).parent / "app" / "templates"

app.mount("/static", StaticFiles(directory=str(static_path)), name="static")

# Include routers
app.include_router(api_router)
app.include_router(ws_router)

# Initialize processor and register callback
processor = VideoProcessor("./processed")
set_processor(processor)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def index():
    """Serve the main web interface"""
    index_file = templates_path / "index.html"
    if index_file.exists():
        return HTMLResponse(content=index_file.read_text(encoding="utf-8"))
    return HTMLResponse(content="<h1>Video Processing Service</h1><p>Web interface not found.</p>")


@app.get("/health", tags=["health"])
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "version": APP_VERSION}


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(description="Video Processing Service")
    parser.add_argument("--host", type=str, default="0.0.0.0", help="Host to bind to")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind to")
    parser.add_argument("--reload", action="store_true", help="Enable auto-reload")
    parser.add_argument("--workers", type=int, default=1, help="Number of workers")
    
    args = parser.parse_args()
    
    print(f"""
╔══════════════════════════════════════════════════════════════╗
║           🎬 视频处理服务 (Video Processing Service)           ║
╠══════════════════════════════════════════════════════════════╣
║  Web 界面: http://{args.host}:{args.port}/                             ║
║  API 文档: http://{args.host}:{args.port}/docs                         ║
║  ReDoc:    http://{args.host}:{args.port}/redoc                        ║
╚══════════════════════════════════════════════════════════════╝
    """)
    
    uvicorn.run(
        "main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        workers=args.workers if not args.reload else 1
    )


if __name__ == "__main__":
    main()
