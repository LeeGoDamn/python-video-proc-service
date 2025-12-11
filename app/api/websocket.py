"""
WebSocket Support for Real-time Updates

This module provides WebSocket endpoints for real-time progress updates
and frame streaming.
"""

import asyncio
import json
from pathlib import Path
from typing import Dict, Set, Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core import VideoProcessor, ProcessingConfig, ExtractionMode, ProcessingTask

router = APIRouter(prefix="/ws", tags=["websocket"])

# Active WebSocket connections per task
_connections: Dict[str, Set[WebSocket]] = {}

# Global processor reference
_processor: Optional[VideoProcessor] = None


def set_processor(processor: VideoProcessor):
    """Set the processor instance and register callback"""
    global _processor
    _processor = processor
    _processor.register_callback(_task_callback)


async def _task_callback(task: ProcessingTask, event_type: str, data):
    """Callback to broadcast task events to WebSocket clients"""
    task_id = task.task_id
    
    if task_id not in _connections:
        return
    
    message = {
        "event": event_type,
        "task_id": task_id,
        "status": task.status,
        "progress": task.progress,
        "extracted_frames": task.extracted_frames,
        "total_frames": task.total_frames
    }
    
    if event_type == "frame" and data:
        filename = Path(data).name
        message["frame_path"] = f"/api/v1/frame/{task_id}/{filename}"
    elif event_type == "error" and data:
        message["error"] = str(data)
    elif event_type == "complete" and data:
        message["output_files"] = [Path(f).name for f in data]
    
    # Broadcast to all connections for this task
    dead_connections = set()
    for websocket in _connections[task_id]:
        try:
            await websocket.send_json(message)
        except Exception:
            dead_connections.add(websocket)
    
    # Clean up dead connections
    _connections[task_id] -= dead_connections


@router.websocket("/task/{task_id}")
async def websocket_task_progress(websocket: WebSocket, task_id: str):
    """
    WebSocket endpoint for real-time task progress updates.
    
    Connect to receive progress updates for a specific task.
    """
    await websocket.accept()
    
    # Register this connection
    if task_id not in _connections:
        _connections[task_id] = set()
    _connections[task_id].add(websocket)
    
    try:
        # Send initial status if task exists
        if _processor:
            task = _processor.get_task(task_id)
            if task:
                await websocket.send_json({
                    "event": "connected",
                    "task_id": task_id,
                    "status": task.status,
                    "progress": task.progress,
                    "extracted_frames": task.extracted_frames,
                    "total_frames": task.total_frames
                })
            else:
                await websocket.send_json({
                    "event": "connected",
                    "task_id": task_id,
                    "status": "unknown"
                })
        
        # Keep connection alive
        while True:
            try:
                # Wait for any message (ping/pong or disconnect)
                await asyncio.wait_for(websocket.receive_text(), timeout=30.0)
            except asyncio.TimeoutError:
                # Send ping
                await websocket.send_json({"event": "ping"})
                
    except WebSocketDisconnect:
        pass
    finally:
        # Unregister connection
        if task_id in _connections:
            _connections[task_id].discard(websocket)
            if not _connections[task_id]:
                del _connections[task_id]


@router.websocket("/stream/{file_id}")
async def websocket_stream_processing(
    websocket: WebSocket, 
    file_id: str,
    mode: str = "fps",
    fps: float = 1.0,
    interval: int = 30,
    max_edge: Optional[int] = None,
    format: str = "jpg",
    quality: int = 95
):
    """
    WebSocket endpoint for streaming video processing.
    
    Processes a video and streams frames in real-time as they are extracted.
    """
    await websocket.accept()
    
    if not _processor:
        await websocket.send_json({
            "event": "error",
            "message": "Processor not initialized"
        })
        await websocket.close()
        return
    
    # Find video file
    upload_dir = Path("./uploads")
    video_path = None
    for ext in ['.mp4', '.avi', '.mkv', '.mov', '.webm', '.m4v', '.flv']:
        file_path = upload_dir / f"{file_id}{ext}"
        if file_path.exists():
            video_path = file_path
            break
    
    if not video_path:
        await websocket.send_json({
            "event": "error",
            "message": "Video file not found"
        })
        await websocket.close()
        return
    
    # Create processing config
    config = ProcessingConfig(
        extraction_mode=ExtractionMode(mode),
        fps=fps,
        frame_interval=interval,
        max_edge_size=max_edge,
        output_format=format,
        quality=quality
    )
    
    try:
        import uuid
        task_id = str(uuid.uuid4())
        
        await websocket.send_json({
            "event": "start",
            "task_id": task_id
        })
        
        # Stream frames
        async for frame_path in _processor.process_video_streaming(
            str(video_path), config, task_id
        ):
            filename = Path(frame_path).name
            await websocket.send_json({
                "event": "frame",
                "path": f"/api/v1/frame/{task_id}/{filename}",
                "filename": filename
            })
        
        # Send completion
        task = _processor.get_task(task_id)
        if task:
            await websocket.send_json({
                "event": "complete",
                "task_id": task_id,
                "status": task.status,
                "total_frames": task.extracted_frames,
                "error": task.error_message
            })
            
    except WebSocketDisconnect:
        pass
    except Exception as e:
        try:
            await websocket.send_json({
                "event": "error",
                "message": str(e)
            })
        except Exception:
            pass
    finally:
        try:
            await websocket.close()
        except Exception:
            pass
