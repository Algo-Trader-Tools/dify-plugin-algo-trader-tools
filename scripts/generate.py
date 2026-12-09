"""Writes the plugin's tools from the Algo Trader Tools OpenAPI document.

One tool per API operation, the same set the Algo Trader Tools MCP server offers: every operation except connecting
and reconnecting an account, which take the broker password (a password typed into a chat ends up in the model
provider's logs, so accounts are connected in the app). Run it after the API changes:

    uv run python scripts/generate.py                       # reads https://api.algotradertools.com/v1/openapi.json
    uv run python scripts/generate.py path/to/openapi.json

It writes tools/<operation>.yaml and tools/<operation>.py, att/operations.py and the tool list in the provider YAML, and
keeps the document it read in tests/openapi-v1.json, where the tests check the generated files against it.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SPEC_URL = "https://api.algotradertools.com/v1/openapi.json"
SNAPSHOT = ROOT / "tests" / "openapi-v1.json"
AUTHOR = "algotradertools"
PROVIDER_YAML = ROOT / "provider" / "algo_trader_tools.yaml"

#: Operations that take a broker password; the MCP server leaves them out for the same reason.
LEFT_OUT = {"connect_account", "reconnect_account"}

#: Labels that read better than the field name.
LABELS = {
    "account_id": "Account ID",
    "copier_id": "Copier ID",
    "follower_id": "Follower ID",
    "master_id": "Master account ID",
    "dedicated_ip": "Dedicated IP ID",
    "is_active": "Active",
    "lot_mode": "Lot sizing",
    "lot_value": "Lot value",
    "max_lot": "Maximum lot",
    "adjust_contract_size": "Adjust contract size",
    "below_minimum": "Below minimum lot",
    "reverse": "Reverse trades",
    "copy_stops": "Copy stops (legacy)",
    "copy_existing": "Copy existing positions",
    "copy_pending": "Copy pending orders",
    "max_slippage_pips": "Maximum slippage (pips)",
    "max_delay_seconds": "Maximum delay (seconds)",
    "magics": "Magic numbers",
    "comments": "Comment texts",
    "symbols": "Symbols",
    "sessions": "Sessions",
    "symbol_map": "Symbol map",
    "close_positions": "Close positions",
    "limit": "Page size",
    "cursor": "Cursor",
}

TRUE_FALSE = [
    {"value": "true", "label": {"en_US": "Yes"}},
    {"value": "false", "label": {"en_US": "No"}},
]


def load(source: str | None) -> dict:
    if source:
        return json.loads(Path(source).read_text())
    with urllib.request.urlopen(SPEC_URL, timeout=30) as response:  # noqa: S310 (fixed https URL)
        return json.loads(response.read())


def resolved(schema, components: dict):
    """``schema`` with every ``$ref`` replaced by what it points to."""
    if isinstance(schema, list):
        return [resolved(item, components) for item in schema]
    if not isinstance(schema, dict):
        return schema
    if "$ref" in schema:
        _, _, section, name = schema["$ref"].split("/")
        return resolved(components[section][name], components)
    return {key: resolved(value, components) for key, value in schema.items()}


def types(schema: dict) -> list[str]:
    kind = schema.get("type")
    if isinstance(kind, list):
        return kind
    return [kind] if kind else []


def kind_of(schema: dict) -> str:
    """How the plugin reads a parameter: see att/params.py."""
    kinds = types(schema)
    nullable = "null" in kinds
    base = next((k for k in kinds if k != "null"), None)
    if "enum" in schema:
        return "enum"
    if base == "boolean":
        return "boolean"
    if base == "integer":
        return "nullable_integer" if nullable else "integer"
    if base == "number":
        return "nullable_number" if nullable else "number"
    if base == "array":
        item = types(schema.get("items") or {})
        if "integer" in item:
            return "integer_list"
        if "object" in item:
            return "object_list"
        return "string_list"
    if base == "object":
        return "object"
    return "string"


def plain(text: str) -> str:
    """Markdown code spans as plain text, for the labels people read in Dify's forms."""
    return text.replace("`", "")


def first_sentence(text: str) -> str:
    match = re.match(r"(.+?[.!?])(\s|$)", text.strip(), re.S)
    return (match.group(1) if match else text).strip()


HINTS = {
    "nullable_number": " Write none to clear it.",
    "nullable_integer": " Write none for null.",
    "integer_list": " A JSON array or a comma-separated list, e.g. [1001, 1002] or 1001, 1002. [] clears it.",
    "string_list": (
        ' A JSON array or a comma-separated list, e.g. ["EURUSD", "XAUUSD"] or EURUSD, XAUUSD (use the JSON '
        "array when an entry contains a comma). [] clears it."
    ),
    "object_list": (' A JSON array, e.g. [{"days": [0, 1, 2, 3, 4], "start": "07:00", "end": "16:30"}]. [] clears it.'),
    "object": ' A JSON object, e.g. {"XAUUSD": "GOLD"}, or pairs like XAUUSD=GOLD, US30=DJ30. {} clears it.',
}


def parameter(name: str, schema: dict, description: str, required: bool) -> dict:
    kind = kind_of(schema)
    description = (description or schema.get("description") or "").strip()
    default = schema.get("default")
    if default is not None and kind not in ("object", "object_list", "integer_list", "string_list"):
        if "default" not in description.lower():
            shown = json.dumps(default) if not isinstance(default, str) else default
            description += f" Default: {shown}."
    llm = description + HINTS.get(kind, "")
    out: dict = {
        "name": name,
        "type": "string",
        "required": required,
        "label": {"en_US": LABELS.get(name) or name.replace("_", " ").capitalize()},
        "human_description": {"en_US": plain(llm)},
        "llm_description": llm,
        "form": "llm",
    }
    if kind == "enum":
        out["type"] = "select"
        out["options"] = [{"value": value, "label": {"en_US": value}} for value in schema["enum"] if value]
    elif kind == "boolean":
        # A select rather than a boolean: left empty, nothing is sent, so the API's default (or, on an update, the
        # current setting) stays. A boolean field could send false for a switch nobody touched.
        out["type"] = "select"
        out["options"] = TRUE_FALSE
    elif kind in ("integer", "number"):
        out["type"] = "number"
        for key, target in (("minimum", "min"), ("maximum", "max")):
            if key in schema:
                out[target] = schema[key]
    return out


def simplified(schema: dict, components: dict, depth: int = 0) -> dict:
    """A response schema as Dify's output_schema: one type per field, descriptions kept, no validation rules."""
    schema = resolved(schema, components)
    for key in ("anyOf", "oneOf"):
        if key in schema:
            options = [s for s in schema[key] if "null" not in types(s)]
            if len(options) == 1:
                merged = {**options[0]}
                if schema.get("description") and not merged.get("description"):
                    merged["description"] = schema["description"]
                return simplified(merged, components, depth)
            return {"type": "object", **({"description": schema["description"]} if "description" in schema else {})}
    base = next((k for k in types(schema) if k != "null"), "string")
    out: dict = {"type": base if base != "integer" else "number"}
    if schema.get("description"):
        out["description"] = plain(schema["description"])
    if base == "object" and "properties" in schema and depth < 4:
        out["properties"] = {name: simplified(sub, components, depth + 1) for name, sub in schema["properties"].items()}
    if base == "array" and "items" in schema and depth < 4:
        out["items"] = simplified(schema["items"], components, depth + 1)
    return out


DELETED_OUTPUT = {
    "type": "object",
    "properties": {
        "deleted": {"type": "boolean", "description": "Always true. A deletion that fails comes back as an error."}
    },
}


def class_name(operation_id: str) -> str:
    return "".join(part.capitalize() for part in operation_id.split("_")) + "Tool"


def operations(document: dict) -> list[dict]:
    components = document["components"]
    out = []
    for path, item in document["paths"].items():
        shared = item.get("parameters", [])
        for method, operation in item.items():
            if method == "parameters" or operation["operationId"] in LEFT_OUT:
                continue
            parameters = [resolved(p, components) for p in shared + operation.get("parameters", [])]
            fields: dict[str, str] = {}
            params: list[dict] = []
            path_params, query_params, body_fields = [], [], []
            for p in parameters:
                fields[p["name"]] = kind_of(p["schema"])
                (path_params if p["in"] == "path" else query_params).append(p["name"])
                params.append(parameter(p["name"], p["schema"], p.get("description", ""), p["in"] == "path"))
            body = operation.get("requestBody")
            if body is not None:
                schema = resolved(body["content"]["application/json"]["schema"], components)
                required = set(schema.get("required", []))
                for name, sub in schema["properties"].items():
                    assert name not in fields, f"{operation['operationId']}: {name} is a parameter and a field"
                    fields[name] = kind_of(sub)
                    body_fields.append(name)
                    params.append(parameter(name, sub, "", name in required))
            [(status, response)] = [(c, r) for c, r in operation["responses"].items() if c.startswith("2")]
            if "content" in response:
                output = simplified(response["content"]["application/json"]["schema"], components)
            else:
                output = DELETED_OUTPUT
            description = operation["description"].rsplit("\n\nScope:", 1)[0].strip()
            out.append(
                {
                    "name": operation["operationId"],
                    "title": operation["summary"],
                    "description": description,
                    "method": method.upper(),
                    "path": path,
                    "path_params": path_params,
                    "query_params": query_params,
                    "body_fields": body_fields,
                    "has_body": body is not None,
                    "fields": fields,
                    "parameters": params,
                    "output_schema": output,
                    "read_only": method == "get",
                }
            )
    return out


# ---------------------------------------------------------------------- output


class _Dumper(yaml.SafeDumper):
    """Writes shared values (the yes/no options) out in full instead of as YAML anchors."""

    def ignore_aliases(self, data):
        return True


def to_yaml(document: dict) -> str:
    return yaml.dump(document, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=120)


def tool_yaml(op: dict) -> str:
    llm = op["description"]
    if op["read_only"]:
        llm += " Read-only."
    document = {
        "identity": {"name": op["name"], "author": AUTHOR, "label": {"en_US": op["title"]}},
        "description": {"human": {"en_US": plain(first_sentence(op["description"]))}, "llm": llm},
        "parameters": op["parameters"],
        "output_schema": op["output_schema"],
        "extra": {"python": {"source": f"tools/{op['name']}.py"}},
    }
    return "# Generated by scripts/generate.py from the Algo Trader Tools OpenAPI document. Do not edit.\n" + to_yaml(
        document
    )


def tool_py(op: dict) -> str:
    return (
        "# Generated by scripts/generate.py from the Algo Trader Tools OpenAPI document. Do not edit.\n"
        "# Dify loads the one Tool subclass a tool file holds: import the module, so the base class is not a second one.\n"
        "from att import runner\n\n\n"
        f"class {class_name(op['name'])}(runner.OperationTool):\n"
        f'    operation = "{op["name"]}"\n'
    )


def operations_py(ops: list[dict]) -> str:
    entries = []
    for op in ops:
        entries.append(
            f'    "{op["name"]}": Operation(\n'
            f'        name="{op["name"]}",\n'
            f'        method="{op["method"]}",\n'
            f'        path="{op["path"]}",\n'
            f"        path_params={tuple(op['path_params'])!r},\n"
            f"        query_params={tuple(op['query_params'])!r},\n"
            f"        body_fields={tuple(op['body_fields'])!r},\n"
            f"        has_body={op['has_body']!r},\n"
            f"        fields={op['fields']!r},\n"
            "    ),\n"
        )
    return (
        '"""The API operations behind the tools. Generated by scripts/generate.py from the OpenAPI document; do not edit."""\n\n'
        "from __future__ import annotations\n\n"
        "from dataclasses import dataclass, field\n\n\n"
        "@dataclass(frozen=True)\n"
        "class Operation:\n"
        "    name: str\n"
        "    method: str\n"
        "    path: str\n"
        "    path_params: tuple[str, ...]\n"
        "    query_params: tuple[str, ...]\n"
        "    body_fields: tuple[str, ...]\n"
        "    has_body: bool\n"
        "    #: How each parameter is read: see att/params.py.\n"
        "    fields: dict[str, str] = field(default_factory=dict)\n\n\n"
        "OPERATIONS: dict[str, Operation] = {\n" + "".join(entries) + "}\n"
    )


def update_provider(ops: list[dict]) -> None:
    text = PROVIDER_YAML.read_text()
    tools = "tools:\n" + "".join(f"  - tools/{op['name']}.yaml\n" for op in ops)
    text, count = re.subn(r"^tools:\n(?:  - .*\n)*", tools, text, flags=re.M)
    assert count == 1, "provider YAML has no tools list"
    PROVIDER_YAML.write_text(text)


def main() -> None:
    document = load(sys.argv[1] if len(sys.argv) > 1 else None)
    ops = operations(document)
    tools_dir = ROOT / "tools"
    for stale in tools_dir.glob("*"):
        stale.unlink()
    for op in ops:
        (tools_dir / f"{op['name']}.yaml").write_text(tool_yaml(op))
        (tools_dir / f"{op['name']}.py").write_text(tool_py(op))
    (ROOT / "att" / "operations.py").write_text(operations_py(ops))
    update_provider(ops)
    SNAPSHOT.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n")
    print(f"{len(ops)} tools from OpenAPI {document['info']['version']}: {', '.join(op['name'] for op in ops)}")


if __name__ == "__main__":
    main()
