let selectedFile = null;
let pollingInterval = null;

const API_BASE = '';

function formatFileSize(bytes) {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
}

function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.textContent = message;
    container.appendChild(toast);

    setTimeout(() => {
        toast.style.animation = 'slideIn 0.3s ease reverse';
        setTimeout(() => toast.remove(), 300);
    }, 3000);
}

function handleDragOver(event) {
    event.preventDefault();
    event.stopPropagation();
    const dropArea = document.getElementById('drop-area');
    dropArea.classList.add('drag-over');
}

function handleDragLeave(event) {
    event.preventDefault();
    event.stopPropagation();
    const dropArea = document.getElementById('drop-area');
    dropArea.classList.remove('drag-over');
}

function handleDrop(event) {
    event.preventDefault();
    event.stopPropagation();
    const dropArea = document.getElementById('drop-area');
    dropArea.classList.remove('drag-over');

    const files = event.dataTransfer.files;
    if (files.length > 0) {
        processFile(files[0]);
    }
}

function handleFileSelect(event) {
    const files = event.target.files;
    if (files.length > 0) {
        processFile(files[0]);
    }
}

function processFile(file) {
    const errorMessage = document.getElementById('upload-error');
    errorMessage.style.display = 'none';

    const fileExt = file.name.split('.').pop().toLowerCase();
    if (fileExt !== 'pdf') {
        errorMessage.textContent = `不支持的文件格式 '.${fileExt}'，仅支持 PDF 文件`;
        errorMessage.style.display = 'block';
        showToast('不支持的文件格式，仅支持 PDF 文件', 'error');
        return;
    }

    const maxSize = 50 * 1024 * 1024;
    if (file.size > maxSize) {
        errorMessage.textContent = '文件大小超过限制 (最大 50MB)';
        errorMessage.style.display = 'block';
        showToast('文件大小超过限制 (最大 50MB)', 'error');
        return;
    }

    selectedFile = file;
    showSelectedFile(file);
    enableUploadButton();
}

function showSelectedFile(file) {
    const dropContent = document.querySelector('.drop-content');
    const fileInfo = document.getElementById('selected-file-info');
    const filename = document.getElementById('selected-filename');
    const filesize = document.getElementById('selected-filesize');

    dropContent.style.display = 'none';
    fileInfo.style.display = 'flex';
    filename.textContent = file.name;
    filesize.textContent = formatFileSize(file.size);
}

function clearSelectedFile() {
    selectedFile = null;
    const dropContent = document.querySelector('.drop-content');
    const fileInfo = document.getElementById('selected-file-info');
    const fileInput = document.getElementById('file-input');

    dropContent.style.display = 'flex';
    fileInfo.style.display = 'none';
    fileInput.value = '';
    disableUploadButton();

    const errorMessage = document.getElementById('upload-error');
    const successMessage = document.getElementById('upload-success');
    errorMessage.style.display = 'none';
    successMessage.style.display = 'none';
}

function enableUploadButton() {
    const uploadBtn = document.getElementById('upload-btn');
    uploadBtn.disabled = false;
}

function disableUploadButton() {
    const uploadBtn = document.getElementById('upload-btn');
    uploadBtn.disabled = true;
}

function showUploadLoading() {
    const uploadBtn = document.getElementById('upload-btn');
    const btnText = uploadBtn.querySelector('.btn-text');
    const btnLoading = uploadBtn.querySelector('.btn-loading');

    uploadBtn.disabled = true;
    btnText.style.display = 'none';
    btnLoading.style.display = 'flex';
}

function hideUploadLoading() {
    const uploadBtn = document.getElementById('upload-btn');
    const btnText = uploadBtn.querySelector('.btn-text');
    const btnLoading = uploadBtn.querySelector('.btn-loading');

    uploadBtn.disabled = !selectedFile;
    btnText.style.display = 'inline';
    btnLoading.style.display = 'none';
}

async function uploadFile(event) {
    event.preventDefault();

    if (!selectedFile) {
        showToast('请先选择文件', 'error');
        return;
    }

    const formData = new FormData();
    formData.append('file', selectedFile);

    const taskName = document.getElementById('task-name').value;
    if (taskName.trim()) {
        formData.append('task_name', taskName.trim());
    }

    const errorMessage = document.getElementById('upload-error');
    const successMessage = document.getElementById('upload-success');
    errorMessage.style.display = 'none';
    successMessage.style.display = 'none';

    showUploadLoading();

    try {
        const response = await fetch(`${API_BASE}/api/upload`, {
            method: 'POST',
            body: formData,
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || '上传失败');
        }

        successMessage.textContent = '文件上传成功，开始转换...';
        successMessage.style.display = 'block';
        showToast('文件上传成功，开始转换', 'success');

        clearSelectedFile();
        document.getElementById('task-name').value = '';

        await loadTasks();
        startPolling();

    } catch (error) {
        errorMessage.textContent = error.message || '上传失败，请重试';
        errorMessage.style.display = 'block';
        showToast(error.message || '上传失败', 'error');
    } finally {
        hideUploadLoading();
    }
}

async function loadTasks() {
    try {
        const response = await fetch(`${API_BASE}/api/tasks`);
        const tasks = await response.json();

        renderTasks(tasks);

        const hasProcessing = tasks.some(t => 
            t.status === 'pending' || t.status === 'processing'
        );

        if (hasProcessing && !pollingInterval) {
            startPolling();
        } else if (!hasProcessing && pollingInterval) {
            stopPolling();
        }

    } catch (error) {
        console.error('加载任务列表失败:', error);
        showToast('加载任务列表失败', 'error');
    }
}

function renderTasks(tasks) {
    const tasksEmpty = document.getElementById('tasks-empty');
    const tasksList = document.getElementById('tasks-list');

    if (tasks.length === 0) {
        tasksEmpty.style.display = 'flex';
        tasksList.style.display = 'none';
        return;
    }

    tasksEmpty.style.display = 'none';
    tasksList.style.display = 'flex';

    tasksList.innerHTML = tasks.map(task => renderTaskItem(task)).join('');
}

function renderTaskItem(task) {
    const statusConfig = {
        pending: { text: '等待中', class: 'status-pending' },
        processing: { text: '处理中', class: 'status-processing' },
        completed: { text: '已完成', class: 'status-completed' },
        failed: { text: '失败', class: 'status-failed' },
    };

    const status = statusConfig[task.status] || statusConfig.pending;
    const hasDownload = task.status === 'completed' && task.download_url;
    const hasError = task.status === 'failed' && task.error_message;

    return `
        <div class="task-item" data-id="${task.id}">
            <div class="task-icon">📄</div>
            <div class="task-info">
                <div class="task-field">
                    <span class="task-label">文件名</span>
                    <span class="task-value" title="${escapeHtml(task.filename)}">${escapeHtml(task.filename)}</span>
                </div>
                <div class="task-field">
                    <span class="task-label">任务名称</span>
                    <span class="task-value" title="${escapeHtml(task.task_name)}">${escapeHtml(task.task_name)}</span>
                </div>
                <div class="task-field">
                    <span class="task-label">状态</span>
                    <span class="task-status ${status.class}">${status.text}</span>
                    ${hasError ? `<div class="error-detail" title="${escapeHtml(task.error_message)}">${escapeHtml(task.error_message)}</div>` : ''}
                </div>
                <div class="task-field">
                    <span class="task-label">创建时间</span>
                    <span class="task-value">${task.created_at}</span>
                </div>
                ${task.completed_at ? `
                <div class="task-field">
                    <span class="task-label">完成时间</span>
                    <span class="task-value">${task.completed_at}</span>
                </div>
                ` : ''}
            </div>
            <div class="task-actions">
                ${hasDownload ? `
                    <button 
                        class="action-btn download-btn"
                        onclick="downloadFile('${task.id}', '${escapeHtml(task.filename)}')"
                    >
                        下载
                    </button>
                ` : ''}
                <button 
                    class="action-btn delete-btn"
                    onclick="deleteTask('${task.id}')"
                >
                    删除
                </button>
            </div>
        </div>
    `;
}

function escapeHtml(text) {
    if (!text) return '';
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

async function downloadFile(taskId, filename) {
    try {
        const link = document.createElement('a');
        link.href = `${API_BASE}/api/download/${taskId}`;
        link.download = filename.replace('.pdf', '.docx');
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        showToast('开始下载', 'success');
    } catch (error) {
        console.error('下载失败:', error);
        showToast('下载失败', 'error');
    }
}

async function deleteTask(taskId) {
    if (!confirm('确定要删除此任务吗？')) {
        return;
    }

    try {
        const response = await fetch(`${API_BASE}/api/tasks/${taskId}`, {
            method: 'DELETE',
        });

        if (!response.ok) {
            const data = await response.json();
            throw new Error(data.detail || '删除失败');
        }

        showToast('任务已删除', 'success');
        await loadTasks();

    } catch (error) {
        console.error('删除任务失败:', error);
        showToast(error.message || '删除失败', 'error');
    }
}

function startPolling() {
    if (pollingInterval) {
        clearInterval(pollingInterval);
    }
    pollingInterval = setInterval(loadTasks, 2000);
}

function stopPolling() {
    if (pollingInterval) {
        clearInterval(pollingInterval);
        pollingInterval = null;
    }
}

document.addEventListener('DOMContentLoaded', () => {
    const uploadForm = document.getElementById('upload-form');
    uploadForm.addEventListener('submit', uploadFile);

    const dropArea = document.getElementById('drop-area');
    dropArea.addEventListener('click', (e) => {
        if (e.target === dropArea || e.target.closest('.drop-content')) {
            document.getElementById('file-input').click();
        }
    });

    loadTasks();
});
