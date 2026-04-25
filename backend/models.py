from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field
from uuid import UUID, uuid4


class TaskStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class ConversionTask(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    filename: str
    task_name: str
    status: TaskStatus = TaskStatus.PENDING
    created_at: datetime = Field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    output_file: Optional[str] = None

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
        )
