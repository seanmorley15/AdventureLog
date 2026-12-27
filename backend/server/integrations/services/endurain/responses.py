"""Reading the bodies Endurain sends back. Its errors are RFC 9457 problems."""

import requests

from integrations.errors import IntegrationError


def invalid_response() -> IntegrationError:
    """An older Endurain answers a route it doesn't have with its web app, as does another site."""
    return IntegrationError(
        "This doesn't look like Endurain 0.22 or newer. Check the address and version.",
        code='endurain.invalid_response',
    )


def read_json(response: requests.Response, failure: str):
    """The JSON body. An error status raises, with Endurain's own explanation or else ``failure``."""
    try:
        data = response.json()
    except ValueError as exc:
        raise invalid_response() from exc
    if response.status_code >= 400:
        problem = data if isinstance(data, dict) else {}
        raise IntegrationError(
            str(problem.get('detail') or problem.get('title') or failure),
            code='endurain.fetch_failed',
            status_code=response.status_code,
        )
    return data
