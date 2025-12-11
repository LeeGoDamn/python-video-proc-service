/**
 * Video Processing Service - Frontend Application
 */

// State
const state = {
    fileId: null,
    taskId: null,
    websocket: null,
    isProcessing: false
};

// DOM Elements
const elements = {
    uploadArea: document.getElementById('uploadArea'),
    videoFile: document.getElementById('videoFile'),
    uploadProgress: document.getElementById('uploadProgress'),
    uploadProgressFill: document.getElementById('uploadProgressFill'),
    uploadProgressText: document.getElementById('uploadProgressText'),
    uploadResult: document.getElementById('uploadResult'),
    configSection: document.getElementById('configSection'),
    progressSection: document.getElementById('progressSection'),
    previewSection: document.getElementById('previewSection'),
    infoSection: document.getElementById('infoSection'),
    
    // Config
    fpsGroup: document.getElementById('fpsGroup'),
    intervalGroup: document.getElementById('intervalGroup'),
    fps: document.getElementById('fps'),
    frameInterval: document.getElementById('frameInterval'),
    maxEdge: document.getElementById('maxEdge'),
    outputFormat: document.getElementById('outputFormat'),
    quality: document.getElementById('quality'),
    qualityValue: document.getElementById('qualityValue'),
    hwAccel: document.getElementById('hwAccel'),
    streamingMode: document.getElementById('streamingMode'),
    
    // Buttons
    startProcessBtn: document.getElementById('startProcessBtn'),
    resetBtn: document.getElementById('resetBtn'),
    downloadAllBtn: document.getElementById('downloadAllBtn'),
    
    // Progress
    processProgressFill: document.getElementById('processProgressFill'),
    progressText: document.getElementById('progressText'),
    framesText: document.getElementById('framesText'),
    statusText: document.getElementById('statusText'),
    
    // Preview
    previewGrid: document.getElementById('previewGrid'),
    frameCount: document.getElementById('frameCount'),
    
    // Video Info
    videoInfo: document.getElementById('videoInfo'),
    
    // Modal
    imageModal: document.getElementById('imageModal'),
    modalImage: document.getElementById('modalImage'),
    modalInfo: document.getElementById('modalInfo'),
    modalClose: document.getElementById('modalClose')
};

// Initialize
document.addEventListener('DOMContentLoaded', () => {
    initEventListeners();
});

function initEventListeners() {
    // Upload area
    elements.uploadArea.addEventListener('click', () => elements.videoFile.click());
    elements.uploadArea.addEventListener('dragover', handleDragOver);
    elements.uploadArea.addEventListener('dragleave', handleDragLeave);
    elements.uploadArea.addEventListener('drop', handleDrop);
    elements.videoFile.addEventListener('change', handleFileSelect);
    
    // Config
    document.querySelectorAll('input[name="extractionMode"]').forEach(radio => {
        radio.addEventListener('change', handleModeChange);
    });
    elements.quality.addEventListener('input', () => {
        elements.qualityValue.textContent = elements.quality.value;
    });
    
    // Buttons
    elements.startProcessBtn.addEventListener('click', startProcessing);
    elements.resetBtn.addEventListener('click', resetAll);
    elements.downloadAllBtn.addEventListener('click', downloadAllFrames);
    
    // Modal
    elements.modalClose.addEventListener('click', closeModal);
    elements.imageModal.addEventListener('click', (e) => {
        if (e.target === elements.imageModal) closeModal();
    });
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') closeModal();
    });
}

// Upload handlers
function handleDragOver(e) {
    e.preventDefault();
    elements.uploadArea.classList.add('dragover');
}

function handleDragLeave(e) {
    e.preventDefault();
    elements.uploadArea.classList.remove('dragover');
}

function handleDrop(e) {
    e.preventDefault();
    elements.uploadArea.classList.remove('dragover');
    
    const files = e.dataTransfer.files;
    if (files.length > 0) {
        uploadFile(files[0]);
    }
}

function handleFileSelect(e) {
    if (e.target.files.length > 0) {
        uploadFile(e.target.files[0]);
    }
}

async function uploadFile(file) {
    // Validate file type
    const validTypes = ['video/mp4', 'video/avi', 'video/x-matroska', 'video/quicktime', 'video/webm', 'video/x-m4v', 'video/x-flv'];
    const validExtensions = ['.mp4', '.avi', '.mkv', '.mov', '.webm', '.m4v', '.flv'];
    
    const fileExt = '.' + file.name.split('.').pop().toLowerCase();
    if (!validExtensions.includes(fileExt)) {
        showUploadError('不支持的文件格式。请上传 MP4, AVI, MKV, MOV 或 WebM 格式的视频。');
        return;
    }
    
    // Show progress
    elements.uploadProgress.classList.remove('hidden');
    elements.uploadResult.classList.add('hidden');
    elements.uploadProgressFill.style.width = '0%';
    elements.uploadProgressText.textContent = '0%';
    
    // Create form data
    const formData = new FormData();
    formData.append('file', file);
    
    try {
        const xhr = new XMLHttpRequest();
        
        xhr.upload.addEventListener('progress', (e) => {
            if (e.lengthComputable) {
                const percent = Math.round((e.loaded / e.total) * 100);
                elements.uploadProgressFill.style.width = percent + '%';
                elements.uploadProgressText.textContent = percent + '%';
            }
        });
        
        xhr.onload = async () => {
            if (xhr.status === 200) {
                const result = JSON.parse(xhr.responseText);
                state.fileId = result.file_id;
                
                elements.uploadResult.classList.remove('hidden');
                elements.uploadResult.classList.remove('error');
                elements.uploadResult.innerHTML = `
                    <strong>✅ 上传成功!</strong><br>
                    文件名: ${result.filename}<br>
                    大小: ${formatFileSize(result.size)}
                `;
                
                // Show config section
                elements.configSection.classList.remove('hidden');
                
                // Load video info
                await loadVideoInfo(result.file_id);
            } else {
                const error = JSON.parse(xhr.responseText);
                showUploadError(error.detail || '上传失败');
            }
        };
        
        xhr.onerror = () => {
            showUploadError('网络错误，请重试');
        };
        
        xhr.open('POST', '/api/v1/upload');
        xhr.send(formData);
        
    } catch (error) {
        showUploadError(error.message);
    }
}

function showUploadError(message) {
    elements.uploadProgress.classList.add('hidden');
    elements.uploadResult.classList.remove('hidden');
    elements.uploadResult.classList.add('error');
    elements.uploadResult.textContent = '❌ ' + message;
}

async function loadVideoInfo(fileId) {
    try {
        const response = await fetch(`/api/v1/video/${fileId}/info`);
        if (response.ok) {
            const info = await response.json();
            displayVideoInfo(info);
        }
    } catch (error) {
        console.error('Failed to load video info:', error);
    }
}

function displayVideoInfo(info) {
    elements.infoSection.classList.remove('hidden');
    elements.videoInfo.innerHTML = `
        <div class="info-item">
            <div class="label">分辨率</div>
            <div class="value">${info.width} × ${info.height}</div>
        </div>
        <div class="info-item">
            <div class="label">时长</div>
            <div class="value">${formatDuration(info.duration)}</div>
        </div>
        <div class="info-item">
            <div class="label">帧率</div>
            <div class="value">${info.fps.toFixed(2)} fps</div>
        </div>
        <div class="info-item">
            <div class="label">总帧数</div>
            <div class="value">${info.total_frames}</div>
        </div>
        <div class="info-item">
            <div class="label">编码</div>
            <div class="value">${info.codec.toUpperCase()}</div>
        </div>
    `;
}

// Config handlers
function handleModeChange(e) {
    const mode = e.target.value;
    if (mode === 'fps') {
        elements.fpsGroup.classList.remove('hidden');
        elements.intervalGroup.classList.add('hidden');
    } else {
        elements.fpsGroup.classList.add('hidden');
        elements.intervalGroup.classList.remove('hidden');
    }
}

// Processing
async function startProcessing() {
    if (!state.fileId || state.isProcessing) return;
    
    state.isProcessing = true;
    elements.startProcessBtn.disabled = true;
    
    // Reset preview
    elements.previewGrid.innerHTML = '';
    elements.previewSection.classList.remove('hidden');
    elements.progressSection.classList.remove('hidden');
    
    // Get config
    const mode = document.querySelector('input[name="extractionMode"]:checked').value;
    const config = {
        extraction_mode: mode,
        fps: parseFloat(elements.fps.value),
        frame_interval: parseInt(elements.frameInterval.value),
        max_edge_size: elements.maxEdge.value ? parseInt(elements.maxEdge.value) : null,
        use_hardware_accel: elements.hwAccel.checked,
        output_format: elements.outputFormat.value,
        quality: parseInt(elements.quality.value)
    };
    
    if (elements.streamingMode.checked) {
        // Use WebSocket for streaming
        await processWithWebSocket(config);
    } else {
        // Use regular API
        await processWithAPI(config);
    }
}

async function processWithWebSocket(config) {
    const wsUrl = `ws://${window.location.host}/ws/stream/${state.fileId}?mode=${config.extraction_mode}&fps=${config.fps}&interval=${config.frame_interval}${config.max_edge_size ? '&max_edge=' + config.max_edge_size : ''}&format=${config.output_format}&quality=${config.quality}`;
    
    state.websocket = new WebSocket(wsUrl);
    
    state.websocket.onopen = () => {
        updateStatus('正在连接...', 'processing');
    };
    
    state.websocket.onmessage = (event) => {
        const data = JSON.parse(event.data);
        handleWebSocketMessage(data);
    };
    
    state.websocket.onclose = () => {
        state.isProcessing = false;
        elements.startProcessBtn.disabled = false;
    };
    
    state.websocket.onerror = (error) => {
        console.error('WebSocket error:', error);
        updateStatus('连接错误', 'error');
        state.isProcessing = false;
        elements.startProcessBtn.disabled = false;
    };
}

function handleWebSocketMessage(data) {
    switch (data.event) {
        case 'start':
            state.taskId = data.task_id;
            updateStatus('正在处理...', 'processing');
            break;
            
        case 'frame':
            addFramePreview(data.path, data.filename);
            break;
            
        case 'complete':
            updateProgress(100, data.total_frames, data.total_frames);
            if (data.status === 'completed') {
                updateStatus('处理完成!', 'completed');
                elements.downloadAllBtn.disabled = false;
            } else if (data.error) {
                updateStatus('处理出错: ' + data.error, 'error');
            }
            state.isProcessing = false;
            elements.startProcessBtn.disabled = false;
            break;
            
        case 'error':
            updateStatus('错误: ' + data.message, 'error');
            state.isProcessing = false;
            elements.startProcessBtn.disabled = false;
            break;
            
        case 'ping':
            // Respond to ping
            if (state.websocket && state.websocket.readyState === WebSocket.OPEN) {
                state.websocket.send('pong');
            }
            break;
    }
}

async function processWithAPI(config) {
    try {
        updateStatus('正在提交处理请求...', 'processing');
        
        const response = await fetch(`/api/v1/process/${state.fileId}`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(config)
        });
        
        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || '处理请求失败');
        }
        
        const task = await response.json();
        state.taskId = task.task_id;
        
        // Poll for progress
        await pollTaskProgress(task.task_id);
        
    } catch (error) {
        updateStatus('错误: ' + error.message, 'error');
        state.isProcessing = false;
        elements.startProcessBtn.disabled = false;
    }
}

async function pollTaskProgress(taskId) {
    updateStatus('正在处理...', 'processing');
    
    const pollInterval = setInterval(async () => {
        try {
            const response = await fetch(`/api/v1/task/${taskId}`);
            if (!response.ok) {
                clearInterval(pollInterval);
                updateStatus('获取进度失败', 'error');
                state.isProcessing = false;
                elements.startProcessBtn.disabled = false;
                return;
            }
            
            const task = await response.json();
            updateProgress(task.progress, task.extracted_frames, task.total_frames);
            
            if (task.status === 'completed') {
                clearInterval(pollInterval);
                updateStatus('处理完成!', 'completed');
                elements.downloadAllBtn.disabled = false;
                state.isProcessing = false;
                elements.startProcessBtn.disabled = false;
                
                // Load all frames
                await loadFrames(taskId);
                
            } else if (task.status === 'error') {
                clearInterval(pollInterval);
                updateStatus('处理出错: ' + (task.error_message || '未知错误'), 'error');
                state.isProcessing = false;
                elements.startProcessBtn.disabled = false;
            }
            
        } catch (error) {
            clearInterval(pollInterval);
            updateStatus('网络错误', 'error');
            state.isProcessing = false;
            elements.startProcessBtn.disabled = false;
        }
    }, 500);
}

async function loadFrames(taskId) {
    try {
        const response = await fetch(`/api/v1/task/${taskId}/frames`);
        if (response.ok) {
            const data = await response.json();
            elements.previewGrid.innerHTML = '';
            data.frames.forEach((frame, index) => {
                addFramePreview(frame.path, frame.filename, index + 1);
            });
        }
    } catch (error) {
        console.error('Failed to load frames:', error);
    }
}

function addFramePreview(path, filename, index) {
    const frameNumber = index || elements.previewGrid.children.length + 1;
    
    const item = document.createElement('div');
    item.className = 'preview-item';
    item.innerHTML = `
        <img src="${path}" alt="Frame ${frameNumber}" loading="lazy">
        <div class="frame-number">#${frameNumber} - ${filename || ''}</div>
    `;
    
    item.addEventListener('click', () => openModal(path, filename, frameNumber));
    elements.previewGrid.appendChild(item);
    
    // Update frame count
    elements.frameCount.textContent = `(${elements.previewGrid.children.length} 张)`;
    
    // Scroll to new frame
    item.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

function updateProgress(percent, extracted, total) {
    elements.processProgressFill.style.width = percent + '%';
    elements.progressText.textContent = Math.round(percent) + '%';
    elements.framesText.textContent = `${extracted} / ${total} 帧`;
}

function updateStatus(text, status) {
    elements.statusText.textContent = text;
    elements.statusText.className = 'status-text ' + status;
}

// Modal
function openModal(path, filename, frameNumber) {
    elements.modalImage.src = path;
    elements.modalInfo.textContent = `帧 #${frameNumber} - ${filename}`;
    elements.imageModal.classList.remove('hidden');
}

function closeModal() {
    elements.imageModal.classList.add('hidden');
    elements.modalImage.src = '';
}

// Download
async function downloadAllFrames() {
    if (!state.taskId) return;
    
    // For now, open the frames list
    const response = await fetch(`/api/v1/task/${state.taskId}/frames`);
    if (response.ok) {
        const data = await response.json();
        
        // Create a simple download list
        const downloadLinks = data.frames.map(f => f.path);
        
        // Download each frame
        for (const link of downloadLinks) {
            const a = document.createElement('a');
            a.href = link;
            a.download = link.split('/').pop();
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            await new Promise(r => setTimeout(r, 100)); // Small delay between downloads
        }
    }
}

// Reset
function resetAll() {
    // Close WebSocket
    if (state.websocket) {
        state.websocket.close();
        state.websocket = null;
    }
    
    // Reset state
    state.fileId = null;
    state.taskId = null;
    state.isProcessing = false;
    
    // Reset UI
    elements.uploadProgress.classList.add('hidden');
    elements.uploadResult.classList.add('hidden');
    elements.configSection.classList.add('hidden');
    elements.progressSection.classList.add('hidden');
    elements.previewSection.classList.add('hidden');
    elements.infoSection.classList.add('hidden');
    
    elements.previewGrid.innerHTML = '';
    elements.videoFile.value = '';
    elements.startProcessBtn.disabled = false;
    elements.downloadAllBtn.disabled = true;
    
    updateProgress(0, 0, 0);
    updateStatus('准备中...', '');
}

// Utility functions
function formatFileSize(bytes) {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
}

function formatDuration(seconds) {
    const h = Math.floor(seconds / 3600);
    const m = Math.floor((seconds % 3600) / 60);
    const s = Math.floor(seconds % 60);
    
    if (h > 0) {
        return `${h}:${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
    }
    return `${m}:${s.toString().padStart(2, '0')}`;
}
