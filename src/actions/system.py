"""Consultas de sistema que não expõem argumentos ou arquivos de processos."""

from __future__ import annotations

import os
import platform
import socket
from datetime import datetime

import psutil

from src.actions.types import ActionResult
from src.security.consent import Permission
from src.security.policy import PolicyEngine


class SystemService:
    def __init__(self, policy: PolicyEngine | None = None) -> None:
        self.policy = policy or PolicyEngine()

    def snapshot(self) -> ActionResult:
        self.policy.require(Permission.SYSTEM_READ)
        uname = platform.uname()
        memory = psutil.virtual_memory()
        swap = psutil.swap_memory()
        disks = []
        for partition in psutil.disk_partitions(all=False):
            try:
                usage = psutil.disk_usage(partition.mountpoint)
            except (PermissionError, OSError):
                continue
            disks.append(
                {
                    "mountpoint": partition.mountpoint,
                    "total": usage.total,
                    "used": usage.used,
                    "free": usage.free,
                    "percent": usage.percent,
                }
            )
        try:
            network = psutil.net_io_counters()
            network_data = {"bytes_sent": network.bytes_sent, "bytes_recv": network.bytes_recv}
        except (AttributeError, OSError):
            network_data = None
        try:
            load_average = list(os.getloadavg())
        except (AttributeError, OSError):
            load_average = None

        data = {
            "os": uname.system,
            "release": uname.release,
            "architecture": uname.machine,
            "hostname": socket.gethostname(),
            "boot_time": datetime.fromtimestamp(psutil.boot_time()).isoformat(),
            "cpu": {
                "physical_cores": psutil.cpu_count(logical=False),
                "logical_cores": psutil.cpu_count(logical=True),
                "percent": psutil.cpu_percent(interval=0.1),
                "load_average": load_average,
            },
            "memory": {
                "total": memory.total,
                "used": memory.used,
                "available": memory.available,
                "percent": memory.percent,
            },
            "swap": {"total": swap.total, "used": swap.used, "percent": swap.percent},
            "disks": disks,
            "network": network_data,
        }
        return ActionResult(True, "Informações do sistema coletadas.", data)

    def top_processes(self, limit: int = 10) -> ActionResult:
        self.policy.require(Permission.SYSTEM_READ)
        limit = max(1, min(int(limit), 30))
        processes = []
        for process in psutil.process_iter(["pid", "name", "memory_percent", "cpu_percent"]):
            try:
                info = process.info
                processes.append(
                    {
                        "pid": info["pid"],
                        "name": info.get("name") or "—",
                        "memory_percent": round(info.get("memory_percent") or 0.0, 2),
                        "cpu_percent": round(info.get("cpu_percent") or 0.0, 2),
                    }
                )
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        processes.sort(key=lambda item: item["memory_percent"], reverse=True)
        return ActionResult(
            True,
            f"{min(limit, len(processes))} processo(s) com maior uso de memória.",
            {"processes": processes[:limit]},
        )
