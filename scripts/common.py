from __future__ import annotations

import os
import ipaddress
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from netmiko import ConnectHandler
from netmiko.exceptions import NetmikoAuthenticationException, NetmikoTimeoutException

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


class LabError(Exception):
    """Raised for invalid lab configuration or device connection failures."""


def load_inventory(path: str | Path) -> list[dict[str, Any]]:
    inventory_path = Path(path)
    if not inventory_path.is_absolute():
        inventory_path = ROOT / inventory_path

    if not inventory_path.exists():
        raise LabError(
            f"Inventory not found: {inventory_path}. "
            "Copy inventory/devices.example.yaml to inventory/devices.yaml."
        )

    try:
        data = yaml.safe_load(inventory_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise LabError(f"Cannot read inventory: {inventory_path}") from exc
    if not isinstance(data, dict):
        raise LabError("Inventory must be a YAML mapping.")
    devices = data.get("devices")
    if not isinstance(devices, list) or not devices:
        raise LabError("Inventory must contain a non-empty 'devices' list.")

    required = {"name", "host", "device_type"}
    filenames = set()
    for index, device in enumerate(devices, start=1):
        if not isinstance(device, dict):
            raise LabError(f"Device #{index} must be a mapping.")
        missing = required - device.keys()
        if missing:
            raise LabError(f"Device #{index} is missing: {', '.join(sorted(missing))}")
        for key in required:
            if not isinstance(device[key], str) or not device[key].strip():
                raise LabError(f"Device #{index}: {key} must be a non-empty string.")
        filename = safe_filename(device["name"]).casefold()
        if filename in filenames:
            raise LabError(f"Device #{index}: duplicate backup filename.")
        filenames.add(filename)
        port = device.setdefault("port", 22)
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            raise LabError(f"Device #{index}: port must be an integer in 1..65535.")
        targets = device.get("ping_targets", [])
        if not isinstance(targets, list):
            raise LabError(f"Device #{index}: ping_targets must be a list of IP addresses.")
        for target in targets:
            try:
                if not isinstance(target, str) or "%" in target or any(ch.isspace() for ch in target):
                    raise ValueError("Not a string")
                ipaddress.ip_address(target)
            except ValueError as exc:
                raise LabError(f"Device #{index}: invalid ping target.") from exc
    return devices


def connection_params(device: dict[str, Any]) -> dict[str, Any]:
    username = os.getenv("NET_USERNAME")
    password = os.getenv("NET_PASSWORD")
    if not username or not password:
        raise LabError("Set NET_USERNAME and NET_PASSWORD in your .env file.")

    params = {
        "device_type": device["device_type"],
        "host": str(device["host"]),
        "port": int(device.get("port", 22)),
        "username": username,
        "password": password,
        "conn_timeout": 10,
        "auth_timeout": 10,
        "banner_timeout": 15,
        "fast_cli": False,
    }
    secret = os.getenv("NET_SECRET", "")
    if secret:
        params["secret"] = secret
    return params


def connect(device: dict[str, Any]):
    try:
        connection = ConnectHandler(**connection_params(device))
        if os.getenv("NET_SECRET"):
            connection.enable()
        return connection
    except (NetmikoAuthenticationException, NetmikoTimeoutException) as exc:
        raise LabError(f"{device['name']} ({device['host']}): {exc}") from exc
    except OSError as exc:
        raise LabError(f"{device['name']} ({device['host']}): {exc}") from exc


def safe_filename(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in value)
