"""The tools against a mocked Algo Trader Tools API (respx): requests sent, messages returned, errors worded."""

import importlib
import json
import sys
from functools import partial
from pathlib import Path

import httpx
import pytest
import respx
import yaml
from dify_plugin import Tool
from dify_plugin.entities.tool import ToolConfiguration, ToolInvokeMessage, ToolProviderConfiguration
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

import att.client
import att.runner
from att.client import API_ORIGIN
from att.operations import OPERATIONS
from att.params import ParameterError, split
from att.runner import AlgoTraderToolsError
from provider.algo_trader_tools import AlgoTraderToolsProvider

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import generate  # noqa: E402

KEY = "att_k1_secret"
MT = ToolInvokeMessage.MessageType
COPIER = "3d2c1b0a-9f8e-4d7c-8b6a-5f4e3d2c1b0a"
FOLLOWER = "9a8b7c6d-5e4f-4a3b-9c2d-1e0f9a8b7c6d"
ACCOUNT = "6f1c2d4e-8a9b-4c3d-9e2f-1a2b3c4d5e6f"


def tool(name):
    module = importlib.import_module(f"tools.{name}")
    [cls] = [c for c in vars(module).values() if isinstance(c, type) and issubclass(c, Tool) and c is not Tool]
    return cls


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(
        att.runner, "AlgoTraderToolsClient", partial(att.client.AlgoTraderToolsClient, sleep=lambda s: None)
    )


@pytest.fixture
def api():
    with respx.mock(base_url=API_ORIGIN, assert_all_called=False) as mock:
        yield mock


def run(name, params, key=KEY):
    return list(tool(name).from_credentials({"api_key": key}).invoke(params))


def of_type(messages, kind):
    return [m for m in messages if m.type == kind]


def text(messages):
    return "".join(m.message.text for m in of_type(messages, MT.TEXT))


def variables(messages):
    return {m.message.variable_name: m.message.variable_value for m in of_type(messages, MT.VARIABLE)}


def problem(status, code, detail, **extra):
    body = {
        "type": f"https://algotradertools.com/docs/errors#{code}",
        "title": code,
        "status": status,
        "code": code,
        "detail": detail,
        "request_id": "req-1",
        "doc_url": f"https://algotradertools.com/docs/errors#{code}",
        **extra,
    }
    return httpx.Response(status, json=body, headers={"content-type": "application/problem+json"})


def account(**extra):
    return {
        "id": ACCOUNT,
        "object": "account",
        "name": "Gold master",
        "platform": "mt5",
        "server": "Broker-Live",
        "login": 5012345,
        "credential_kind": "master",
        "status": "connected",
        "role": "master",
        "figures": {"balance": 10250.5, "equity": 10301.25, "currency": "USD"},
        **extra,
    }


# ---------------------------------------------------------------------- generated files


def test_the_generated_files_match_the_openapi_snapshot():
    document = json.loads((ROOT / "tests" / "openapi-v1.json").read_text())
    ops = generate.operations(document)
    assert [op["name"] for op in ops] == list(OPERATIONS)
    assert "connect_account" not in OPERATIONS and "reconnect_account" not in OPERATIONS
    for op in ops:
        assert (ROOT / "tools" / f"{op['name']}.yaml").read_text() == generate.tool_yaml(op), op["name"]
        assert (ROOT / "tools" / f"{op['name']}.py").read_text() == generate.tool_py(op), op["name"]
    assert (ROOT / "att" / "operations.py").read_text() == generate.operations_py(ops)


def test_the_provider_lists_every_tool_and_parses():
    provider = yaml.safe_load((ROOT / "provider" / "algo_trader_tools.yaml").read_text())
    assert provider["tools"] == [f"tools/{name}.yaml" for name in OPERATIONS]
    provider["tools"] = []
    ToolProviderConfiguration(**provider)


@pytest.mark.parametrize("name", list(OPERATIONS))
def test_each_tool_yaml_parses_with_difys_model(name):
    config = ToolConfiguration(**yaml.safe_load((ROOT / "tools" / f"{name}.yaml").read_text()))
    assert config.identity.name == name
    reserved = {"text", "files", "json"}
    assert not reserved & set(config.output_schema.get("properties", {})), "Dify's built-in outputs can't be reused"
    for parameter in config.parameters:
        if parameter.type.value == "select":
            assert parameter.options, f"{name}.{parameter.name} has no options"


@pytest.mark.parametrize("path", sorted(str(p) for p in (ROOT / "tools").glob("*.py")))
def test_each_tool_file_loads_with_difys_loader(path):
    from dify_plugin.core.utils.class_loader import load_single_subclass_from_source

    cls = load_single_subclass_from_source(module_name=f"tools.{Path(path).stem}", script_path=path, parent_type=Tool)
    assert cls.operation == Path(path).stem


def test_the_manifest_declares_the_api_host_and_marketplace_tags():
    manifest = yaml.safe_load((ROOT / "manifest.yaml").read_text())
    assert manifest["network"]["domains"] == ["api.algotradertools.com"]
    assert manifest["tags"] == ["finance", "business"]
    assert manifest["version"] == att.client.VERSION


# ---------------------------------------------------------------------- parameters


def test_booleans_lists_and_maps_arrive_as_text():
    path, query, body = split(
        OPERATIONS["add_follower"],
        {
            "copier_id": COPIER,
            "account_id": ACCOUNT,
            "is_active": "false",
            "lot_mode": "risk_percent",
            "lot_value": 0.5,
            "max_lot": "2.5",
            "stop_loss_pips": "none",
            "max_delay_seconds": 30.0,
            "magics": "1001, 1002",
            "symbols": '["EURUSD", "XAUUSD"]',
            "comments": "scalp\nswing",
            "sessions": '[{"days": [0, 1, 2, 3, 4], "start": "07:00", "end": "16:30"}]',
            "symbol_map": "XAUUSD=GOLD, US30 = DJ30",
            "reverse": "",
            "trailing_stop_pips": None,
        },
    )
    assert path == f"/v1/copiers/{COPIER}/followers"
    assert query == {}
    assert body == {
        "account_id": ACCOUNT,
        "is_active": False,
        "lot_mode": "risk_percent",
        "lot_value": 0.5,
        "max_lot": 2.5,
        "stop_loss_pips": None,
        "max_delay_seconds": 30,
        "magics": [1001, 1002],
        "symbols": ["EURUSD", "XAUUSD"],
        "comments": ["scalp", "swing"],
        "sessions": [{"days": [0, 1, 2, 3, 4], "start": "07:00", "end": "16:30"}],
        "symbol_map": {"XAUUSD": "GOLD", "US30": "DJ30"},
    }


def test_an_update_sends_only_what_was_given():
    _, _, body = split(OPERATIONS["update_follower"], {"copier_id": COPIER, "follower_id": FOLLOWER, "lot_value": 2})
    assert body == {"lot_value": 2}


def test_an_empty_list_clears_it():
    _, _, body = split(OPERATIONS["update_follower"], {"copier_id": COPIER, "follower_id": FOLLOWER, "symbols": "[]"})
    assert body == {"symbols": []}


def test_query_parameters_and_flags_go_into_the_query_string():
    path, query, body = split(OPERATIONS["delete_copier"], {"copier_id": COPIER, "close_positions": "true"})
    assert (path, query, body) == (f"/v1/copiers/{COPIER}", {"close_positions": "true"}, None)
    _, query, _ = split(OPERATIONS["list_accounts"], {"limit": 10.0, "cursor": ""})
    assert query == {"limit": "10"}


def test_a_dedicated_ip_of_none_means_a_direct_connection():
    _, _, body = split(OPERATIONS["use_dedicated_ip"], {"account_id": ACCOUNT, "dedicated_ip": "none"})
    assert body == {"dedicated_ip": None}
    _, _, body = split(OPERATIONS["use_dedicated_ip"], {"account_id": ACCOUNT, "dedicated_ip": "42"})
    assert body == {"dedicated_ip": 42}


def test_a_left_out_dedicated_ip_is_not_sent_as_none():
    _, _, body = split(OPERATIONS["use_dedicated_ip"], {"account_id": ACCOUNT, "dedicated_ip": ""})
    assert body == {}


@pytest.mark.parametrize(
    ("operation", "arguments", "message"),
    [
        ("get_copier", {}, "copier_id is required"),
        ("get_copier", {"copier_id": "../accounts"}, "must be an ID"),
        ("update_copier", {"copier_id": COPIER, "is_active": "maybe"}, "true or false"),
        ("update_follower", {"copier_id": COPIER, "follower_id": FOLLOWER, "lot_value": "lots"}, "must be a number"),
        ("update_follower", {"copier_id": COPIER, "follower_id": FOLLOWER, "magics": "1001, x"}, "must be a number"),
        ("update_follower", {"copier_id": COPIER, "follower_id": FOLLOWER, "max_delay_seconds": 1.5}, "whole number"),
        ("update_follower", {"copier_id": COPIER, "follower_id": FOLLOWER, "sessions": "[1, 2]"}, "array of objects"),
        ("update_follower", {"copier_id": COPIER, "follower_id": FOLLOWER, "sessions": "{bad"}, "not valid JSON"),
        ("update_follower", {"copier_id": COPIER, "follower_id": FOLLOWER, "symbol_map": "XAUUSD"}, "pairs like"),
    ],
)
def test_bad_arguments_are_refused_with_a_readable_message(operation, arguments, message):
    with pytest.raises(ParameterError, match=message):
        split(OPERATIONS[operation], arguments)


# ---------------------------------------------------------------------- tools against the API


def test_list_accounts_returns_a_summary_the_json_and_variables(api):
    route = api.get("/v1/accounts").respond(
        json={"object": "list", "data": [account()], "has_more": True, "next_cursor": "c2"}
    )
    messages = run("list_accounts", {"limit": 1})
    request = route.calls.last.request
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert request.headers["user-agent"].startswith("algo-trader-tools-dify/")
    assert request.url.params["limit"] == "1"
    summary = text(messages)
    assert summary.startswith("1 account:")
    assert "Gold master" in summary and "MT5 5012345 @ Broker-Live" in summary and "10,250.50 USD" in summary
    assert "next_cursor" in summary
    [payload] = of_type(messages, MT.JSON)
    assert payload.message.json_object["data"][0]["id"] == ACCOUNT
    assert variables(messages) == {"object": "list", "data": [account()], "has_more": True, "next_cursor": "c2"}


def test_create_copier_posts_the_body(api):
    copier = {
        "id": COPIER,
        "object": "copier",
        "name": "Gold",
        "is_active": True,
        "master_id": ACCOUNT,
        "master": {"id": ACCOUNT, "name": "Gold master"},
        "followers": [],
        "open_copies": 0,
    }
    route = api.post("/v1/copiers").respond(201, json=copier)
    messages = run("create_copier", {"name": "Gold", "master_id": ACCOUNT})
    assert json.loads(route.calls.last.request.content) == {"name": "Gold", "master_id": ACCOUNT}
    assert route.calls.last.request.headers["content-type"] == "application/json"
    assert text(messages) == f"{COPIER}  Gold  active  master: Gold master  followers: 0  open copies: 0"


def test_a_deletion_answers_deleted(api):
    route = api.delete(f"/v1/copiers/{COPIER}/followers/{FOLLOWER}").respond(204)
    messages = run("remove_follower", {"copier_id": COPIER, "follower_id": FOLLOWER, "close_positions": "true"})
    assert route.calls.last.request.url.params["close_positions"] == "true"
    assert text(messages) == "Done: deleted."
    assert variables(messages) == {"deleted": True}


def test_null_fields_are_not_set_as_variables(api):
    api.get(f"/v1/accounts/{ACCOUNT}").respond(json=account(error=None, dedicated_ip=None))
    names = variables(run("get_account", {"account_id": ACCOUNT}))
    assert "error" not in names and "dedicated_ip" not in names and names["status"] == "connected"


def test_validation_errors_name_every_field(api):
    api.patch(f"/v1/copiers/{COPIER}/followers/{FOLLOWER}").respond(
        400,
        json={
            "code": "validation_failed",
            "detail": "lot_value: Use a number above 0 and up to 1000.",
            "errors": [{"path": "/lot_value", "code": "invalid", "message": "Use a number above 0 and up to 1000."}],
            "request_id": "req-9",
        },
    )
    with pytest.raises(AlgoTraderToolsError) as error:
        run("update_follower", {"copier_id": COPIER, "follower_id": FOLLOWER, "lot_value": 5000})
    message = str(error.value)
    assert "validation_failed, HTTP 400" in message
    assert "- /lot_value: Use a number above 0 and up to 1000." in message
    assert "req-9" in message
    assert KEY not in message


def test_a_scope_error_says_what_the_key_lacks(api):
    api.post("/v1/copiers").mock(return_value=problem(403, "insufficient_scope", "This key lacks copiers:write."))
    with pytest.raises(AlgoTraderToolsError, match="copiers:write"):
        run("create_copier", {"name": "Gold", "master_id": ACCOUNT})


def test_a_read_is_retried_once_after_a_gateway_error(api):
    route = api.get("/v1/copiers").mock(
        side_effect=[httpx.Response(503), httpx.Response(200, json={"object": "list", "data": [], "has_more": False})]
    )
    assert text(run("list_copiers", {})) == "No copiers."
    assert route.call_count == 2


def test_a_write_is_never_retried(api):
    route = api.post("/v1/copiers").mock(side_effect=httpx.ConnectError("reset"))
    with pytest.raises(AlgoTraderToolsError, match="Could not reach"):
        run("create_copier", {"name": "Gold", "master_id": ACCOUNT})
    assert route.call_count == 1


def test_copy_events_and_followers_read_well(api):
    api.get(f"/v1/copiers/{COPIER}/events").respond(
        json={
            "object": "list",
            "has_more": False,
            "data": [
                {
                    "id": 7,
                    "object": "copy_event",
                    "action": "open",
                    "master_ticket": 50000001,
                    "ok": True,
                    "detail": {"symbol": "XAUUSD", "side": "buy", "volume": 0.2},
                    "received_at": "2026-12-09T10:00:00Z",
                },
                {
                    "id": 8,
                    "object": "copy_event",
                    "action": "open",
                    "master_ticket": 50000002,
                    "ok": False,
                    "message": "Market closed",
                    "detail": {},
                    "received_at": "2026-12-09T10:01:00Z",
                },
            ],
        },
    )
    summary = text(run("list_copy_events", {"copier_id": COPIER, "follower_id": FOLLOWER}))
    assert "2 copy events:" in summary
    assert "open  ticket 50000001  buy 0.2 XAUUSD  ok" in summary
    assert "failed: Market closed" in summary


# ---------------------------------------------------------------------- provider


def test_provider_rejects_a_key_without_the_prefix():
    with pytest.raises(ToolProviderCredentialValidationError, match="att_"):
        AlgoTraderToolsProvider()._validate_credentials({"api_key": "sk_live_x"})


def test_provider_checks_the_key_against_the_api(api):
    route = api.get("/v1/accounts").respond(json={"object": "list", "data": [], "has_more": False})
    AlgoTraderToolsProvider()._validate_credentials({"api_key": KEY})
    assert route.calls.last.request.url.params["limit"] == "1"


def test_provider_reports_a_rejected_key(api):
    api.get("/v1/accounts").mock(return_value=problem(401, "invalid_api_key", "That isn't a valid API key."))
    with pytest.raises(ToolProviderCredentialValidationError, match="isn't a valid API key"):
        AlgoTraderToolsProvider()._validate_credentials({"api_key": KEY})


@pytest.mark.parametrize("code", ["insufficient_scope", "payment_required"])
def test_provider_accepts_a_real_key_that_cannot_list_accounts(api, code):
    api.get("/v1/accounts").mock(return_value=problem(403 if code == "insufficient_scope" else 402, code, "No."))
    AlgoTraderToolsProvider()._validate_credentials({"api_key": KEY})
