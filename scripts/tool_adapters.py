#!/usr/bin/env python3
"""Load and check the tool adapter data in adapters/tools.json.

adapters/tools.json is the single place for facts that differ between agent tools
(guidance files, skill folders, headless commands, ...). Other scripts import this
module instead of repeating those facts:

    from tool_adapters import load_tool_data, tool_ids, fact_data
    data = load_tool_data()
    for tool in tool_ids(data):
        print(tool, fact_data(data, tool, "skills_user"))
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOL_DATA_PATH = "adapters/tools.json"
UNKNOWN_VALUE = "미확인"
CELL_KEYS = ("value", "checked", "version", "source")
OPTIONAL_CELL_KEYS = ("data",)
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TOP_LEVEL_KEYS = (
    "schema_version",
    "description",
    "order",
    "tool_only_paths",
    "shared_names",
    "facts",
    "required_data",
    "tools",
)
TOOL_KEYS = ("name", "terms", "guidance_block", "facts")
GUIDANCE_BLOCK_KEYS = ("file", "template")


def tool_data_path(repo_root: Path | str | None = None) -> Path:
    root = Path(repo_root) if repo_root is not None else REPO_ROOT
    return root / TOOL_DATA_PATH


def _is_str_list(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) and item for item in value)


def validate_tool_data(data: Any) -> list[str]:
    """Return every shape problem in the tool data. An empty list means the data is valid."""
    if not isinstance(data, dict):
        return ["top level must be a JSON object"]
    errors: list[str] = []
    for key in TOP_LEVEL_KEYS:
        if key not in data:
            errors.append(f"missing top-level key: {key}")
    for key in sorted(set(data) - set(TOP_LEVEL_KEYS)):
        errors.append(f"unknown top-level key: {key}")
    if errors:
        return errors

    if data["schema_version"] != 1:
        errors.append("schema_version must be 1")
    for key in ("order", "tool_only_paths", "shared_names", "required_data"):
        if not _is_str_list(data[key]):
            errors.append(f"{key} must be a list of non-empty strings")
    order = data["order"] if _is_str_list(data["order"]) else []
    if len(set(order)) != len(order):
        errors.append("order has duplicate tool ids")

    fact_ids: list[str] = []
    if not isinstance(data["facts"], list) or not data["facts"]:
        errors.append("facts must be a non-empty list")
    else:
        for index, fact in enumerate(data["facts"]):
            if (
                not isinstance(fact, dict)
                or set(fact) != {"id", "label"}
                or not all(isinstance(fact[k], str) and fact[k] for k in ("id", "label"))
            ):
                errors.append(f"facts[{index}] must be an object with non-empty string id and label")
                continue
            if fact["id"] in fact_ids:
                errors.append(f"duplicate fact id: {fact['id']}")
            fact_ids.append(fact["id"])
    required_data = data["required_data"] if _is_str_list(data["required_data"]) else []
    for fact_id in required_data:
        if fact_id not in fact_ids:
            errors.append(f"required_data names an unknown fact: {fact_id}")

    tools = data["tools"]
    if not isinstance(tools, dict):
        return errors + ["tools must be an object"]
    if sorted(tools) != sorted(order):
        errors.append(f"tools keys {sorted(tools)} must match order {sorted(order)}")
    for tool_id in order:
        tool = tools.get(tool_id)
        if tool is None:
            continue
        where = f"tools.{tool_id}"
        if not isinstance(tool, dict):
            errors.append(f"{where} must be an object")
            continue
        for key in TOOL_KEYS:
            if key not in tool:
                errors.append(f"{where}: missing key {key}")
        for key in sorted(set(tool) - set(TOOL_KEYS)):
            errors.append(f"{where}: unknown key {key}")
        if not isinstance(tool.get("name"), str) or not tool.get("name"):
            errors.append(f"{where}.name must be a non-empty string")
        if not _is_str_list(tool.get("terms")) or not tool.get("terms"):
            errors.append(f"{where}.terms must be a non-empty list of strings")
        block = tool.get("guidance_block")
        if block is not None and not (
            isinstance(block, dict)
            and set(block) == set(GUIDANCE_BLOCK_KEYS)
            and all(isinstance(block[k], str) and block[k] for k in GUIDANCE_BLOCK_KEYS)
        ):
            errors.append(f"{where}.guidance_block must be null or an object with file and template")
        cells = tool.get("facts")
        if not isinstance(cells, dict):
            errors.append(f"{where}.facts must be an object")
            continue
        for fact_id in sorted(set(cells) - set(fact_ids)):
            errors.append(f"{where}.facts: unknown fact {fact_id}")
        for fact_id in fact_ids:
            cell_where = f"{where}.facts.{fact_id}"
            cell = cells.get(fact_id)
            if cell is None:
                errors.append(f"{cell_where}: missing")
                continue
            if not isinstance(cell, dict):
                errors.append(f"{cell_where} must be an object")
                continue
            for key in CELL_KEYS:
                if not isinstance(cell.get(key), str) or not cell.get(key):
                    errors.append(f"{cell_where}.{key} must be a non-empty string")
            for key in sorted(set(cell) - set(CELL_KEYS) - set(OPTIONAL_CELL_KEYS)):
                errors.append(f"{cell_where}: unknown key {key}")
            checked = cell.get("checked")
            if isinstance(checked, str) and not DATE_PATTERN.match(checked):
                errors.append(f"{cell_where}.checked must look like YYYY-MM-DD: {checked}")
            if fact_id in required_data and "data" not in cell:
                errors.append(f"{cell_where}.data is required")
    return errors


def load_tool_data(repo_root: Path | str | None = None) -> dict[str, Any]:
    """Read adapters/tools.json and raise ValueError listing every shape problem."""
    path = tool_data_path(repo_root)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ValueError(f"{TOOL_DATA_PATH}: file not found") from error
    except json.JSONDecodeError as error:
        raise ValueError(f"{TOOL_DATA_PATH}: invalid JSON: {error}") from error
    errors = validate_tool_data(data)
    if errors:
        raise ValueError(f"{TOOL_DATA_PATH} is invalid:\n" + "\n".join(f"- {e}" for e in errors))
    return data


def tool_ids(data: dict[str, Any]) -> list[str]:
    """Tool ids in their declared order."""
    return list(data["order"])


def fact_ids(data: dict[str, Any]) -> list[str]:
    """Fact ids in their declared order."""
    return [fact["id"] for fact in data["facts"]]


def fact_cell(data: dict[str, Any], tool_id: str, fact_id: str) -> dict[str, Any]:
    """The whole cell (value, data, checked, version, source) for one tool and fact."""
    try:
        return data["tools"][tool_id]["facts"][fact_id]
    except KeyError as error:
        raise KeyError(f"unknown tool or fact: {tool_id}.{fact_id}") from error


def fact_data(data: dict[str, Any], tool_id: str, fact_id: str) -> Any:
    """The machine-readable value of a fact, or None when the cell has no data."""
    return fact_cell(data, tool_id, fact_id).get("data")


def tool_terms(data: dict[str, Any]) -> dict[str, list[str]]:
    """Tool id -> names used to spot tool-specific wording."""
    return {tool_id: list(data["tools"][tool_id]["terms"]) for tool_id in tool_ids(data)}


DEFAULT_AGENTS = "codex"


def parse_agents(value: str | None, data: dict[str, Any]) -> list[str]:
    """Turn a comma-separated --agents value into tool ids in their declared order.

    None means the default. Anything else must name at least one known tool;
    otherwise ValueError lists the valid ids so callers can show a usage error.
    """
    known = tool_ids(data)
    text = DEFAULT_AGENTS if value is None else value
    chosen = [part.strip().lower() for part in text.split(",") if part.strip()]
    unknown = [part for part in chosen if part not in known]
    if unknown or not chosen:
        named = ", ".join(unknown) if unknown else "(none given)"
        raise ValueError(f"unknown agent(s): {named}; choose from {', '.join(known)}")
    return [tool_id for tool_id in known if tool_id in chosen]


def guidance_block(data: dict[str, Any], tool_id: str) -> dict[str, str] | None:
    """The guidance block bootstrap writes for a tool ({"file", "template"}), or None."""
    return data["tools"][tool_id]["guidance_block"]
