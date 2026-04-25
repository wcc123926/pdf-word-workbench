import asyncio
import os
import uuid
from pathlib import Path
from typing import List, Optional

from fastapi import (
    FastAPI,
    File,
    Form,
    HTTPException,
    UploadFile,
    BackgroundTasks,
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
)
from backend.converter import pdf_converter
from backend.models import ConversionTask, TaskResponse, TaskStatus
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
    task = await task_storage.get_by_id(task_id)
    if not task:
        return

    try:
        await task_storage.update_status(task_id, TaskStatus.PROCESSING)

        input_filename = task.output_file
        if input_filename is None:
            raise ValueError("输入文件名为空")

        output_filename = f"{task_id}.docx"

        await pdf_converter.convert(
            input_filename=input_filename,
            output_filename=output_filename,
        )

        await task_storage.update_status(
            task_id,
            TaskStatus.COMPLETED,
            output_file=output_filename,
        )

    except Exception as e:
        error_msg = str(e)
        if not error_msg:
            error_msg = "未知错误"
        await task_storage.update_status(
                task_id,
                TaskStatus.FAILED,
                error_message=error_msg,
            )


@app.get("/", response_class=HTMLResponse)
async def index():
    index_path = FRONTEND_DIR / "index.html"
    if index_path.exists():
        return HTMLResponse(content=index_path.read_text(encoding="utf-8"))
    return HTMLResponse(content="<h1>PDF 转 Word 工作台</h1><p>前端页面加载中...</p>")


@app.get("/api/tasks", response_model=List[TaskResponse])
async def get_tasks():
    tasks = await task_storage.get_all()
    return [TaskResponse.from_task(task) for task in tasks]


@app.get("/api/tasks/{task_id}", response_model=TaskResponse)
async def get_task(task_id: str):
    try:
        task_uuid = uuid.UUID(task_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的任务 ID 格式")

    task = await task_storage.get_by_id(task_uuid)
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

    await task_storage.save(task)

    background_tasks.add_task(process_conversion, task_id)

    return TaskResponse.from_task(task)


@app.get("/api/download/{task_id}")
async def download_file(task_id: str):
    try:
        task_uuid = uuid.UUID(task_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的任务 ID 格式")

    task = await task_storage.get_by_id(task_uuid)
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


@app.delete("/api/tasks/{task_id}")
async def delete_task(task_id: str):
    try:
        task_uuid = uuid.UUID(task_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的任务 ID 格式")

    task = await task_storage.get_by_id(task_uuid)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")

    if task.output_file:
        input_path = UPLOAD_DIR / task.output_file
        if input_path.exists():
            input_path.unlink()

    output_path = OUTPUT_DIR / f"{task_id}.docx"
    if output_path.exists():
        output_path.unlink()

    await task_storage.delete(task_uuid)

    return JSONResponse(content={"message": "任务已删除"}, status_code=200)
