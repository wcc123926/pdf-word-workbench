import asyncio
import os
import uuid
import zipfile
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from fastapi import (
    FastAPI,
    File,
    Form,
    HTTPException,
    UploadFile,
    BackgroundTasks,
    Query,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.config import (
    ALLOWED_EXTENSIONS,
    MAX_FILE_SIZE,
    OUTPUT_DIR,
    UPLOAD_DIR,
    BASE_DIR,
    DATA_DIR,
)
from backend.converter import pdf_converter
from backend.models import (
    ConversionTask,
    TaskResponse,
    TaskStatus,
    Batch,
    BatchResponse,
    BatchUploadResponse,
    BatchStatus,
    QualityStatus,
    QualityStatusUpdate,
)
from backend.storage import task_storage

app = FastAPI(title="PDF 转 Word 工作台")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = BASE_DIR / "frontend"
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


async def process_conversion(task_id: uuid.UUID) -> None:
    task = await task_storage.get_task_by_id(task_id)
    if not task:
        return

    try:
        await task_storage.update_task_status(task_id, TaskStatus.PROCESSING)

        input_filename = task.output_file
        if input_filename is None:
            raise ValueError("输入文件名为空")

        output_filename = f"{task_id}.docx"

        result = await pdf_converter.convert(
            input_filename=input_filename,
            output_filename=output_filename,
        )
        output_filename, output_path, page_count, text_summary = result

        await task_storage.update_task_status(
            task_id,
            TaskStatus.COMPLETED,
            output_file=output_filename,
            page_count=page_count,
            text_summary=text_summary,
        )

    except Exception as e:
        error_msg = str(e)
        if not error_msg:
            error_msg = "未知错误"
        await task_storage.update_task_status(
                task_id,
                TaskStatus.FAILED,
                error_message=error_msg,
            )

    if task.batch_id:
        await task_storage.update_batch_status(task.batch_id)


async def process_batch_conversions(task_ids: List[uuid.UUID]) -> None:
    for task_id in task_ids:
        await process_conversion(task_id)


@app.get("/", response_class=HTMLResponse)
async def index():
    index_path = FRONTEND_DIR / "index.html"
    if index_path.exists():
        return HTMLResponse(content=index_path.read_text(encoding="utf-8"))
    return HTMLResponse(content="<h1>PDF 转 Word 工作台</h1><p>前端页面加载中...</p>")


@app.get("/api/batches", response_model=List[BatchResponse])
async def get_batches():
    batches = await task_storage.get_all_batches()
    return [BatchResponse.from_batch(batch) for batch in batches]


@app.get("/api/batches/{batch_id}", response_model=BatchResponse)
async def get_batch(batch_id: str):
    try:
        batch_uuid = uuid.UUID(batch_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的批次 ID 格式")

    batch = await task_storage.get_batch_by_id(batch_uuid)
    if not batch:
        raise HTTPException(status_code=404, detail="批次不存在")

    return BatchResponse.from_batch(batch)


@app.get("/api/batches/{batch_id}/tasks", response_model=List[TaskResponse])
async def get_batch_tasks(batch_id: str):
    try:
        batch_uuid = uuid.UUID(batch_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的批次 ID 格式")

    tasks = await task_storage.get_tasks_by_batch(batch_uuid)
    return [TaskResponse.from_task(task) for task in tasks]


@app.get("/api/tasks", response_model=List[TaskResponse])
async def get_tasks(
    batch_id: Optional[str] = Query(None, description="按批次 ID 筛选"),
    status: Optional[TaskStatus] = Query(None, description="按状态筛选"),
    filename: Optional[str] = Query(None, description="按文件名关键词筛选"),
):
    batch_uuid = None
    if batch_id:
        try:
            batch_uuid = uuid.UUID(batch_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="无效的批次 ID 格式")

    tasks = await task_storage.get_tasks_by_filter(
        batch_id=batch_uuid,
        status=status,
        filename_contains=filename,
    )
    return [TaskResponse.from_task(task) for task in tasks]


@app.get("/api/tasks/{task_id}", response_model=TaskResponse)
async def get_task(task_id: str):
    try:
        task_uuid = uuid.UUID(task_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的任务 ID 格式")

    task = await task_storage.get_task_by_id(task_uuid)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")

    return TaskResponse.from_task(task)


@app.post("/api/upload", response_model=TaskResponse)
async def upload_file(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    task_name: Optional[str] = Form(None),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="未提供文件名")

    file_ext = Path(file.filename).suffix.lower()
    if file_ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件格式 '{file_ext}'，仅支持 PDF 文件",
        )

    file.file.seek(0, os.SEEK_END)
    file_size = file.file.tell()
    file.file.seek(0)

    if file_size > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=400,
            detail=f"文件大小超过限制 ({MAX_FILE_SIZE / 1024 / 1024:.0f}MB)",
        )

    task_id = uuid.uuid4()
    saved_filename = f"{task_id}{file_ext}"
    save_path = UPLOAD_DIR / saved_filename

    try:
        content = await file.read()
        with open(save_path, "wb") as f:
            f.write(content)
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"文件保存失败: {str(e)}",
        )

    actual_task_name = task_name or Path(file.filename).stem

    task = ConversionTask(
        id=task_id,
        filename=file.filename,
        task_name=actual_task_name,
        output_file=saved_filename,
    )

    await task_storage.save_task(task)

    background_tasks.add_task(process_conversion, task_id)

    return TaskResponse.from_task(task)


@app.post("/api/batch/upload", response_model=BatchUploadResponse)
async def upload_batch(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    batch_name: Optional[str] = Form(None),
):
    if not files:
        raise HTTPException(status_code=400, detail="未选择文件")

    for file in files:
        if not file.filename:
            raise HTTPException(status_code=400, detail="存在无效文件")

        file_ext = Path(file.filename).suffix.lower()
        if file_ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"不支持的文件格式 '{file_ext}'，仅支持 PDF 文件",
            )

    batch_id = uuid.uuid4()
    actual_batch_name = batch_name or f"批量转换 {datetime.now().strftime('%Y-%m-%d %H:%M')}"

    batch = Batch(
        id=batch_id,
        name=actual_batch_name,
        status=BatchStatus.PENDING,
        total_count=len(files),
    )

    await task_storage.save_batch(batch)

    task_ids: List[uuid.UUID] = []
    tasks: List[TaskResponse] = []

    for file in files:
        task_id = uuid.uuid4()
        file_ext = Path(file.filename).suffix.lower()
        saved_filename = f"{task_id}{file_ext}"
        save_path = UPLOAD_DIR / saved_filename

        file.file.seek(0, os.SEEK_END)
        file_size = file.file.tell()
        file.file.seek(0)

        if file_size > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=400,
                detail=f"文件 '{file.filename}' 大小超过限制 ({MAX_FILE_SIZE / 1024 / 1024:.0f}MB)",
            )

        try:
            content = await file.read()
            with open(save_path, "wb") as f:
                f.write(content)
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"文件保存失败: {str(e)}",
            )

        task = ConversionTask(
            id=task_id,
            filename=file.filename,
            task_name=Path(file.filename).stem,
            output_file=saved_filename,
            batch_id=batch_id,
        )

        await task_storage.save_task(task)
        task_ids.append(task_id)
        tasks.append(TaskResponse.from_task(task))

    await task_storage.update_batch_status(batch_id)

    background_tasks.add_task(process_batch_conversions, task_ids)

    return BatchUploadResponse(
        batch=BatchResponse.from_batch(await task_storage.get_batch_by_id(batch_id)),
        tasks=tasks,
    )


@app.get("/api/download/{task_id}")
async def download_file(task_id: str):
    try:
        task_uuid = uuid.UUID(task_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的任务 ID 格式")

    task = await task_storage.get_task_by_id(task_uuid)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")

    if task.status != TaskStatus.COMPLETED or not task.output_file:
        raise HTTPException(status_code=400, detail="文件尚未转换完成或转换失败")

    output_path = OUTPUT_DIR / task.output_file
    if not output_path.exists():
        raise HTTPException(status_code=404, detail="输出文件不存在")

    original_stem = Path(task.filename).stem
    download_filename = f"{original_stem}.docx"

    return FileResponse(
        path=str(output_path),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=download_filename,
    )


@app.get("/api/batches/{batch_id}/download-all")
async def download_batch_all(batch_id: str):
    try:
        batch_uuid = uuid.UUID(batch_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的批次 ID 格式")

    tasks = await task_storage.get_tasks_by_batch(batch_uuid)
    completed_tasks = [t for t in tasks if t.status == TaskStatus.COMPLETED and t.output_file]

    if not completed_tasks:
        raise HTTPException(status_code=400, detail="该批次没有成功转换的文件")

    batch = await task_storage.get_batch_by_id(batch_uuid)
    batch_name = batch.name if batch else f"批次_{batch_id}"

    zip_filename = f"{batch_name.replace(' ', '_')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
    zip_path = DATA_DIR / zip_filename

    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for task in completed_tasks:
            output_path = OUTPUT_DIR / task.output_file
            if output_path.exists():
                original_stem = Path(task.filename).stem
                zip_entry_name = f"{original_stem}.docx"
                zf.write(output_path, zip_entry_name)

    return FileResponse(
        path=str(zip_path),
        media_type="application/zip",
        filename=f"{batch_name}.zip",
    )


@app.delete("/api/tasks/{task_id}")
async def delete_task(task_id: str):
    try:
        task_uuid = uuid.UUID(task_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的任务 ID 格式")

    task = await task_storage.get_task_by_id(task_uuid)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")

    input_pdf = UPLOAD_DIR / f"{task_id}.pdf"
    if input_pdf.exists():
        input_pdf.unlink()

    output_docx = OUTPUT_DIR / f"{task_id}.docx"
    if output_docx.exists():
        output_docx.unlink()

    batch_id = task.batch_id

    await task_storage.delete_task(task_uuid)

    if batch_id:
        await task_storage.update_batch_status(batch_id)

    return JSONResponse(content={"message": "任务已删除"}, status_code=200)


@app.delete("/api/batches/{batch_id}")
async def delete_batch(batch_id: str):
    try:
        batch_uuid = uuid.UUID(batch_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的批次 ID 格式")

    batch = await task_storage.get_batch_by_id(batch_uuid)
    if not batch:
        raise HTTPException(status_code=404, detail="批次不存在")

    tasks = await task_storage.get_tasks_by_batch(batch_uuid)

    for task in tasks:
        input_pdf = UPLOAD_DIR / f"{task.id}.pdf"
        if input_pdf.exists():
            input_pdf.unlink()

        output_docx = OUTPUT_DIR / f"{task.id}.docx"
        if output_docx.exists():
            output_docx.unlink()

        await task_storage.delete_task(task.id)

    await task_storage.delete_batch(batch_uuid)

    return JSONResponse(content={"message": "批次及所有任务已删除"}, status_code=200)


@app.put("/api/tasks/{task_id}/quality", response_model=TaskResponse)
async def update_task_quality(task_id: str, update_data: QualityStatusUpdate):
    try:
        task_uuid = uuid.UUID(task_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的任务 ID 格式")

    task = await task_storage.get_task_by_id(task_uuid)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")

    updated_task = await task_storage.update_task_quality(
        task_uuid,
        update_data.quality_status,
        update_data.quality_note,
    )

    if task.batch_id:
        await task_storage.update_batch_status(task.batch_id)

    return TaskResponse.from_task(updated_task)
