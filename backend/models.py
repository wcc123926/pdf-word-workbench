from datetime import datetime
from enum import Enum
from typing import Optional, List
from pydantic import BaseModel, Field
from uuid import UUID, uuid4


class TaskStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class QualityStatus(str, Enum):
    AVAILABLE = "available"
    NEEDS_REVIEW = "needs_review"
    FAILED = "failed"
    NOT_MARKED = "not_marked"


class BatchStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    PARTIAL_FAILED = "partial_failed"


class ConversionTask(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    filename: str
    task_name: str
    status: TaskStatus = TaskStatus.PENDING
    created_at: datetime = Field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    output_file: Optional[str] = None
    batch_id: Optional[UUID] = None
    page_count: Optional[int] = None
    text_summary: Optional[str] = None
    quality_status: QualityStatus = QualityStatus.NOT_MARKED
    quality_note: Optional[str] = None
    quality_updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None,
            UUID: lambda v: str(v),
        }


class Batch(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    name: str
    status: BatchStatus = BatchStatus.PENDING
    created_at: datetime = Field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None
    total_count: int = 0
    success_count: int = 0
    failed_count: int = 0

    class Config:
        from_attributes = True
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None,
            UUID: lambda v: str(v),
        }


class TaskResponse(BaseModel):
    id: str
    filename: str
    task_name: str
    status: TaskStatus
    created_at: str
    completed_at: Optional[str] = None
    error_message: Optional[str] = None
    download_url: Optional[str] = None
    batch_id: Optional[str] = None
    page_count: Optional[int] = None
    text_summary: Optional[str] = None
    quality_status: QualityStatus = QualityStatus.NOT_MARKED
    quality_note: Optional[str] = None
    quality_updated_at: Optional[str] = None

    @classmethod
    def from_task(cls, task: ConversionTask) -> "TaskResponse":
        return cls(
            id=str(task.id),
            filename=task.filename,
            task_name=task.task_name,
            status=task.status,
            created_at=task.created_at.strftime("%Y-%m-%d %H:%M:%S") if task.created_at else "",
            completed_at=task.completed_at.strftime("%Y-%m-%d %H:%M:%S") if task.completed_at else None,
            error_message=task.error_message,
            download_url=f"/api/download/{task.id}" if task.status == TaskStatus.COMPLETED and task.output_file else None,
            batch_id=str(task.batch_id) if task.batch_id else None,
            page_count=task.page_count,
            text_summary=task.text_summary,
            quality_status=task.quality_status,
            quality_note=task.quality_note,
            quality_updated_at=task.quality_updated_at.strftime("%Y-%m-%d %H:%M:%S") if task.quality_updated_at else None,
        )


class BatchResponse(BaseModel):
    id: str
    name: str
    status: BatchStatus
    created_at: str
    completed_at: Optional[str] = None
    total_count: int
    success_count: int
    failed_count: int

    @classmethod
    def from_batch(cls, batch: Batch) -> "BatchResponse":
        return cls(
            id=str(batch.id),
            name=batch.name,
            status=batch.status,
            created_at=batch.created_at.strftime("%Y-%m-%d %H:%M:%S") if batch.created_at else "",
            completed_at=batch.completed_at.strftime("%Y-%m-%d %H:%M:%S") if batch.completed_at else None,
            total_count=batch.total_count,
            success_count=batch.success_count,
            failed_count=batch.failed_count,
        )


class BatchUploadResponse(BaseModel):
    batch: BatchResponse
    tasks: List[TaskResponse]


class QualityStatusUpdate(BaseModel):
    quality_status: QualityStatus
    quality_note: Optional[str] = None
