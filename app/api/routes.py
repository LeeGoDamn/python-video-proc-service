"""
Video Processing API Routes

This module provides REST API endpoints for video processing operations.
"""

import asyncio
import os
import uuid
from pathlib import Path
from typing import Optional, List

from fastapi import APIRouter, File, UploadFile, HTTPException, Query, BackgroundTasks
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.core import VideoProcessor, ProcessingConfig, ExtractionMode, ProcessingTask

router = APIRouter(prefix="/api/v1", tags=["video"])

# Global video processor instance
_processor: Optional[VideoProcessor] = None
UPLOAD_DIR = Path("./uploads")
PROCESSED_DIR = Path("./processed")


def get_processor() -> VideoProcessor:
    """Get or create video processor instance"""
    global _processor
    if _processor is None:
        PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
        _processor = VideoProcessor(str(PROCESSED_DIR))
    return _processor


# Pydantic models for API documentation
class ProcessingConfigRequest(BaseModel):
    """Video processing configuration"""
    extraction_mode: str = Field(
        default="fps",
        description="Frame extraction mode: 'fps' or 'interval'"
    )
    fps: float = Field(
        default=1.0,
        ge=0.1,
        le=60.0,
        description="Frames per second (used when mode is 'fps')"
    )
    frame_interval: int = Field(
        default=30,
        ge=1,
        le=1000,
        description="Extract every N-th frame (used when mode is 'interval')"
    )
    max_edge_size: Optional[int] = Field(
        default=None,
        ge=100,
        le=4096,
        description="Scale frame to max edge size (maintains aspect ratio)"
    )
    use_hardware_accel: bool = Field(
        default=True,
        description="Use hardware acceleration if available"
    )
    output_format: str = Field(
        default="jpg",
        description="Output image format: 'jpg', 'png', or 'webp'"
    )
    quality: int = Field(
        default=95,
        ge=1,
        le=100,
        description="Output image quality (1-100)"
    )


class TaskResponse(BaseModel):
    """Response model for task information"""
    task_id: str
    status: str
    progress: float
    total_frames: int
    extracted_frames: int
    error_message: Optional[str] = None
    output_files: List[str] = []


class VideoInfoResponse(BaseModel):
    """Response model for video information"""
    width: int
    height: int
    duration: float
    fps: float
    total_frames: int
    codec: str


class UploadResponse(BaseModel):
    """Response model for file upload"""
    file_id: str
    filename: str
    size: int
    path: str


@router.post("/upload", response_model=UploadResponse, summary="Upload a video file")
async def upload_video(file: UploadFile = File(...)):
    """
    Upload a video file for processing.
    
    - **file**: Video file to upload (MP4, AVI, MKV, MOV, WebM supported)
    
    Returns the file ID which can be used for processing.
    """
    # Validate file type
    allowed_extensions = {'.mp4', '.avi', '.mkv', '.mov', '.webm', '.m4v', '.flv'}
    file_ext = Path(file.filename).suffix.lower() if file.filename else ''
    
    if file_ext not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type: {file_ext}. Allowed: {', '.join(allowed_extensions)}"
        )
    
    # Generate unique file ID
    file_id = str(uuid.uuid4())
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    
    # Save file with original extension
    file_path = UPLOAD_DIR / f"{file_id}{file_ext}"
    
    try:
        content = await file.read()
        with open(file_path, "wb") as f:
            f.write(content)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save file: {str(e)}")
    
    return UploadResponse(
        file_id=file_id,
        filename=file.filename or "unknown",
        size=len(content),
        path=str(file_path)
    )


@router.get("/video/{file_id}/info", response_model=VideoInfoResponse, summary="Get video information")
async def get_video_info(file_id: str):
    """
    Get information about an uploaded video file.
    
    - **file_id**: The file ID from upload response
    """
    # Find the video file
    video_path = _find_video_file(file_id)
    if not video_path:
        raise HTTPException(status_code=404, detail="Video file not found")
    
    processor = get_processor()
    try:
        info = await processor.get_video_info(str(video_path))
        return VideoInfoResponse(**info)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get video info: {str(e)}")


@router.post("/process/{file_id}", response_model=TaskResponse, summary="Start video processing")
async def process_video(
    file_id: str,
    config: ProcessingConfigRequest = ProcessingConfigRequest(),
    background_tasks: BackgroundTasks = None
):
    """
    Start processing an uploaded video file.
    
    - **file_id**: The file ID from upload response
    - **config**: Processing configuration
    
    Returns task information including task_id for progress tracking.
    """
    video_path = _find_video_file(file_id)
    if not video_path:
        raise HTTPException(status_code=404, detail="Video file not found")
    
    # Convert request to ProcessingConfig
    processing_config = ProcessingConfig(
        extraction_mode=ExtractionMode(config.extraction_mode),
        fps=config.fps,
        frame_interval=config.frame_interval,
        max_edge_size=config.max_edge_size,
        use_hardware_accel=config.use_hardware_accel,
        output_format=config.output_format,
        quality=config.quality
    )
    
    processor = get_processor()
    task_id = str(uuid.uuid4())
    
    # Start processing in background
    async def run_processing():
        await processor.process_video(str(video_path), processing_config, task_id)
    
    asyncio.create_task(run_processing())
    
    # Wait a moment for task to initialize
    await asyncio.sleep(0.1)
    
    task = processor.get_task(task_id)
    if not task:
        # Create a pending task response if not yet initialized
        return TaskResponse(
            task_id=task_id,
            status="pending",
            progress=0.0,
            total_frames=0,
            extracted_frames=0
        )
    
    return _task_to_response(task)


@router.get("/task/{task_id}", response_model=TaskResponse, summary="Get task status")
async def get_task_status(task_id: str):
    """
    Get the status of a processing task.
    
    - **task_id**: The task ID from process response
    """
    processor = get_processor()
    task = processor.get_task(task_id)
    
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    return _task_to_response(task)


@router.get("/tasks", response_model=List[TaskResponse], summary="List all tasks")
async def list_tasks():
    """
    List all processing tasks.
    """
    processor = get_processor()
    tasks = processor.get_all_tasks()
    return [_task_to_response(t) for t in tasks]


@router.get("/task/{task_id}/frames", summary="List extracted frames")
async def list_frames(task_id: str):
    """
    List all extracted frames for a task.
    
    - **task_id**: The task ID
    """
    processor = get_processor()
    task = processor.get_task(task_id)
    
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    # Get frame files from output directory
    output_dir = Path(task.output_dir)
    if not output_dir.exists():
        return {"frames": []}
    
    frames = []
    for f in sorted(output_dir.iterdir()):
        if f.suffix.lower() in ['.jpg', '.jpeg', '.png', '.webp']:
            frames.append({
                "filename": f.name,
                "path": f"/api/v1/frame/{task_id}/{f.name}",
                "size": f.stat().st_size
            })
    
    return {"frames": frames, "count": len(frames)}


@router.get("/frame/{task_id}/{filename}", summary="Get a specific frame")
async def get_frame(task_id: str, filename: str):
    """
    Download a specific extracted frame.
    
    - **task_id**: The task ID
    - **filename**: The frame filename
    """
    processor = get_processor()
    task = processor.get_task(task_id)
    
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    frame_path = Path(task.output_dir) / filename
    if not frame_path.exists():
        raise HTTPException(status_code=404, detail="Frame not found")
    
    # Determine media type
    ext = frame_path.suffix.lower()
    media_types = {
        '.jpg': 'image/jpeg',
        '.jpeg': 'image/jpeg',
        '.png': 'image/png',
        '.webp': 'image/webp'
    }
    
    return FileResponse(
        frame_path,
        media_type=media_types.get(ext, 'application/octet-stream')
    )


@router.delete("/task/{task_id}", summary="Delete a task")
async def delete_task(task_id: str):
    """
    Delete a task and its output files.
    
    - **task_id**: The task ID
    """
    processor = get_processor()
    success = await processor.cleanup_task(task_id)
    
    if not success:
        raise HTTPException(status_code=404, detail="Task not found")
    
    return {"message": "Task deleted successfully"}


@router.post("/process/{file_id}/stream", summary="Process video with streaming output")
async def process_video_streaming(
    file_id: str,
    config: ProcessingConfigRequest = ProcessingConfigRequest()
):
    """
    Process video and stream frames as they are extracted.
    
    - **file_id**: The file ID from upload response
    - **config**: Processing configuration
    
    Returns a streaming response with frame paths as Server-Sent Events.
    """
    video_path = _find_video_file(file_id)
    if not video_path:
        raise HTTPException(status_code=404, detail="Video file not found")
    
    processing_config = ProcessingConfig(
        extraction_mode=ExtractionMode(config.extraction_mode),
        fps=config.fps,
        frame_interval=config.frame_interval,
        max_edge_size=config.max_edge_size,
        use_hardware_accel=config.use_hardware_accel,
        output_format=config.output_format,
        quality=config.quality
    )
    
    processor = get_processor()
    task_id = str(uuid.uuid4())
    
    async def generate():
        yield f"data: {{\"event\": \"start\", \"task_id\": \"{task_id}\"}}\n\n"
        
        async for frame_path in processor.process_video_streaming(
            str(video_path), processing_config, task_id
        ):
            filename = Path(frame_path).name
            yield f"data: {{\"event\": \"frame\", \"path\": \"/api/v1/frame/{task_id}/{filename}\"}}\n\n"
        
        task = processor.get_task(task_id)
        if task:
            status = task.status
            yield f"data: {{\"event\": \"complete\", \"status\": \"{status}\", \"total_frames\": {task.extracted_frames}}}\n\n"
    
    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive"
        }
    )


def _find_video_file(file_id: str) -> Optional[Path]:
    """Find a video file by its ID"""
    for ext in ['.mp4', '.avi', '.mkv', '.mov', '.webm', '.m4v', '.flv']:
        file_path = UPLOAD_DIR / f"{file_id}{ext}"
        if file_path.exists():
            return file_path
    return None


def _task_to_response(task: ProcessingTask) -> TaskResponse:
    """Convert ProcessingTask to TaskResponse"""
    return TaskResponse(
        task_id=task.task_id,
        status=task.status,
        progress=task.progress,
        total_frames=task.total_frames,
        extracted_frames=task.extracted_frames,
        error_message=task.error_message,
        output_files=[Path(f).name for f in task.output_files]
    )
