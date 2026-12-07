import contextlib
import io
import json
import os
import sys
import unittest
from typing import Any, Dict, List, Optional, Union

from wallet_calls_check import rules
from wallet_calls_check.checks import run_checks
from wallet_calls_check.cli import main
from wallet_calls_check.model import parse_message

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDR = "0x" + "1" * 40
HASH = "0x" + "ab" * 32
RECEIPT: Dict[str, Any] = {"logs": [{"address": ADDR, "data": "0x00", "topics": [HASH]}], "status": "0x1", "blockHash": HASH, "blockNumber": "0x10", "gasUsed": "0x5208", "transactionHash": HASH}


def send(**kw: Any) -> Dict[str, Any]:
    p: Dict[str, Any] = {"version": "2.0.0", "id": HASH, "from": ADDR, "chainId": "0x1", "atomicRequired": True, "calls": [{"to": ADDR, "value": "0x0", "data": "0x1234"}]}
    p.update(kw)
    return {"method": "wallet_sendCalls", "params": [p]}


def status(**kw: Any) -> Dict[str, Any]:
    r: Dict[str, Any] = {"version": "2.0.0", "id": HASH, "chainId": "0x1", "status": 200, "atomic": True, "receipts": [dict(RECEIPT)]}
    r.update(kw)
    return {"method": "wallet_getCallsStatus", "result": r}


def caps(result: Any) -> Dict[str, Any]:
    return {"method": "wallet_getCapabilities", "result": result}


def found(doc: Any) -> List[str]:
    parsed, problem = parse_message(json.dumps(doc).encode("ascii"))
    assert parsed is not None, problem
    return [f.check + " " + f.path for f in run_checks(parsed)]


def run(argv: List[str], stdin: Optional[Union[str, bytes]] = None) -> List[Any]:
    out, err = io.StringIO(), io.StringIO()
    saved = sys.stdin
    if stdin is not None:
        raw = stdin if isinstance(stdin, bytes) else stdin.encode("utf-8")
        sys.stdin = io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8")
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(argv)
    finally:
        sys.stdin = saved
    return [code, out.getvalue(), err.getvalue()]


def sample(name: str) -> str:
    return os.path.join(ROOT, "samples", name)


class WalletTests(unittest.TestCase):
    def test_clean_samples_pass(self) -> None:
        for name in ("clean_send.json", "clean_status.json", "clean_capabilities.json"):
            self.assertEqual(run([sample(name)]), [0, "findings: 0 errors, 0 information" + chr(10), ""])

    def test_each_failing_sample_reports_only_its_id(self) -> None:
        for check in rules.CHECK_IDS:
            code, out, err = run([sample(check + ".json")])
            lines = out.split(chr(10))[:-2]
            self.assertTrue(len(lines) > 0, check)
            self.assertEqual(set(x.split()[0] for x in lines), set([check]), check)
            self.assertEqual(code, 0 if check in rules.INFO_IDS else 1, check)
            self.assertEqual(err, "")

    def test_every_sample_has_a_purpose(self) -> None:
        names = sorted(os.listdir(os.path.join(ROOT, "samples")))
        want = sorted([c + ".json" for c in rules.CHECK_IDS] + ["clean_send.json", "clean_status.json", "clean_capabilities.json", "eip_example_request.json", "unknown_method.json", "not_json.txt"])
        self.assertEqual(names, want)

    def test_example_style_request_reports_leading_zero_chain_id(self) -> None:
        code, out, err = run([sample("eip_example_request.json")])
        self.assertEqual(code, 1)
        self.assertEqual(out.split(chr(10))[0], "chain-id-leading-zero params[0].chainId: 0x01 has a leading zero; a strict wallet rejects it with error -32602")
        self.assertEqual(out.split(chr(10))[1], "findings: 1 errors, 0 information")

    def test_hex_quantities(self) -> None:
        for good in ("0x0", "0x1", "0xa", "0xA", "0x10", "0xdeadBEEF"):
            self.assertEqual(found(send(chainId=good)), [], good)
            self.assertEqual(found(send(calls=[{"value": good}])), [], good)
        for bad in ("0x", "1", "0X1", "0xg", "", "0x 1", 1, None, True):
            self.assertEqual(found(send(chainId=bad)), ["hex-format params[0].chainId"], repr(bad))
        for zero in ("0x00", "0x01", "0x0a", "0x0000"):
            self.assertEqual(found(send(chainId=zero)), ["chain-id-leading-zero params[0].chainId"], zero)
            self.assertEqual(found(send(calls=[{"value": zero}])), ["hex-format params[0].calls[0].value"], zero)

    def test_hex_data_and_addresses(self) -> None:
        for good in ("0x", "0x00", "0xabCD", "0x" + "0" * 64):
            self.assertEqual(found(send(calls=[{"data": good}])), [], good)
        for bad in ("0xa", "0xabc", "ab", "0xzz", 5, ["0x00"]):
            self.assertEqual(found(send(calls=[{"data": bad}])), ["hex-format params[0].calls[0].data"], repr(bad))
        for bad in ("0x" + "1" * 39, "0x" + "1" * 41, "1" * 42, "0x" + "g" * 40, None):
            self.assertEqual(found(send(calls=[{"to": bad}])), ["hex-format params[0].calls[0].to"], repr(bad))
            self.assertEqual(found(send(**{"from": bad})), ["hex-format params[0].from"], repr(bad))
        self.assertEqual(found(send(calls=[{"to": "0x" + "A" * 40}])), [])

    def test_send_calls_required_fields(self) -> None:
        for name in ("version", "chainId", "atomicRequired", "calls"):
            doc = send()
            del doc["params"][0][name]
            self.assertEqual(found(doc), ["send-calls-shape params[0]." + name], name)
        self.assertEqual(found(send(version=2)), ["send-calls-shape params[0].version"])
        for value in ("true", 1, None, "false", [True]):
            self.assertEqual(found(send(atomicRequired=value)), ["send-calls-shape params[0].atomicRequired"], repr(value))
        self.assertEqual(found(send(atomicRequired=False)), [])
        for params in ([], {}, "x", [1], None):
            self.assertEqual(found({"method": "wallet_sendCalls", "params": params}), ["send-calls-shape params"], repr(params))
        self.assertEqual(found({"method": "wallet_sendCalls"}), ["send-calls-shape params"])

    def test_send_calls_items_and_id_limit(self) -> None:
        for calls in ([], {}, "x", None):
            self.assertEqual(found(send(calls=calls)), ["send-calls-shape params[0].calls"], repr(calls))
        self.assertEqual(found(send(calls=[5])), ["send-calls-shape params[0].calls[0]"])
        self.assertEqual(found(send(calls=[{}])), [])
        self.assertEqual(found(send(calls=[{"to": ADDR}, {"gas": "0x1", "from": ADDR}])), ["send-calls-shape params[0].calls[1].gas", "send-calls-shape params[0].calls[1].from"])
        self.assertEqual(found(send(id="0x" + "a" * 8192)), [])
        self.assertEqual(found(send(id="0x" + "a" * 8194)), ["send-calls-shape params[0].id"])
        self.assertEqual(found(send(id="0x" + "a" * 8193)), ["send-calls-shape params[0].id", "hex-format params[0].id"])
        self.assertEqual(found(send(id=5)), ["send-calls-shape params[0].id"])

    def test_capabilities_in_requests(self) -> None:
        optional = {"url": "https://paymaster.example.invalid", "optional": True}
        self.assertEqual(found(send(capabilities={"a": optional}, calls=[{"capabilities": {"b": optional}}])), [])
        self.assertEqual(found(send(calls=[{"capabilities": {"b": {"optional": False}}}])), ["required-capability params[0].calls[0].capabilities.b"])
        self.assertEqual(found(send(calls=[{"capabilities": {"b": {}}}])), ["required-capability params[0].calls[0].capabilities.b"])
        self.assertEqual(found(send(capabilities={"b": {"optional": "yes"}})), ["send-calls-shape params[0].capabilities.b.optional", "required-capability params[0].capabilities.b"])
        self.assertEqual(found(send(capabilities={"b": []})), ["send-calls-shape params[0].capabilities.b"])
        self.assertEqual(found(send(capabilities=[])), ["send-calls-shape params[0].capabilities"])
        self.assertEqual(found(send(calls=[{"capabilities": 5}])), ["send-calls-shape params[0].calls[0].capabilities"])
        self.assertEqual(run(["-"], json.dumps(send(capabilities={"b": {}})))[0], 0)

    def test_status_codes(self) -> None:
        for code in (100, 200, 400, 500, 600):
            self.assertEqual(found(status(status=code, receipts=[dict(RECEIPT)])), [], code)
        for code in (101, 150, 299, 404, 599):
            self.assertEqual(found(status(status=code)), ["status-unlisted result.status"], code)
        for code in (0, 99, 300, 399, 601, 700, -200):
            self.assertEqual(found(status(status=code)), ["status-bad-category result.status"], code)
        for bad in ("200", 200.0, True, None, [200]):
            self.assertEqual(found(status(status=bad)), ["status-shape result.status"], repr(bad))
        self.assertEqual(run(["-"], json.dumps(status(status=150)))[0], 0)
        self.assertEqual(run(["-"], json.dumps(status(status=300)))[0], 1)

    def test_status_required_fields_and_receipts(self) -> None:
        for name in ("version", "id", "chainId", "status", "atomic"):
            doc = status()
            del doc["result"][name]
            self.assertEqual(found(doc), ["status-shape result." + name], name)
        for bad in ("true", 1, None):
            self.assertEqual(found(status(atomic=bad)), ["status-shape result.atomic"], repr(bad))
        self.assertEqual(found(status(atomic=False, receipts=[dict(RECEIPT)])), [])
        self.assertEqual(found(status(atomic=False, receipts={})), ["status-shape result.receipts"])
        self.assertEqual(found(status(atomic=True, receipts={})), [])
        self.assertEqual(found(status(receipts=[])), ["status-shape result.receipts"])
        doc = status()
        del doc["result"]["receipts"]
        self.assertEqual(found(doc), ["status-shape result.receipts"])
        self.assertEqual(found(dict(doc, result=dict(doc["result"], status=100))), [])
        self.assertEqual(found({"method": "wallet_getCallsStatus", "result": []}), ["status-shape result"])
        self.assertEqual(found({"method": "wallet_getCallsStatus"}), ["status-shape result"])

    def test_receipt_fields(self) -> None:
        def with_receipt(**kw: Any) -> List[str]:
            r = dict(RECEIPT)
            r.update(kw)
            return found(status(receipts=[r]))
        for good in ("0x0", "0x1"):
            self.assertEqual(with_receipt(status=good), [])
        for bad in ("0x2", "0x01", "1", 1, None, "0X1"):
            self.assertEqual(with_receipt(status=bad), ["status-shape result.receipts[0].status"], repr(bad))
        for name in ("logs", "blockHash", "blockNumber", "gasUsed", "transactionHash", "status"):
            r = dict(RECEIPT)
            del r[name]
            self.assertEqual(found(status(receipts=[r])), ["status-shape result.receipts[0]" + (".status" if name == "status" else "")], name)
        self.assertEqual(with_receipt(blockHash="0xabc"), ["hex-format result.receipts[0].blockHash"])
        self.assertEqual(with_receipt(transactionHash=5), ["hex-format result.receipts[0].transactionHash"])
        self.assertEqual(with_receipt(blockNumber="0x01"), ["hex-format result.receipts[0].blockNumber"])
        self.assertEqual(with_receipt(gasUsed="21000"), ["hex-format result.receipts[0].gasUsed"])
        self.assertEqual(found(status(receipts=[5, dict(RECEIPT)])), ["status-shape result.receipts[0]"])

    def test_receipt_logs(self) -> None:
        def with_logs(logs: Any) -> List[str]:
            return found(status(receipts=[dict(RECEIPT, logs=logs)]))
        self.assertEqual(with_logs([]), [])
        self.assertEqual(with_logs([{"address": ADDR, "data": "0x", "topics": []}]), [])
        self.assertEqual(with_logs([{"address": "0x12", "data": "0x0", "topics": ["0x1", HASH, 7]}]), [
            "hex-format result.receipts[0].logs[0].address", "hex-format result.receipts[0].logs[0].data",
            "hex-format result.receipts[0].logs[0].topics[0]", "hex-format result.receipts[0].logs[0].topics[2]"])
        self.assertEqual(with_logs({}), ["status-shape result.receipts[0].logs"])
        self.assertEqual(with_logs([5]), ["status-shape result.receipts[0].logs[0]"])
        self.assertEqual(with_logs([{"topics": "x"}]), ["status-shape result.receipts[0].logs[0].topics"])

    def test_capabilities_result(self) -> None:
        self.assertEqual(found(caps({})), [])
        self.assertEqual(found(caps({"0x0": {}, "0x1": {"atomic": {"status": "supported"}}, "0xA": {"atomic": {"status": "unsupported"}}})), [])
        for good in ("supported", "ready", "unsupported"):
            self.assertEqual(found(caps({"0x1": {"atomic": {"status": good}}})), [], good)
        for bad in ("maybe", "", None, 1, "Supported"):
            self.assertEqual(found(caps({"0x1": {"atomic": {"status": bad}}})), ["capabilities-shape result.0x1.atomic.status"], repr(bad))
        self.assertEqual(found(caps({"0x1": {"atomic": {}}})), ["capabilities-shape result.0x1.atomic.status"])
        self.assertEqual(found(caps({"0x1": []})), ["capabilities-shape result.0x1"])
        self.assertEqual(found(caps({"0x1": {"flow": 5}})), ["capabilities-shape result.0x1.flow"])
        self.assertEqual(found(caps({"0x1": {"flow": {"anything": [1, {}]}}})), [])
        for bad in ("1", "0x", "0xzz", "mainnet"):
            self.assertEqual(found(caps({bad: {}})), ["hex-format result." + bad])
        self.assertEqual(found(caps({"0x01": {}})), ["chain-id-leading-zero result.0x01"])
        for result in ([], "x", None, 5):
            self.assertEqual(found(caps(result)), ["capabilities-shape result"], repr(result))

    def test_duplicate_chain_ids(self) -> None:
        pair = '{"method": "wallet_getCapabilities", "result": {"0xa": {}, "0xA": {}}}'
        self.assertEqual(run(["-"], pair)[1].split(chr(10))[0], "capabilities-shape result.0xA: chain ids 0xa and 0xA are the same after lowercasing")
        same_text = '{"method": "wallet_getCapabilities", "result": {"0xa": {}, "0xa": {}}}'
        self.assertEqual(run(["-"], same_text)[1].split(chr(10))[0], "capabilities-shape result.0xa: chain id 0xa appears more than once")
        self.assertEqual(run(["-"], '{"method": "wallet_getCallsStatus", "result": {"a": 1, "a": 2}}')[0], 1)

    def test_repeated_global_capabilities(self) -> None:
        flow = {"supported": True}
        self.assertEqual(found(caps({"0x0": {"flow": flow}, "0x1": {"flow": {"supported": True}}})), ["repeated-global result.0x1.flow"])
        self.assertEqual(found(caps({"0x0": {"flow": flow}, "0x1": {"flow": {"supported": False}}})), [])
        self.assertEqual(found(caps({"0x0": {"flow": flow}, "0x1": {"other": flow}})), [])
        self.assertEqual(found(caps({"0x1": {"flow": flow}, "0xa": {"flow": flow}})), [])
        self.assertEqual(found(caps({"0x0": {"a": {"x": 1, "y": 2}}, "0x2": {"a": {"y": 2, "x": 1}}})), ["repeated-global result.0x2.a"])
        self.assertEqual(found(caps({"0x0": {"a": {"x": True}}, "0x2": {"a": {"x": 1}}})), [])
        self.assertEqual(run(["-"], json.dumps(caps({"0x0": {"flow": flow}, "0x1": {"flow": flow}})))[0], 0)

    def test_unreadable_input_and_usage(self) -> None:
        for argv in ([], ["a", "b"], [""], ["--bogus"], ["-x"]):
            self.assertEqual(run(argv), [2, "", rules.USAGE + chr(10)])
        code, out, err = run([sample("unknown_method.json")])
        self.assertEqual((code, out), (2, ""))
        self.assertTrue(err.endswith(": unknown method wallet_showCallsStatus" + chr(10)))
        self.assertTrue(run([sample("not_json.txt")])[2].endswith(": not JSON" + chr(10)))
        code, out, err = run([sample("missing.json")])
        self.assertEqual((code, out), (2, ""))
        self.assertTrue(err.endswith("cannot read the file" + chr(10)))
        for blob, reason in (("[]", "the top level must be a JSON object"), ("{}", "unknown method (none)"), ('{"method": 5}', "unknown method (none)"),
                             ('{"method": "x" }', "unknown method x"), ("[" * 100000, "not JSON"), ("", "not JSON")):
            self.assertEqual(run(["-"], blob), [2, "", "error: -: " + reason + chr(10)])
        code, out, err = run(["-"], " " * (rules.MAX_BYTES + 1))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("too large", err)

    def test_only_the_relevant_part_is_read_and_paths_are_cut(self) -> None:
        doc = send()
        doc["result"] = 5
        self.assertEqual(found(doc), [])
        doc = status()
        doc["params"] = 5
        self.assertEqual(found(doc), [])
        key = "k" * 60
        out = str(run(["-"], json.dumps(caps({key: {}})))[1])
        self.assertIn("result." + "k" * 40 + "...", out)
        self.assertNotIn("k" * 41, out)
        code, out, err = run(["-"], json.dumps(send(chainId="0x01", atomicRequired="no")))
        self.assertEqual(code, 1)
        self.assertEqual([x.split()[0] for x in out.split(chr(10))[:-2]], ["chain-id-leading-zero", "send-calls-shape"])
        self.assertEqual(out.split(chr(10))[-2], "findings: 2 errors, 0 information")


if __name__ == "__main__":
    unittest.main()
