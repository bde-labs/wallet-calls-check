MAX_BYTES = 1000000
USAGE = "error: expected one argument: MESSAGE_JSON_FILE or -"
METHODS = ("wallet_sendCalls", "wallet_getCallsStatus", "wallet_getCapabilities")
HEX = "0123456789abcdefABCDEF"
SEND_KEYS = ("to", "data", "value", "capabilities")
STATUS_TABLE = (100, 200, 400, 500, 600)
STATUS_CATEGORIES = (1, 2, 4, 5)
ATOMIC_STATUSES = ("supported", "ready", "unsupported")
RECEIPT_STATUSES = ("0x0", "0x1")
MAX_ID_CHARS = 8194
ERROR_CODE = "-32602"
INFO_IDS = ("required-capability", "status-unlisted", "repeated-global")
CHECK_IDS = (
    "hex-format", "chain-id-leading-zero", "send-calls-shape", "required-capability",
    "status-shape", "status-unlisted", "status-bad-category", "capabilities-shape", "repeated-global",
)
