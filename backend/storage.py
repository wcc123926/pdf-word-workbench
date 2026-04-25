import json
import asyncio
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
from uuid import UUID

import aiofiles

from backend.config import TASKS_FILE
from backend.models import ConversionTask, TaskStatus


class TaskStorage:
    def __init__(self, tasks_file: Path = TASKS_FILE):
        self.tasks_file = tasks_file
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

    async def get_all(self) -> List[ConversionTask]:
        async with self._lock:
            tasks_data = await self._load_tasks()
            tasks = []
            for task_data in tasks_data.values():
                tasks.append(self._dict_to_task(task_data))
            tasks.sort(key=lambda t: t.created_at, reverse=True)
            return tasks

    async def get_by_id(self, task_id: UUID) -> Optional[ConversionTask]:
        async with self._lock:
            tasks_data = await self._load_tasks()
            task_data = tasks_data.get(str(task_id))
            if task_data:
                return self._dict_to_task(task_data)
            return None

    async def save(self, task: ConversionTask) -> None:
        async with self._lock:
            tasks_data = await self._load_tasks()
            tasks_data[str(task.id)] = self._task_to_dict(task)
            await self._save_tasks(tasks_data)

    async def update_status(
        self,
        task_id: UUID,
        status: TaskStatus,
        error_message: Optional[str] = None,
        output_file: Optional[str] = None,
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
            if status == TaskStatus.COMPLETED or status == TaskStatus.FAILED:
                task.completed_at = datetime.now()

            tasks_data[task_id_str] = self._task_to_dict(task)
            await self._save_tasks(tasks_data)
            return task

    async def delete(self, task_id: UUID) -> bool:
        async with self._lock:
            tasks_data = await self._load_tasks()
            task_id_str = str(task_id)
            if task_id_str not in tasks_data:
                return False
            del tasks_data[task_id_str]
            await self._save_tasks(tasks_data)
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
        }

    def _dict_to_task(self, data: Dict) -> ConversionTask:
        return ConversionTask(
            id=UUID(data["id"]),
            filename=data["filename"],
            task_name=data["task_name"],
            status=TaskStatus(data["status"]),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else None,
            completed_at=datetime.fromisoformat(data["completed_at"]) if data.get("completed_at") else None,
            error_message=data.get("error_message"),
            output_file=data.get("output_file"),
        )


task_storage = TaskStorage()
