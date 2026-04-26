let selectedFiles = [];
let pollingInterval = null;
let currentBatchId = null;
let currentTaskId = null;
let allBatches = [];
let allTasks = [];
let currentTab = 'batches';
let selectedQualityStatus = null;
let taskDetailFromBatchId = null;

const API_BASE = '';

function getQualityStatusConfig(status) {
    const config = {
        available: { text: '可用', class: 'quality-available', icon: '✅' },
        needs_review: { text: '需复查', class: 'quality-review', icon: '⚠️' },
        failed: { text: '转换失败', class: 'quality-failed', icon: '❌' },
        not_marked: { text: '未标记', class: 'quality-not-marked', icon: '📝' },
    };
    return config[status] || config.not_marked;
}

function formatFileSize(bytes) {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
}

function escapeHtml(text) {
    if (!text) return '';
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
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

function switchTab(tab) {
    currentTab = tab;
    
    document.querySelectorAll('.tab-btn').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.tab === tab);
    });
    
    document.querySelectorAll('.tab-content').forEach(content => {
        content.style.display = 'none';
    });
    document.getElementById(`tab-${tab}`).style.display = 'block';
    
    if (tab === 'batches') {
        loadBatches();
    } else {
        loadTaskBatchOptions();
        applyTaskFilter();
    }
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
        processFiles(Array.from(files));
    }
}

function handleFileSelect(event) {
    const files = event.target.files;
    if (files.length > 0) {
        processFiles(Array.from(files));
    }
}

function processFiles(files) {
    const errorMessage = document.getElementById('upload-error');
    errorMessage.style.display = 'none';

    const maxSize = 50 * 1024 * 1024;
    const validFiles = [];
    const invalidFiles = [];

    for (const file of files) {
        const fileExt = file.name.split('.').pop().toLowerCase();
        if (fileExt !== 'pdf') {
            invalidFiles.push(file.name);
            continue;
        }
        if (file.size > maxSize) {
            invalidFiles.push(`${file.name} (超过大小限制)`);
            continue;
        }
        validFiles.push(file);
    }

    if (invalidFiles.length > 0) {
        errorMessage.textContent = `以下文件无效: ${invalidFiles.join(', ')}`;
        errorMessage.style.display = 'block';
        showToast('存在无效文件', 'error');
    }

    if (validFiles.length > 0) {
        const existingNames = selectedFiles.map(f => f.name);
        const newFiles = validFiles.filter(f => !existingNames.includes(f.name));
        selectedFiles = [...selectedFiles, ...newFiles];
        renderSelectedFiles();
        updateUploadButton();
        
        if (newFiles.length > 0) {
            showToast(`已添加 ${newFiles.length} 个文件`, 'success');
        }
    }
}

function renderSelectedFiles() {
    const container = document.getElementById('selected-files-container');
    const list = document.getElementById('selected-files-list');
    
    if (selectedFiles.length === 0) {
        container.style.display = 'none';
        return;
    }
    
    container.style.display = 'block';
    list.innerHTML = selectedFiles.map((file, index) => `
        <div class="selected-file-item">
            <div class="file-icon">📄</div>
            <div class="file-details">
                <span class="filename" title="${escapeHtml(file.name)}">${escapeHtml(file.name)}</span>
                <span class="filesize">${formatFileSize(file.size)}</span>
            </div>
            <button 
                type="button" 
                class="remove-file-btn"
                onclick="removeFile(${index})"
            >
                ✕
            </button>
        </div>
    `).join('');
}

function removeFile(index) {
    selectedFiles.splice(index, 1);
    renderSelectedFiles();
    updateUploadButton();
}

function clearAllFiles() {
    selectedFiles = [];
    renderSelectedFiles();
    updateUploadButton();
    document.getElementById('file-input').value = '';
}

function updateUploadButton() {
    const uploadBtn = document.getElementById('upload-btn');
    uploadBtn.disabled = selectedFiles.length === 0;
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

    uploadBtn.disabled = selectedFiles.length === 0;
    btnText.style.display = 'inline';
    btnLoading.style.display = 'none';
}

async function uploadFiles(event) {
    event.preventDefault();

    if (selectedFiles.length === 0) {
        showToast('请先选择文件', 'error');
        return;
    }

    const formData = new FormData();
    for (const file of selectedFiles) {
        formData.append('files', file);
    }

    const batchName = document.getElementById('batch-name').value;
    if (batchName.trim()) {
        formData.append('batch_name', batchName.trim());
    }

    const errorMessage = document.getElementById('upload-error');
    const successMessage = document.getElementById('upload-success');
    errorMessage.style.display = 'none';
    successMessage.style.display = 'none';

    showUploadLoading();

    try {
        const response = await fetch(`${API_BASE}/api/batch/upload`, {
            method: 'POST',
            body: formData,
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || '上传失败');
        }

        successMessage.textContent = `成功创建批次，共 ${data.tasks.length} 个文件`;
        successMessage.style.display = 'block';
        showToast(`批次创建成功，共 ${data.tasks.length} 个文件`, 'success');

        clearAllFiles();
        document.getElementById('batch-name').value = '';

        currentBatchId = data.batch.id;
        await loadBatches();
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

async function loadBatches() {
    try {
        const response = await fetch(`${API_BASE}/api/batches`);
        allBatches = await response.json();

        renderBatches();

        const hasProcessing = allBatches.some(b => 
            b.status === 'pending' || b.status === 'processing'
        );

        if (hasProcessing && !pollingInterval) {
            startPolling();
        } else if (!hasProcessing && pollingInterval) {
            stopPolling();
        }

    } catch (error) {
        console.error('加载批次列表失败:', error);
        showToast('加载批次列表失败', 'error');
    }
}

async function loadTaskBatchOptions() {
    try {
        const response = await fetch(`${API_BASE}/api/batches`);
        const batches = await response.json();

        const select = document.getElementById('task-batch-filter');
        select.innerHTML = '<option value="">全部批次</option>';
        
        batches.forEach(batch => {
            const option = document.createElement('option');
            option.value = batch.id;
            option.textContent = batch.name;
            select.appendChild(option);
        });

    } catch (error) {
        console.error('加载批次选项失败:', error);
    }
}

function applyBatchFilter() {
    const searchText = document.getElementById('batch-search').value.toLowerCase();
    const filteredBatches = allBatches.filter(batch => 
        batch.name.toLowerCase().includes(searchText)
    );
    renderBatches(filteredBatches);
}

function applyTaskFilter() {
    const batchId = document.getElementById('task-batch-filter').value;
    const status = document.getElementById('task-status-filter').value;
    const searchText = document.getElementById('task-search').value.toLowerCase();

    loadTasksWithFilters(batchId || null, status || null, searchText || null);
}

async function loadTasksWithFilters(batchId, status, filename) {
    try {
        let url = `${API_BASE}/api/tasks?`;
        const params = [];
        if (batchId) params.push(`batch_id=${encodeURIComponent(batchId)}`);
        if (status) params.push(`status=${encodeURIComponent(status)}`);
        if (filename) params.push(`filename=${encodeURIComponent(filename)}`);
        
        if (params.length > 0) {
            url += params.join('&');
        }

        const response = await fetch(url);
        allTasks = await response.json();

        renderTasks(allTasks);

        const hasProcessing = allTasks.some(t => 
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

async function loadTasks() {
    await loadTasksWithFilters(null, null, null);
}

function renderBatches(batches = null) {
    const batchesEmpty = document.getElementById('batches-empty');
    const batchesList = document.getElementById('batches-list');
    const displayBatches = batches || allBatches;

    if (displayBatches.length === 0) {
        batchesEmpty.style.display = 'flex';
        batchesList.style.display = 'none';
        return;
    }

    batchesEmpty.style.display = 'none';
    batchesList.style.display = 'flex';

    batchesList.innerHTML = displayBatches.map(batch => renderBatchItem(batch)).join('');
}

function renderBatchItem(batch) {
    const statusConfig = {
        pending: { text: '等待中', class: 'status-pending' },
        processing: { text: '处理中', class: 'status-processing' },
        completed: { text: '已完成', class: 'status-completed' },
        partial_failed: { text: '部分失败', class: 'status-partial' },
    };

    const status = statusConfig[batch.status] || statusConfig.pending;
    const hasSuccess = batch.success_count > 0;

    const progressPercent = batch.total_count > 0 
        ? Math.round(((batch.success_count + batch.failed_count) / batch.total_count) * 100)
        : 0;

    return `
        <div class="batch-item" onclick="openBatchDetailModal('${batch.id}')">
            <div class="batch-icon">📦</div>
            <div class="batch-info">
                <div class="batch-field">
                    <span class="batch-label">批次名称</span>
                    <span class="batch-value" title="${escapeHtml(batch.name)}">${escapeHtml(batch.name)}</span>
                </div>
                <div class="batch-field">
                    <span class="batch-label">创建时间</span>
                    <span class="batch-value">${batch.created_at}</span>
                </div>
                ${batch.completed_at ? `
                <div class="batch-field">
                    <span class="batch-label">完成时间</span>
                    <span class="batch-value">${batch.completed_at}</span>
                </div>
                ` : ''}
            </div>
            <div class="batch-progress">
                <div class="progress-bar">
                    <div class="progress-fill" style="width: ${progressPercent}%"></div>
                </div>
                <div class="progress-text">
                    ${batch.success_count} 成功 / ${batch.failed_count} 失败 / ${batch.total_count} 总
                </div>
            </div>
            <div class="batch-status">
                <span class="task-status ${status.class}">${status.text}</span>
            </div>
            <div class="batch-actions">
                ${hasSuccess ? `
                    <button 
                        class="action-btn download-btn batch-action-btn"
                        onclick="event.stopPropagation(); downloadBatchAll('${batch.id}', '${escapeHtml(batch.name)}')"
                    >
                        📥 下载全部
                    </button>
                ` : ''}
                <button 
                    class="action-btn delete-btn batch-action-btn"
                    onclick="event.stopPropagation(); deleteBatch('${batch.id}')"
                >
                    🗑️ 删除
                </button>
            </div>
        </div>
    `;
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
    
    const qualityConfig = getQualityStatusConfig(task.quality_status);
    const hasQualityMark = task.quality_status && task.quality_status !== 'not_marked';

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
                    ${hasQualityMark ? `<span class="task-status quality-status ${qualityConfig.class}" title="质量状态: ${qualityConfig.text}">${qualityConfig.icon} ${qualityConfig.text}</span>` : ''}
                    ${hasError ? `<div class="error-detail" title="${escapeHtml(task.error_message)}">${escapeHtml(task.error_message)}</div>` : ''}
                </div>
                ${task.page_count ? `
                <div class="task-field">
                    <span class="task-label">页数</span>
                    <span class="task-value">${task.page_count} 页</span>
                </div>
                ` : ''}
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
                <button 
                    class="action-btn view-btn"
                    onclick="openTaskDetailModal('${task.id}')"
                >
                    🔍 详情
                </button>
                ${hasDownload ? `
                    <button 
                        class="action-btn download-btn"
                        onclick="downloadFile('${task.id}', '${escapeHtml(task.filename)}')"
                    >
                        📥 下载
                    </button>
                ` : ''}
                <button 
                    class="action-btn delete-btn"
                    onclick="deleteTask('${task.id}')"
                >
                    🗑️ 删除
                </button>
            </div>
        </div>
    `;
}

async function openBatchDetailModal(batchId) {
    currentBatchId = batchId;
    
    const batch = allBatches.find(b => b.id === batchId);
    if (!batch) {
        showToast('批次不存在', 'error');
        return;
    }

    try {
        const tasksResponse = await fetch(`${API_BASE}/api/batches/${batchId}/tasks`);
        const tasks = await tasksResponse.json();

        document.getElementById('modal-batch-name').textContent = batch.name;
        
        const statusConfig = {
            pending: { text: '等待中', class: 'status-pending' },
            processing: { text: '处理中', class: 'status-processing' },
            completed: { text: '已完成', class: 'status-completed' },
            partial_failed: { text: '部分失败', class: 'status-partial' },
        };
        const status = statusConfig[batch.status] || statusConfig.pending;

        document.getElementById('modal-batch-stats').innerHTML = `
            <div class="stat-item">
                <span class="stat-label">状态</span>
                <span class="task-status ${status.class}">${status.text}</span>
            </div>
            <div class="stat-item">
                <span class="stat-label">总文件数</span>
                <span class="stat-value">${batch.total_count}</span>
            </div>
            <div class="stat-item stat-success">
                <span class="stat-label">成功</span>
                <span class="stat-value">${batch.success_count}</span>
            </div>
            <div class="stat-item stat-failed">
                <span class="stat-label">失败</span>
                <span class="stat-value">${batch.failed_count}</span>
            </div>
            <div class="stat-item">
                <span class="stat-label">创建时间</span>
                <span class="stat-value">${batch.created_at}</span>
            </div>
            ${batch.completed_at ? `
            <div class="stat-item">
                <span class="stat-label">完成时间</span>
                <span class="stat-value">${batch.completed_at}</span>
            </div>
            ` : ''}
        `;

        document.getElementById('modal-tasks-list').innerHTML = tasks.map(task => renderModalTaskItem(task)).join('');

        const downloadBtn = document.getElementById('modal-download-all');
        if (batch.success_count > 0) {
            downloadBtn.style.display = 'inline-block';
        } else {
            downloadBtn.style.display = 'none';
        }

        document.getElementById('batch-detail-modal').style.display = 'flex';

    } catch (error) {
        console.error('加载批次详情失败:', error);
        showToast('加载批次详情失败', 'error');
    }
}

function renderModalTaskItem(task) {
    const statusConfig = {
        pending: { text: '等待中', class: 'status-pending' },
        processing: { text: '处理中', class: 'status-processing' },
        completed: { text: '已完成', class: 'status-completed' },
        failed: { text: '失败', class: 'status-failed' },
    };

    const status = statusConfig[task.status] || statusConfig.pending;
    const hasDownload = task.status === 'completed' && task.download_url;
    const hasError = task.status === 'failed' && task.error_message;
    
    const qualityConfig = getQualityStatusConfig(task.quality_status);
    const hasQualityMark = task.quality_status && task.quality_status !== 'not_marked';

    return `
        <div class="modal-task-item">
            <div class="modal-task-main" onclick="event.stopPropagation(); openTaskDetailFromBatch('${task.id}');" style="cursor: pointer;">
                <div class="modal-task-icon">📄</div>
                <div class="modal-task-info">
                    <div class="modal-task-name" title="${escapeHtml(task.filename)}">${escapeHtml(task.filename)}</div>
                    <div class="modal-task-meta">
                        <span class="task-status ${status.class}">${status.text}</span>
                        ${hasQualityMark ? `<span class="task-status quality-status ${qualityConfig.class}" title="质量状态: ${qualityConfig.text}">${qualityConfig.icon} ${qualityConfig.text}</span>` : ''}
                        ${task.page_count ? `<span class="task-time">${task.page_count} 页</span>` : ''}
                        <span class="task-time">${task.created_at}</span>
                    </div>
                    ${hasError ? `<div class="error-detail" title="${escapeHtml(task.error_message)}">${escapeHtml(task.error_message)}</div>` : ''}
                </div>
            </div>
            <div class="modal-task-actions">
                ${hasDownload ? `
                    <button 
                        class="action-btn download-btn"
                        onclick="event.stopPropagation(); downloadFile('${task.id}', '${escapeHtml(task.filename)}')"
                    >
                        📥 下载
                    </button>
                ` : ''}
            </div>
        </div>
    `;
}

function openTaskDetailFromBatch(taskId) {
    taskDetailFromBatchId = currentBatchId;
    document.getElementById('batch-detail-modal').style.display = 'none';
    openTaskDetailModal(taskId);
}

function closeBatchDetailModal() {
    document.getElementById('batch-detail-modal').style.display = 'none';
    currentBatchId = null;
}

async function downloadAllFromModal() {
    if (!currentBatchId) return;
    
    const batch = allBatches.find(b => b.id === currentBatchId);
    const batchName = batch ? batch.name : 'batch';
    
    await downloadBatchAll(currentBatchId, batchName);
}

async function deleteBatchFromModal() {
    if (!currentBatchId) return;
    
    if (confirm('确定要删除此批次及其所有任务吗？')) {
        await deleteBatch(currentBatchId);
        closeBatchDetailModal();
    }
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

async function downloadBatchAll(batchId, batchName) {
    try {
        const link = document.createElement('a');
        link.href = `${API_BASE}/api/batches/${batchId}/download-all`;
        link.download = `${batchName}.zip`;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        showToast('开始下载全部成功文件', 'success');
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
        await loadBatches();

    } catch (error) {
        console.error('删除任务失败:', error);
        showToast(error.message || '删除失败', 'error');
    }
}

async function deleteBatch(batchId) {
    if (!confirm('确定要删除此批次及其所有任务吗？')) {
        return;
    }

    try {
        const response = await fetch(`${API_BASE}/api/batches/${batchId}`, {
            method: 'DELETE',
        });

        if (!response.ok) {
            const data = await response.json();
            throw new Error(data.detail || '删除失败');
        }

        showToast('批次及所有任务已删除', 'success');
        await loadBatches();
        await loadTasks();

    } catch (error) {
        console.error('删除批次失败:', error);
        showToast(error.message || '删除失败', 'error');
    }
}

function startPolling() {
    if (pollingInterval) {
        clearInterval(pollingInterval);
    }
    pollingInterval = setInterval(async () => {
        if (currentTab === 'batches') {
            await loadBatches();
        } else {
            applyTaskFilter();
        }
    }, 2000);
}

function stopPolling() {
    if (pollingInterval) {
        clearInterval(pollingInterval);
        pollingInterval = null;
    }
}

async function openTaskDetailModal(taskId) {
    currentTaskId = taskId;
    
    try {
        const response = await fetch(`${API_BASE}/api/tasks/${taskId}`);
        if (!response.ok) {
            throw new Error('获取任务详情失败');
        }
        const task = await response.json();

        document.getElementById('task-detail-name').textContent = task.task_name || task.filename;
        
        const statusConfig = {
            pending: { text: '等待中', class: 'status-pending' },
            processing: { text: '处理中', class: 'status-processing' },
            completed: { text: '已完成', class: 'status-completed' },
            failed: { text: '失败', class: 'status-failed' },
        };
        const status = statusConfig[task.status] || statusConfig.pending;
        
        const qualityConfig = getQualityStatusConfig(task.quality_status);

        document.getElementById('task-detail-info').innerHTML = `
            <div class="stat-item">
                <span class="stat-label">文件名</span>
                <span class="stat-value" title="${escapeHtml(task.filename)}">${escapeHtml(task.filename)}</span>
            </div>
            <div class="stat-item">
                <span class="stat-label">任务状态</span>
                <span class="task-status ${status.class}">${status.text}</span>
            </div>
            ${task.page_count ? `
            <div class="stat-item">
                <span class="stat-label">页数</span>
                <span class="stat-value">${task.page_count} 页</span>
            </div>
            ` : ''}
            <div class="stat-item">
                <span class="stat-label">创建时间</span>
                <span class="stat-value">${task.created_at}</span>
            </div>
            ${task.completed_at ? `
            <div class="stat-item">
                <span class="stat-label">完成时间</span>
                <span class="stat-value">${task.completed_at}</span>
            </div>
            ` : ''}
            ${task.error_message ? `
            <div class="stat-item" style="grid-column: 1 / -1;">
                <span class="stat-label">错误信息</span>
                <span class="stat-value" style="color: #ff4d4f;">${escapeHtml(task.error_message)}</span>
            </div>
            ` : ''}
        `;

        const previewSection = document.getElementById('task-preview-section');
        const pageCountEl = document.getElementById('task-page-count');
        const textSummaryEl = document.getElementById('task-text-summary');
        
        if (task.status === 'completed' && (task.page_count || task.text_summary)) {
            previewSection.style.display = 'block';
            
            pageCountEl.innerHTML = task.page_count 
                ? `<div class="preview-info"><span class="preview-label">总页数:</span> <span class="preview-value">${task.page_count} 页</span></div>`
                : '';
            
            textSummaryEl.innerHTML = task.text_summary 
                ? `<div class="preview-info"><span class="preview-label">文本摘要:</span></div>
                   <div class="summary-content">${escapeHtml(task.text_summary)}</div>`
                : '<div class="preview-info"><span class="preview-label">文本摘要:</span> <span class="preview-value">（无文本内容）</span></div>';
        } else {
            previewSection.style.display = 'none';
        }

        const qualitySection = document.getElementById('task-quality-section');
        if (task.status === 'completed' || task.status === 'failed') {
            qualitySection.style.display = 'block';
            
            selectedQualityStatus = task.quality_status || 'not_marked';
            
            document.querySelectorAll('.quality-btn').forEach(btn => {
                btn.classList.remove('active');
                if (btn.dataset.status === selectedQualityStatus) {
                    btn.classList.add('active');
                }
            });
            
            const noteInput = document.getElementById('quality-note');
            noteInput.value = task.quality_note || '';
            
            const statusDisplay = document.getElementById('quality-status-display');
            if (task.quality_updated_at && task.quality_status !== 'not_marked') {
                statusDisplay.style.display = 'block';
                statusDisplay.innerHTML = `
                    <div class="quality-history">
                        <span class="history-label">上次标记:</span>
                        <span class="task-status quality-status ${qualityConfig.class}">${qualityConfig.icon} ${qualityConfig.text}</span>
                        <span class="history-time">${task.quality_updated_at}</span>
                        ${task.quality_note ? `<div class="history-note">备注: ${escapeHtml(task.quality_note)}</div>` : ''}
                    </div>
                `;
            } else {
                statusDisplay.style.display = 'none';
            }
        } else {
            qualitySection.style.display = 'none';
        }

        const downloadBtn = document.getElementById('task-detail-download');
        if (task.status === 'completed' && task.download_url) {
            downloadBtn.style.display = 'inline-block';
        } else {
            downloadBtn.style.display = 'none';
        }

        document.getElementById('task-detail-modal').style.display = 'flex';

    } catch (error) {
        console.error('加载任务详情失败:', error);
        showToast('加载任务详情失败', 'error');
    }
}

function closeTaskDetailModal() {
    document.getElementById('task-detail-modal').style.display = 'none';
    currentTaskId = null;
    selectedQualityStatus = null;
    
    if (taskDetailFromBatchId) {
        currentBatchId = taskDetailFromBatchId;
        taskDetailFromBatchId = null;
        openBatchDetailModal(currentBatchId);
    }
}

function setQualityStatus(status) {
    selectedQualityStatus = status;
    
    document.querySelectorAll('.quality-btn').forEach(btn => {
        btn.classList.remove('active');
        if (btn.dataset.status === status) {
            btn.classList.add('active');
        }
    });
}

async function saveQualityStatus() {
    if (!currentTaskId) {
        showToast('请先选择任务', 'error');
        return;
    }

    const noteInput = document.getElementById('quality-note');
    const note = noteInput.value.trim() || null;

    try {
        const response = await fetch(`${API_BASE}/api/tasks/${currentTaskId}/quality`, {
            method: 'PUT',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({
                quality_status: selectedQualityStatus || 'not_marked',
                quality_note: note,
            }),
        });

        if (!response.ok) {
            const data = await response.json();
            throw new Error(data.detail || '保存失败');
        }

        const updatedTask = await response.json();
        
        const taskIndex = allTasks.findIndex(t => t.id === currentTaskId);
        if (taskIndex !== -1) {
            allTasks[taskIndex] = updatedTask;
        }

        showToast('质量标记已保存', 'success');

        if (taskDetailFromBatchId) {
            currentBatchId = taskDetailFromBatchId;
            taskDetailFromBatchId = null;
            
            document.getElementById('task-detail-modal').style.display = 'none';
            currentTaskId = null;
            selectedQualityStatus = null;
            
            await loadBatches();
            await openBatchDetailModal(currentBatchId);
        } else {
            await openTaskDetailModal(currentTaskId);
            
            if (currentTab === 'batches') {
                await loadBatches();
            } else {
                await loadTasksWithFilters(
                    document.getElementById('task-batch-filter').value || null,
                    document.getElementById('task-status-filter').value || null,
                    document.getElementById('task-search').value.toLowerCase() || null
                );
            }
        }

    } catch (error) {
        console.error('保存质量状态失败:', error);
        showToast(error.message || '保存失败', 'error');
    }
}

async function downloadTaskFromDetail() {
    if (!currentTaskId) return;
    
    const task = allTasks.find(t => t.id === currentTaskId);
    const filename = task ? task.filename : 'document';
    
    await downloadFile(currentTaskId, filename);
}

async function deleteTaskFromDetail() {
    if (!currentTaskId) return;
    
    if (confirm('确定要删除此任务吗？')) {
        await deleteTask(currentTaskId);
        closeTaskDetailModal();
    }
}

document.addEventListener('DOMContentLoaded', () => {
    const uploadForm = document.getElementById('upload-form');
    uploadForm.addEventListener('submit', uploadFiles);

    const dropArea = document.getElementById('drop-area');
    dropArea.addEventListener('click', (e) => {
        if (e.target === dropArea || e.target.closest('.drop-content')) {
            document.getElementById('file-input').click();
        }
    });

    loadBatches();
    loadTaskBatchOptions();
});
