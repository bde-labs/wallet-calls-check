import json
from typing import Any, Dict, List, NamedTuple

from . import rules
from .model import Obj, show


class Finding(NamedTuple):
    check: str
    path: str
    detail: str


class Sink:
    def __init__(self) -> None:
        self.items: List[Finding] = []

    def add(self, check: str, path: str, detail: str) -> None:
        self.items.append(Finding(check, path, detail))


def sub(path: str, key: str) -> str:
    return path + "." + show(key)


def is_hex(text: str) -> bool:
    return all(c in rules.HEX for c in text)


def hex_data(sink: Sink, path: str, value: Any) -> None:
    if not isinstance(value, str):
        sink.add("hex-format", path, "must be a hex string")
    elif not value.startswith("0x") or len(value) % 2 != 0 or not is_hex(value[2:]):
        sink.add("hex-format", path, "%s must be 0x followed by an even number of hex digits" % show(value))


def address(sink: Sink, path: str, value: Any) -> None:
    if not isinstance(value, str):
        sink.add("hex-format", path, "must be a hex string")
    elif not value.startswith("0x") or len(value) != 42 or not is_hex(value[2:]):
        sink.add("hex-format", path, "%s must be 0x followed by 40 hex digits" % show(value))


def quantity(sink: Sink, path: str, value: Any, chain: bool = False) -> None:
    if not isinstance(value, str):
        sink.add("hex-format", path, "must be a hex string")
    elif not value.startswith("0x") or len(value) < 3 or not is_hex(value[2:]):
        sink.add("hex-format", path, "%s must be 0x followed by at least one hex digit" % show(value))
    elif len(value) > 3 and value[2] == "0":
        if chain:
            sink.add("chain-id-leading-zero", path, "%s has a leading zero; a strict wallet rejects it with error %s" % (show(value), rules.ERROR_CODE))
        else:
            sink.add("hex-format", path, "%s has a leading zero" % show(value))


def capabilities(sink: Sink, path: str, value: Any) -> None:
    if not isinstance(value, dict):
        sink.add("send-calls-shape", path, "capabilities must be an object")
        return
    for name, cap in value.items():
        here = sub(path, name)
        if not isinstance(cap, dict):
            sink.add("send-calls-shape", here, "a capability must be an object")
            continue
        if "optional" in cap and not isinstance(cap["optional"], bool):
            sink.add("send-calls-shape", here + ".optional", "optional must be a boolean")
        if cap.get("optional") is not True:
            sink.add("required-capability", here, "capability %s is required (optional is not true); a wallet that does not support it must reject the request" % show(name))


def check_send(sink: Sink, params: Any) -> None:
    if not isinstance(params, list) or len(params) == 0 or not isinstance(params[0], dict):
        sink.add("send-calls-shape", "params", "params must be an array whose first item is an object")
        return
    p, base = params[0], "params[0]"
    if "version" not in p:
        sink.add("send-calls-shape", base + ".version", "version is missing")
    elif not isinstance(p["version"], str):
        sink.add("send-calls-shape", base + ".version", "version must be a string")
    if "chainId" not in p:
        sink.add("send-calls-shape", base + ".chainId", "chainId is missing")
    else:
        quantity(sink, base + ".chainId", p["chainId"], True)
    if "atomicRequired" not in p:
        sink.add("send-calls-shape", base + ".atomicRequired", "atomicRequired is missing")
    elif not isinstance(p["atomicRequired"], bool):
        sink.add("send-calls-shape", base + ".atomicRequired", "atomicRequired must be a JSON boolean")
    if "from" in p:
        address(sink, base + ".from", p["from"])
    if "id" in p:
        if not isinstance(p["id"], str):
            sink.add("send-calls-shape", base + ".id", "id must be a string")
        else:
            if len(p["id"]) > rules.MAX_ID_CHARS:
                sink.add("send-calls-shape", base + ".id", "id is longer than 4096 bytes (%d characters with 0x)" % rules.MAX_ID_CHARS)
            hex_data(sink, base + ".id", p["id"])
    if "capabilities" in p:
        capabilities(sink, base + ".capabilities", p["capabilities"])
    calls = p.get("calls")
    if not isinstance(calls, list) or len(calls) == 0:
        sink.add("send-calls-shape", base + ".calls", "calls must be a non-empty array")
        return
    for i, call in enumerate(calls):
        here = "%s.calls[%d]" % (base, i)
        if not isinstance(call, dict):
            sink.add("send-calls-shape", here, "a call must be an object")
            continue
        for key in call:
            if key not in rules.SEND_KEYS:
                sink.add("send-calls-shape", sub(here, key), "key %s is not allowed in a call" % show(key))
        if "to" in call:
            address(sink, here + ".to", call["to"])
        if "data" in call:
            hex_data(sink, here + ".data", call["data"])
        if "value" in call:
            quantity(sink, here + ".value", call["value"])
        if "capabilities" in call:
            capabilities(sink, here + ".capabilities", call["capabilities"])


def check_receipt(sink: Sink, here: str, receipt: Any) -> None:
    if not isinstance(receipt, dict):
        sink.add("status-shape", here, "a receipt must be an object")
        return
    for name in ("logs", "blockHash", "blockNumber", "gasUsed", "transactionHash"):
        if name not in receipt:
            sink.add("status-shape", here, "receipt has no %s" % name)
    if receipt.get("status") not in rules.RECEIPT_STATUSES:
        sink.add("status-shape", here + ".status", "receipt status must be 0x0 or 0x1")
    for name in ("blockHash", "transactionHash"):
        if name in receipt:
            hex_data(sink, sub(here, name), receipt[name])
    for name in ("blockNumber", "gasUsed"):
        if name in receipt:
            quantity(sink, sub(here, name), receipt[name])
    logs = receipt.get("logs")
    if "logs" in receipt and not isinstance(logs, list):
        sink.add("status-shape", here + ".logs", "logs must be an array")
    for j, log in enumerate(logs if isinstance(logs, list) else []):
        lpath = "%s.logs[%d]" % (here, j)
        if not isinstance(log, dict):
            sink.add("status-shape", lpath, "a log must be an object")
            continue
        if "address" in log:
            address(sink, lpath + ".address", log["address"])
        if "data" in log:
            hex_data(sink, lpath + ".data", log["data"])
        topics = log.get("topics")
        if "topics" in log and not isinstance(topics, list):
            sink.add("status-shape", lpath + ".topics", "topics must be an array")
        for k, topic in enumerate(topics if isinstance(topics, list) else []):
            hex_data(sink, "%s.topics[%d]" % (lpath, k), topic)


def check_status(sink: Sink, res: Any) -> None:
    if not isinstance(res, dict):
        sink.add("status-shape", "result", "result must be an object")
        return
    for name in ("version", "id", "chainId", "status", "atomic"):
        if name not in res:
            sink.add("status-shape", sub("result", name), "%s is missing" % name)
    if "id" in res:
        hex_data(sink, "result.id", res["id"])
    if "chainId" in res:
        quantity(sink, "result.chainId", res["chainId"], True)
    code = res.get("status")
    if "status" in res:
        if isinstance(code, bool) or not isinstance(code, int):
            sink.add("status-shape", "result.status", "status must be an integer")
        elif code in rules.STATUS_TABLE:
            pass
        elif code // 100 in rules.STATUS_CATEGORIES:
            sink.add("status-unlisted", "result.status", "status %d is in a known category but not in the table 100, 200, 400, 500, 600" % code)
        else:
            sink.add("status-bad-category", "result.status", "status %d is not in category 1xx, 2xx, 4xx or 5xx" % code)
    if "atomic" in res and not isinstance(res["atomic"], bool):
        sink.add("status-shape", "result.atomic", "atomic must be a boolean")
    receipts = res.get("receipts")
    if res.get("atomic") is False and "receipts" in res and not isinstance(receipts, list):
        sink.add("status-shape", "result.receipts", "receipts must be an array when atomic is false")
    if isinstance(code, int) and not isinstance(code, bool) and code == 200 and ("receipts" not in res or (isinstance(receipts, list) and len(receipts) == 0)):
        sink.add("status-shape", "result.receipts", "status 200 needs a non-empty receipts array")
    for i, receipt in enumerate(receipts if isinstance(receipts, list) else []):
        check_receipt(sink, "result.receipts[%d]" % i, receipt)


def same(a: Any, b: Any) -> bool:
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def check_capabilities(sink: Sink, res: Any) -> None:
    if not isinstance(res, dict):
        sink.add("capabilities-shape", "result", "result must be an object")
        return
    for key in res.dups if isinstance(res, Obj) else []:
        sink.add("capabilities-shape", sub("result", key), "chain id %s appears more than once" % show(key))
    seen: Dict[str, str] = {}
    for key in res:
        low = key.lower()
        if low in seen and seen[low] != key:
            sink.add("capabilities-shape", sub("result", key), "chain ids %s and %s are the same after lowercasing" % (show(seen[low]), show(key)))
        seen.setdefault(low, key)
    for key, value in res.items():
        here = sub("result", key)
        quantity(sink, here, key, True)
        if not isinstance(value, dict):
            sink.add("capabilities-shape", here, "the value for a chain id must be an object")
            continue
        for name, cap in value.items():
            if not isinstance(cap, dict):
                sink.add("capabilities-shape", sub(here, name), "a capability must be an object")
            elif name == "atomic" and cap.get("status") not in rules.ATOMIC_STATUSES:
                sink.add("capabilities-shape", here + ".atomic.status", "atomic status must be supported, ready or unsupported")
    zero = next((v for k, v in res.items() if k.lower() == "0x0" and isinstance(v, dict)), {})
    for key, value in res.items():
        if key.lower() == "0x0" or not isinstance(value, dict):
            continue
        for name, cap in value.items():
            if name in zero and same(zero[name], cap):
                sink.add("repeated-global", sub(sub("result", key), name), "capability %s has the same value under 0x0; the EIP says to list capabilities supported on all chains once under 0x0" % show(name))


def run_checks(doc: Obj) -> List[Finding]:
    sink = Sink()
    method = doc["method"]
    if method == "wallet_sendCalls":
        check_send(sink, doc.get("params"))
    elif method == "wallet_getCallsStatus":
        check_status(sink, doc.get("result"))
    else:
        check_capabilities(sink, doc.get("result"))
    return sink.items


def render(findings: List[Finding]) -> str:
    errors = [f for f in findings if f.check not in rules.INFO_IDS]
    lines = ["%s %s: %s" % (f.check, f.path, f.detail) for f in findings]
    lines.append("findings: %d errors, %d information" % (len(errors), len(findings) - len(errors)))
    return "".join(x + chr(10) for x in lines)
