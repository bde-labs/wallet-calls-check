# wallet-calls-check

Lint saved EIP-5792 wallet call messages (wallet_sendCalls, wallet_getCallsStatus, wallet_getCapabilities) against the EIP text before you ship them.

[![Checks](https://github.com/bde-labs/wallet-calls-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/wallet-calls-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

A small offline tool that reads one saved wallet message (a JSON file holding a `wallet_sendCalls` request, a `wallet_getCallsStatus` reply or a `wallet_getCapabilities` reply) and checks it against the written rules of EIP-5792 (status Final; text read at blob sha 803d4e65). It reads one file. It never talks to a wallet or a chain and never writes a file.

**What a clean result means.** This checks saved message shapes against the EIP text. It does not test a wallet, does not check atomicity or ordering (those are wallet behaviour), and a clean result is not proof that a wallet will accept the request. Which wallets enforce each rule was not surveyed.

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/wallet-calls-check wallet-calls-check MESSAGE.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/wallet-calls-check
wallet-calls-check MESSAGE.json

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/wallet-calls-check.git && cd wallet-calls-check
python3 -B -m wallet_calls_check samples/clean_send.json
bash check
```

Output of `python3 -B -m wallet_calls_check samples/hex-format.json` (exit code 1):

```text
hex-format params[0].from: 1111111111111111111111111111111111111111 must be 0x followed by 40 hex digits
hex-format params[0].id: 0xzz must be 0x followed by an even number of hex digits
hex-format params[0].calls[0].to: 0x123 must be 0x followed by 40 hex digits
hex-format params[0].calls[0].data: 0xabc must be 0x followed by an even number of hex digits
hex-format params[0].calls[0].value: 0x01 has a leading zero
findings: 5 errors, 0 information
```

## Run

From this folder: `python3 -B -m wallet_calls_check MESSAGE_JSON_FILE` (use `-` to read standard input). `bash check` runs the unit tests and the committed samples, offline.

## Input

A JSON object `{"method": ..., "params": ..., "result": ...}` of at most 1,000,000 bytes. The method is `wallet_sendCalls` (only `params[0]` is read), `wallet_getCallsStatus` or `wallet_getCapabilities` (only `result` is read). Other keys are ignored. A file that cannot be read, is too large, is not JSON, is not an object, or names another method exits 2.

## Output and exit codes

One line per finding, `CHECK-ID PATH: detail`, in the order the fields are read, then `findings: E errors, I information`. Paths look like `params[0].calls[1].to` or `result.receipts[0].status`. Exit 1 if any finding is an error, 0 if there are none or only information (`required-capability`, `status-unlisted`, `repeated-global`), 2 for unreadable input and bad usage (one stderr line, nothing on stdout).

## Rules

- `hex-format`: hex data (`data`, `id`, `blockHash`, `transactionHash`, log `data` and each log topic) is `0x` plus an even number of hex digits; addresses (`to`, `from`, log `address`) are `0x` plus 40 hex digits; quantities (`value`, `blockNumber`, `gasUsed`) are `0x` plus at least one hex digit with no leading zero unless exactly `0x0`. A value that is not a string is also reported.
- `chain-id-leading-zero`: a `chainId`, or a chain id key of a capabilities result, with a leading zero (for example `0x01`); the detail names error code -32602, which a strict wallet answers. Other chain id problems are `hex-format`.
- `send-calls-shape`: `version` is a string; `chainId` is present; `atomicRequired` is present and a JSON boolean (the text "true" is reported); `calls` is a non-empty array of objects that use only the keys `to`, `data`, `value` and `capabilities`; `id`, when present, is a string of at most 8194 characters including `0x`; every capability (in `calls` items and in the top-level `capabilities`) is an object whose `optional`, when present, is a boolean. `required-capability` (information): a capability whose `optional` is not true, which a wallet that lacks it must reject.
- `status-shape` (`wallet_getCallsStatus`): `version`, `id`, `chainId`, `status` and `atomic` are present; `status` is an integer and `atomic` a boolean; `receipts`, when `atomic` is false and present, is an array; status 200 needs a non-empty `receipts`; each receipt has `logs`, `blockHash`, `blockNumber`, `gasUsed` and `transactionHash` and a `status` of `0x0` or `0x1`. `status` 100, 200, 400, 500 and 600 are the table; any other integer in 1xx, 2xx, 4xx or 5xx is `status-unlisted` (information, because the EIP leaves finer codes to other ERCs); any other integer is `status-bad-category`. With `atomic` true the EIP also allows a single receipt object, which is not read here.
- `capabilities-shape` (`wallet_getCapabilities`): the result is an object whose keys are hex chain ids (`0x0` means all chains) with no two keys equal after lowercasing; each value is an object; each capability is an object; `atomic` has a `status` of `supported`, `ready` or `unsupported`. `repeated-global` (information, because the EIP says should): a capability under `0x0` repeated with an equal value under another chain id.

## Not checked

Signatures, calldata, `wallet_showCallsStatus`, error responses, EIP-7702 and ERC-4337 fields, live wallets, and the content of extension capabilities from other ERCs (only that each is an object). The EIP's own examples contain a leading-zero chain id, which is why this check exists; the samples here are written fresh and invented: addresses are repeated digits, ids are repeated bytes and the only URL is https://paymaster.example.invalid.

## Contributing

Bug reports, false positives and new synthetic sample files are welcome. Open an issue at
https://github.com/bde-labs/wallet-calls-check/issues or start a thread at
https://github.com/bde-labs/wallet-calls-check/discussions. Run `bash check` before you send a pull request.
