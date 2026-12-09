from typing import Any

from dify_plugin import ToolProvider
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

from att.client import KEY_PREFIX, AlgoTraderToolsClient, ApiError

#: Answers that prove the key is real even though it can't list accounts: a key without accounts:read, or one whose
#: plan payment is open. The tools then report the same problem when they run.
VALID_KEY_ANSWERS = {"insufficient_scope", "payment_required"}


class AlgoTraderToolsProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        api_key = str(credentials.get("api_key") or "").strip()
        if not api_key.startswith(KEY_PREFIX):
            raise ToolProviderCredentialValidationError(
                "This is not an Algo Trader Tools API key. Keys start with att_; create one in the app under API keys."
            )
        try:
            AlgoTraderToolsClient(api_key).call("GET", "/v1/accounts", params={"limit": "1"})
        except ApiError as exc:
            if exc.code in VALID_KEY_ANSWERS:
                return
            raise ToolProviderCredentialValidationError(str(exc)) from None
