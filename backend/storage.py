import json
import asyncio
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
from uuid import UUID

import aiofiles

from backend.config import TASKS_FILE, BATCHES_FILE
from backend.models import ConversionTask, TaskStatus, Batch, BatchStatus, QualityStatus


class TaskStorage:
    def __init__(self, tasks_file: Path = TASKS_FILE, batches_file: Path = BATCHES_FILE):
        self.tasks_file = tasks_file
        self.batches_file = batches_file
        self._lock = asyncio.Lock()

    async def _load_tasks(self) -> Dict[str, Dict]:
        if not self.tasks_file.exists():
            return {}
        async with aiofiles.open(self.tasks_file, "r", encoding="utf-8") as f:
            content = await f.read()
            if not content:
                return {}
            return json.loads(content)

    async def _save_tasks(self, tasks: Dict[str, Dict]) -> None:
        async with aiofiles.open(self.tasks_file, "w", encoding="utf-8") as f:
            await f.write(json.dumps(tasks, ensure_ascii=False, indent=2))

    async def _load_batches(self) -> Dict[str, Dict]:
        if not self.batches_file.exists():
            return {}
        async with aiofiles.open(self.batches_file, "r", encoding="utf-8") as f:
            content = await f.read()
            if not content:
                return {}
            return json.loads(content)

    async def _save_batches(self, batches: Dict[str, Dict]) -> None:
        async with aiofiles.open(self.batches_file, "w", encoding="utf-8") as f:
            await f.write(json.dumps(batches, ensure_ascii=False, indent=2))

    async def get_all_tasks(self) -> List[ConversionTask]:
        async with self._lock:
            tasks_data = await self._load_tasks()
            tasks = []
            for task_data in tasks_data.values():
                tasks.append(self._dict_to_task(task_data))
            tasks.sort(key=lambda t: t.created_at, reverse=True)
            return tasks

    async def get_tasks_by_filter(
        self,
        batch_id: Optional[UUID] = None,
        status: Optional[TaskStatus] = None,
        filename_contains: Optional[str] = None,
    ) -> List[ConversionTask]:
        async with self._lock:
            tasks_data = await self._load_tasks()
            tasks = []
            for task_data in tasks_data.values():
                task = self._dict_to_task(task_data)
                if batch_id and task.batch_id != batch_id:
                    continue
                if status and task.status != status:
                    continue
                if filename_contains and filename_contains.lower() not in task.filename.lower():
                    continue
                tasks.append(task)
            tasks.sort(key=lambda t: t.created_at, reverse=True)
            return tasks

    async def get_task_by_id(self, task_id: UUID) -> Optional[ConversionTask]:
        async with self._lock:
            tasks_data = await self._load_tasks()
            task_data = tasks_data.get(str(task_id))
            if task_data:
                return self._dict_to_task(task_data)
            return None

    async def get_tasks_by_batch(self, batch_id: UUID) -> List[ConversionTask]:
        async with self._lock:
            tasks_data = await self._load_tasks()
            tasks = []
            for task_data in tasks_data.values():
                task = self._dict_to_task(task_data)
                if task.batch_id == batch_id:
                    tasks.append(task)
            tasks.sort(key=lambda t: t.created_at, reverse=True)
            return tasks

    async def save_task(self, task: ConversionTask) -> None:
        async with self._lock:
            tasks_data = await self._load_tasks()
            tasks_data[str(task.id)] = self._task_to_dict(task)
            await self._save_tasks(tasks_data)

    async def update_task_status(
        self,
        task_id: UUID,
        status: TaskStatus,
        error_message: Optional[str] = None,
        output_file: Optional[str] = None,
        page_count: Optional[int] = None,
        text_summary: Optional[str] = None,
    ) -> Optional[ConversionTask]:
        async with self._lock:
            tasks_data = await self._load_tasks()
            task_id_str = str(task_id)
            if task_id_str not in tasks_data:
                return None

            task_data = tasks_data[task_id_str]
            task = self._dict_to_task(task_data)
            task.status = status

            if error_message:
                task.error_message = error_message
            if output_file:
                task.output_file = output_file
            if page_count is not None:
                task.page_count = page_count
            if text_summary is not None:
                task.text_summary = text_summary
            if status == TaskStatus.COMPLETED or status == TaskStatus.FAILED:
                task.completed_at = datetime.now()

            tasks_data[task_id_str] = self._task_to_dict(task)
            await self._save_tasks(tasks_data)
            return task

    async def update_task_quality(
        self,
        task_id: UUID,
        quality_status: QualityStatus,
        quality_note: Optional[str] = None,
    ) -> Optional[ConversionTask]:
        async with self._lock:
            tasks_data = await self._load_tasks()
            task_id_str = str(task_id)
            if task_id_str not in tasks_data:
                return None

            task_data = tasks_data[task_id_str]
            task = self._dict_to_task(task_data)
            task.quality_status = quality_status
            task.quality_note = quality_note
            task.quality_updated_at = datetime.now()

            tasks_data[task_id_str] = self._task_to_dict(task)
            await self._save_tasks(tasks_data)
            return task

    async def delete_task(self, task_id: UUID) -> bool:
        async with self._lock:
            tasks_data = await self._load_tasks()
            task_id_str = str(task_id)
            if task_id_str not in tasks_data:
                return False
            del tasks_data[task_id_str]
            await self._save_tasks(tasks_data)
            return True

    async def get_all_batches(self) -> List[Batch]:
        async with self._lock:
            batches_data = await self._load_batches()
            batches = []
            for batch_data in batches_data.values():
                batches.append(self._dict_to_batch(batch_data))
            batches.sort(key=lambda b: b.created_at, reverse=True)
            return batches

    async def get_batch_by_id(self, batch_id: UUID) -> Optional[Batch]:
        async with self._lock:
            batches_data = await self._load_batches()
            batch_data = batches_data.get(str(batch_id))
            if batch_data:
                return self._dict_to_batch(batch_data)
            return None

    async def save_batch(self, batch: Batch) -> None:
        async with self._lock:
            batches_data = await self._load_batches()
            batches_data[str(batch.id)] = self._batch_to_dict(batch)
            await self._save_batches(batches_data)

    async def update_batch_status(self, batch_id: UUID) -> Optional[Batch]:
        async with self._lock:
            batches_data = await self._load_batches()
            tasks_data = await self._load_tasks()

            batch_id_str = str(batch_id)
            if batch_id_str not in batches_data:
                return None

            batch = self._dict_to_batch(batches_data[batch_id_str])

            total_count = 0
            success_count = 0
            failed_count = 0
            processing_count = 0
            pending_count = 0

            for task_data in tasks_data.values():
                task = self._dict_to_task(task_data)
                if task.batch_id == batch_id:
                    total_count += 1
                    if task.status == TaskStatus.COMPLETED:
                        success_count += 1
                    elif task.status == TaskStatus.FAILED:
                        failed_count += 1
                    elif task.status == TaskStatus.PROCESSING:
                        processing_count += 1
                    elif task.status == TaskStatus.PENDING:
                        pending_count += 1

            batch.total_count = total_count
            batch.success_count = success_count
            batch.failed_count = failed_count

            if pending_count > 0 or processing_count > 0:
                batch.status = BatchStatus.PROCESSING
            elif failed_count == 0:
                batch.status = BatchStatus.COMPLETED
                batch.completed_at = datetime.now()
            elif success_count > 0:
                batch.status = BatchStatus.PARTIAL_FAILED
                batch.completed_at = datetime.now()
            else:
                batch.status = BatchStatus.PARTIAL_FAILED
                batch.completed_at = datetime.now()

            batches_data[batch_id_str] = self._batch_to_dict(batch)
            await self._save_batches(batches_data)
            return batch

    async def delete_batch(self, batch_id: UUID) -> bool:
        async with self._lock:
            batches_data = await self._load_batches()
            batch_id_str = str(batch_id)
            if batch_id_str not in batches_data:
                return False
            del batches_data[batch_id_str]
            await self._save_batches(batches_data)
            return True

    def _task_to_dict(self, task: ConversionTask) -> Dict:
        return {
            "id": str(task.id),
            "filename": task.filename,
            "task_name": task.task_name,
            "status": task.status.value,
            "created_at": task.created_at.isoformat() if task.created_at else None,
            "completed_at": task.completed_at.isoformat() if task.completed_at else None,
            "error_message": task.error_message,
            "output_file": task.output_file,
            "batch_id": str(task.batch_id) if task.batch_id else None,
            "page_count": task.page_count,
            "text_summary": task.text_summary,
            "quality_status": task.quality_status.value,
            "quality_note": task.quality_note,
            "quality_updated_at": task.quality_updated_at.isoformat() if task.quality_updated_at else None,
        }

    def _dict_to_task(self, data: Dict) -> ConversionTask:
        quality_status = QualityStatus.NOT_MARKED
        if data.get("quality_status"):
            try:
                quality_status = QualityStatus(data["quality_status"])
            except ValueError:
                pass

        return ConversionTask(
            id=UUID(data["id"]),
            filename=data["filename"],
            task_name=data["task_name"],
            status=TaskStatus(data["status"]),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else None,
            completed_at=datetime.fromisoformat(data["completed_at"]) if data.get("completed_at") else None,
            error_message=data.get("error_message"),
            output_file=data.get("output_file"),
            batch_id=UUID(data["batch_id"]) if data.get("batch_id") else None,
            page_count=data.get("page_count"),
            text_summary=data.get("text_summary"),
            quality_status=quality_status,
            quality_note=data.get("quality_note"),
            quality_updated_at=datetime.fromisoformat(data["quality_updated_at"]) if data.get("quality_updated_at") else None,
        )

    def _batch_to_dict(self, batch: Batch) -> Dict:
        return {
            "id": str(batch.id),
            "name": batch.name,
            "status": batch.status.value,
            "created_at": batch.created_at.isoformat() if batch.created_at else None,
            "completed_at": batch.completed_at.isoformat() if batch.completed_at else None,
            "total_count": batch.total_count,
            "success_count": batch.success_count,
            "failed_count": batch.failed_count,
        }

    def _dict_to_batch(self, data: Dict) -> Batch:
        return Batch(
            id=UUID(data["id"]),
            name=data["name"],
            status=BatchStatus(data["status"]),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else None,
            completed_at=datetime.fromisoformat(data["completed_at"]) if data.get("completed_at") else None,
            total_count=data.get("total_count", 0),
            success_count=data.get("success_count", 0),
            failed_count=data.get("failed_count", 0),
        )


task_storage = TaskStorage()
