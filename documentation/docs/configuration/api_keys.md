# API Keys

API keys let you authenticate with AdventureLog's REST API without using a session cookie. This is useful for scripts, integrations, or any programmatic access to your data.

## Creating an API Key

1. Go to **Settings → Account and security** (or navigate to `/settings?tab=security`)
2. Enter a descriptive name for the key (e.g. `home-automation`, `backup-script`)
3. Click **Create Key**

The full key is displayed **once** immediately after creation. Copy it now — it cannot be retrieved again. Only a prefix (e.g. `al_xxxxxxxx…`) is stored and shown afterward for identification purposes.

## Using an API Key

Include the key in every request using either of these headers:

**Preferred:**

```http
X-API-Key: al_your_key_here
```

**Alternative:**

```http
Authorization: Api-Key al_your_key_here
```

### Example with `curl`

```bash
curl https://your-adventurelog-instance.com/api/locations/ \
  -H "X-API-Key: al_your_key_here"
```

### Example with Python

```python
import requests

headers = {"X-API-Key": "al_your_key_here"}
response = requests.get("https://your-adventurelog-instance.com/api/locations/", headers=headers)
print(response.json())
```

List endpoints such as `/api/locations/` are paged: the response is `{"count", "next", "previous", "results"}`, and `next` is the address of the following page.

### Create a location with visits

Send a `visits` list to `POST /api/locations/` to create a location and its visits together:

```bash
curl https://your-adventurelog-instance.com/api/locations/ \
  -H "X-API-Key: al_your_key_here" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Museum",
    "visits": [{
      "start_date": "2025-11-13T09:00:00+01:00",
      "end_date": "2025-11-13T17:00:00+01:00",
      "timezone": "Europe/Madrid",
      "notes": "First visit"
    }]
  }'
```

Each nested visit belongs to the new location, so leave out its `id` and `location` fields. The response includes the saved visits with their generated IDs and parent location ID. If any visit is invalid or cannot be saved, the location and visits are not created.

The `visits` list is optional and may be empty. To add a visit to an existing location, use `POST /api/visits/` with its `location` ID.

## Browse the API

Every endpoint is documented at `https://your-adventurelog-instance.com/api/docs/` (Swagger UI), with a single-page version at `/api/docs/redoc/` and the OpenAPI document at `/api/schema/`. Click **Authorize** and paste your key to try requests from the page.

Errors always have the same body, so a script can check `code`:

```json
{ "detail": "Not found.", "code": "not_found" }
```

## Managing Keys

All your keys are listed under **Settings → Account and security** (or `GET /api/account/api-keys/`). Each entry shows:

| Field         | Description                                                 |
| ------------- | ----------------------------------------------------------- |
| **Name**      | The label you gave the key                                  |
| **Prefix**    | Short identifier (e.g. `al_xxxxxxxx…`)                      |
| **Created**   | When the key was generated                                  |
| **Last Used** | The most recent request that used the key (or _Never used_) |

## Revoking a Key

Click **Revoke** next to any key to permanently delete it. Revoked keys stop working immediately. There is no way to restore a revoked key.

## Security Notes

- Raw key values are never stored — only a SHA-256 hash is kept on the server. Keys created by older versions, which were stored with salted PBKDF2, are moved to the new hash the first time they are used.
- API key requests bypass CSRF checks, so keep your keys secure and treat them like passwords.
- Create separate keys for separate use cases so you can revoke individual access without affecting others.
- If a key is ever exposed, revoke it immediately and generate a new one.
