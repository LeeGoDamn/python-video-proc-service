"""
Video Processing Service - Core Module

This module provides video processing functionality including:
- Frame extraction (by FPS or frame interval)
- Frame scaling
- Hardware-accelerated encoding/decoding
- Streaming processing support
- Custom callback support
"""

import asyncio
import os
import subprocess
import uuid
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Callable, Optional, AsyncIterator, List, Any
import json
import shutil


class ExtractionMode(str, Enum):
    """Frame extraction mode"""
    FPS = "fps"  # Extract frames at specified FPS
    INTERVAL = "interval"  # Extract every N-th frame


@dataclass
class ProcessingConfig:
    """Configuration for video processing"""
    extraction_mode: ExtractionMode = ExtractionMode.FPS
    fps: float = 1.0  # Frames per second (used when mode is FPS)
    frame_interval: int = 30  # Extract every N-th frame (used when mode is INTERVAL)
    max_edge_size: Optional[int] = None  # Scale to max edge size if specified
    use_hardware_accel: bool = True  # Use hardware acceleration if available
    output_format: str = "jpg"  # Output image format
    quality: int = 95  # JPEG quality (1-100)


@dataclass
class ProcessingTask:
    """Represents a video processing task"""
    task_id: str
    input_path: str
    output_dir: str
    config: ProcessingConfig
    status: str = "pending"
    progress: float = 0.0
    total_frames: int = 0
    extracted_frames: int = 0
    error_message: Optional[str] = None
    output_files: List[str] = field(default_factory=list)


class VideoProcessor:
    """Video processor with FFmpeg backend"""
    
    def __init__(self, work_dir: str = "./processed"):
        self.work_dir = Path(work_dir)
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self._tasks: dict[str, ProcessingTask] = {}
        self._callbacks: List[Callable[[ProcessingTask, str, Any], None]] = []
        self._hw_accel_available: Optional[bool] = None
        
    def register_callback(self, callback: Callable[[ProcessingTask, str, Any], None]):
        """Register a callback function for processing events
        
        Callback signature: callback(task, event_type, data)
        Event types: 'start', 'frame', 'progress', 'complete', 'error'
        """
        self._callbacks.append(callback)
        
    def unregister_callback(self, callback: Callable):
        """Unregister a callback function"""
        if callback in self._callbacks:
            self._callbacks.remove(callback)
            
    async def _notify_callbacks(self, task: ProcessingTask, event_type: str, data: Any = None):
        """Notify all registered callbacks"""
        for callback in self._callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(task, event_type, data)
                else:
                    callback(task, event_type, data)
            except Exception as e:
                print(f"Callback error: {e}")
    
    def _check_hardware_accel(self) -> bool:
        """Check if hardware acceleration is available"""
        if self._hw_accel_available is not None:
            return self._hw_accel_available
            
        # Check for NVIDIA NVDEC/NVENC
        try:
            result = subprocess.run(
                ["ffmpeg", "-hide_banner", "-hwaccels"],
                capture_output=True,
                text=True,
                timeout=5
            )
            available = any(accel in result.stdout.lower() 
                          for accel in ["cuda", "nvdec", "vaapi", "videotoolbox", "qsv"])
            self._hw_accel_available = available
            return available
        except (subprocess.TimeoutExpired, FileNotFoundError):
            self._hw_accel_available = False
            return False
    
    async def get_video_info(self, video_path: str) -> dict:
        """Get video information using ffprobe"""
        cmd = [
            "ffprobe",
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            video_path
        ]
        
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await process.communicate()
        
        if process.returncode != 0:
            raise ValueError(f"Failed to get video info: {stderr.decode()}")
            
        info = json.loads(stdout.decode())
        
        # Find video stream
        video_stream = None
        for stream in info.get("streams", []):
            if stream.get("codec_type") == "video":
                video_stream = stream
                break
                
        if not video_stream:
            raise ValueError("No video stream found")
        
        def parse_frame_rate(rate_str: str) -> float:
            """Safely parse frame rate string like '30/1' or '29.97'"""
            try:
                if '/' in rate_str:
                    num, denom = rate_str.split('/')
                    return float(num) / float(denom)
                return float(rate_str)
            except (ValueError, ZeroDivisionError):
                return 30.0  # Default fallback
        
        fps = parse_frame_rate(video_stream.get("r_frame_rate", "30/1"))
            
        return {
            "width": int(video_stream.get("width", 0)),
            "height": int(video_stream.get("height", 0)),
            "duration": float(info.get("format", {}).get("duration", 0)),
            "fps": fps,
            "total_frames": int(video_stream.get("nb_frames", 0)) or int(
                float(info.get("format", {}).get("duration", 0)) * fps
            ),
            "codec": video_stream.get("codec_name", "unknown")
        }
    
    def _build_scale_filter(self, config: ProcessingConfig, video_info: dict) -> str:
        """Build FFmpeg scale filter string"""
        if not config.max_edge_size:
            return ""
            
        width = video_info["width"]
        height = video_info["height"]
        max_edge = config.max_edge_size
        
        if width >= height:
            # Width is the longest edge
            return f"scale={max_edge}:-2"
        else:
            # Height is the longest edge
            return f"scale=-2:{max_edge}"
    
    def _build_fps_filter(self, config: ProcessingConfig, video_info: dict) -> str:
        """Build FFmpeg FPS filter string"""
        if config.extraction_mode == ExtractionMode.FPS:
            return f"fps={config.fps}"
        else:
            # For interval mode, we use select filter
            return f"select=not(mod(n\\,{config.frame_interval}))"
    
    async def process_video(
        self,
        video_path: str,
        config: Optional[ProcessingConfig] = None,
        task_id: Optional[str] = None
    ) -> ProcessingTask:
        """Process a video file and extract frames"""
        if config is None:
            config = ProcessingConfig()
            
        if task_id is None:
            task_id = str(uuid.uuid4())
            
        # Create output directory
        output_dir = self.work_dir / task_id
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Create task
        task = ProcessingTask(
            task_id=task_id,
            input_path=video_path,
            output_dir=str(output_dir),
            config=config
        )
        self._tasks[task_id] = task
        
        try:
            # Get video info
            video_info = await self.get_video_info(video_path)
            task.total_frames = self._estimate_output_frames(video_info, config)
            task.status = "processing"
            
            await self._notify_callbacks(task, "start", video_info)
            
            # Build FFmpeg command
            cmd = await self._build_ffmpeg_command(video_path, output_dir, config, video_info)
            
            # Run FFmpeg
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            # Monitor progress
            await self._monitor_extraction(process, task, output_dir)
            
            stdout, stderr = await process.communicate()
            
            if process.returncode != 0:
                task.status = "error"
                task.error_message = stderr.decode()
                await self._notify_callbacks(task, "error", task.error_message)
            else:
                task.status = "completed"
                task.progress = 100.0
                # List output files
                task.output_files = sorted([
                    str(f) for f in output_dir.iterdir() 
                    if f.suffix.lower() in ['.jpg', '.jpeg', '.png', '.webp']
                ])
                task.extracted_frames = len(task.output_files)
                await self._notify_callbacks(task, "complete", task.output_files)
                
        except Exception as e:
            task.status = "error"
            task.error_message = str(e)
            await self._notify_callbacks(task, "error", str(e))
            
        return task
    
    async def process_video_streaming(
        self,
        video_path: str,
        config: Optional[ProcessingConfig] = None,
        task_id: Optional[str] = None
    ) -> AsyncIterator[str]:
        """Process video with streaming output - yields frame paths as they're created"""
        if config is None:
            config = ProcessingConfig()
            
        if task_id is None:
            task_id = str(uuid.uuid4())
            
        # Create output directory
        output_dir = self.work_dir / task_id
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Create task
        task = ProcessingTask(
            task_id=task_id,
            input_path=video_path,
            output_dir=str(output_dir),
            config=config
        )
        self._tasks[task_id] = task
        
        try:
            video_info = await self.get_video_info(video_path)
            task.total_frames = self._estimate_output_frames(video_info, config)
            task.status = "processing"
            
            await self._notify_callbacks(task, "start", video_info)
            
            # Build FFmpeg command
            cmd = await self._build_ffmpeg_command(video_path, output_dir, config, video_info)
            
            # Run FFmpeg in background
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            # Track emitted frames
            emitted = set()
            
            # Stream frames as they're created
            while process.returncode is None:
                await asyncio.sleep(0.1)  # Small delay to allow frames to be written
                
                # Check for new frames
                for frame_file in sorted(output_dir.iterdir()):
                    if frame_file.suffix.lower() in ['.jpg', '.jpeg', '.png', '.webp']:
                        frame_path = str(frame_file)
                        if frame_path not in emitted:
                            emitted.add(frame_path)
                            task.extracted_frames = len(emitted)
                            task.progress = (len(emitted) / max(task.total_frames, 1)) * 100
                            await self._notify_callbacks(task, "frame", frame_path)
                            yield frame_path
                
                # Check if process has finished
                try:
                    await asyncio.wait_for(process.wait(), timeout=0.1)
                except asyncio.TimeoutError:
                    pass
            
            # Emit any remaining frames
            for frame_file in sorted(output_dir.iterdir()):
                if frame_file.suffix.lower() in ['.jpg', '.jpeg', '.png', '.webp']:
                    frame_path = str(frame_file)
                    if frame_path not in emitted:
                        emitted.add(frame_path)
                        await self._notify_callbacks(task, "frame", frame_path)
                        yield frame_path
            
            if process.returncode == 0:
                task.status = "completed"
                task.progress = 100.0
                task.output_files = sorted(list(emitted))
                task.extracted_frames = len(task.output_files)
                await self._notify_callbacks(task, "complete", task.output_files)
            else:
                _, stderr = await process.communicate()
                task.status = "error"
                task.error_message = stderr.decode()
                await self._notify_callbacks(task, "error", task.error_message)
                
        except Exception as e:
            task.status = "error"
            task.error_message = str(e)
            await self._notify_callbacks(task, "error", str(e))
            
    async def _build_ffmpeg_command(
        self,
        video_path: str,
        output_dir: Path,
        config: ProcessingConfig,
        video_info: dict
    ) -> list:
        """Build FFmpeg command for frame extraction"""
        cmd = ["ffmpeg", "-y"]
        
        # Hardware acceleration input
        if config.use_hardware_accel and self._check_hardware_accel():
            # Try to use hardware decoding
            cmd.extend(["-hwaccel", "auto"])
        
        cmd.extend(["-i", video_path])
        
        # Build filter chain
        filters = []
        
        # FPS/interval filter
        fps_filter = self._build_fps_filter(config, video_info)
        if fps_filter:
            filters.append(fps_filter)
            
        # Scale filter
        scale_filter = self._build_scale_filter(config, video_info)
        if scale_filter:
            filters.append(scale_filter)
            
        if filters:
            cmd.extend(["-vf", ",".join(filters)])
        
        # For interval mode, we need to reset timestamps
        if config.extraction_mode == ExtractionMode.INTERVAL:
            cmd.extend(["-vsync", "vfr"])
        
        # Output settings
        output_pattern = str(output_dir / f"frame_%06d.{config.output_format}")
        
        if config.output_format.lower() in ['jpg', 'jpeg']:
            cmd.extend(["-q:v", str(max(1, min(31, int(32 - config.quality * 0.31))))])
        elif config.output_format.lower() == 'png':
            cmd.extend(["-compression_level", "6"])
            
        cmd.append(output_pattern)
        
        return cmd
    
    def _estimate_output_frames(self, video_info: dict, config: ProcessingConfig) -> int:
        """Estimate the number of output frames"""
        if config.extraction_mode == ExtractionMode.FPS:
            return int(video_info["duration"] * config.fps)
        else:
            return max(1, video_info["total_frames"] // config.frame_interval)
    
    async def _monitor_extraction(
        self,
        process: asyncio.subprocess.Process,
        task: ProcessingTask,
        output_dir: Path
    ):
        """Monitor frame extraction progress"""
        last_count = 0
        while process.returncode is None:
            await asyncio.sleep(0.5)
            
            # Count extracted frames
            frame_count = sum(1 for f in output_dir.iterdir() 
                            if f.suffix.lower() in ['.jpg', '.jpeg', '.png', '.webp'])
            
            if frame_count != last_count:
                last_count = frame_count
                task.extracted_frames = frame_count
                task.progress = (frame_count / max(task.total_frames, 1)) * 100
                await self._notify_callbacks(task, "progress", {
                    "extracted": frame_count,
                    "total": task.total_frames,
                    "progress": task.progress
                })
            
            try:
                await asyncio.wait_for(process.wait(), timeout=0.1)
            except asyncio.TimeoutError:
                pass
    
    def get_task(self, task_id: str) -> Optional[ProcessingTask]:
        """Get task by ID"""
        return self._tasks.get(task_id)
    
    def get_all_tasks(self) -> List[ProcessingTask]:
        """Get all tasks"""
        return list(self._tasks.values())
    
    async def cleanup_task(self, task_id: str) -> bool:
        """Clean up task and its output files"""
        task = self._tasks.get(task_id)
        if not task:
            return False
            
        try:
            output_dir = Path(task.output_dir)
            if output_dir.exists():
                shutil.rmtree(output_dir)
            del self._tasks[task_id]
            return True
        except Exception:
            return False
