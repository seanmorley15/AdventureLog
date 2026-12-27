# Endurain

[Endurain](https://docs.endurain.com/) is a self-hosted fitness tracker. Connect it to import your Endurain activities into the visits of your locations, GPS track included.

**What you need:** Endurain 0.22 or newer. The image on codeberg.org stops before 0.22; newer versions are published at `ghcr.io/endurain-project/endurain`.

**Who sets it up:** each user connects their own Endurain account. The AdventureLog server admin doesn't need to do anything.

::: warning Connected before AdventureLog v0.14.1?
Older versions signed in with your Endurain password. That connection was removed when AdventureLog was updated, so connect again with an API key. The activities you already imported are kept, but the import list no longer marks them as imported, so take care not to import them twice.
:::

## Connect your account

1. In Endurain, go to **Settings → Security → Sessions & access → API keys** and create a key with the `activities:read` scope. Copy it right away: Endurain shows it only once.
2. In AdventureLog, go to **Settings → Integrations → Endurain** and choose **Connect**.
3. Enter your Endurain **Server URL**, for example `https://endurain.example.com`, and the **API key**, then choose **Connect**.

AdventureLog's server connects to Endurain, so use an address that server can reach, preferably over HTTPS. `localhost` and `127.0.0.1` usually don't work in Docker.

AdventureLog keeps the key on its server and never sends it to your browser. With only the `activities:read` scope, the key can't change anything in Endurain.

### When the key expires

Every Endurain API key expires, after 365 days unless the Endurain admin changed it. When it does, create a new key, then disconnect Endurain in AdventureLog and connect again.

## Use it

1. Open a location and add or edit a visit with dates.
2. Choose **Add activity** on the visit, then **Endurain**.
3. Import an activity. AdventureLog fetches its GPS track from Endurain and attaches it to the visit as a GPX file.

## Troubleshooting

| Problem | Fix |
| ------- | --- |
| Can't connect | Check the URL and that the AdventureLog server can reach it. See [An integration can't connect](../troubleshooting/common_issues.md#an-integration-can-t-connect). |
| "Endurain didn't accept the API key" | The key is wrong, expired, or was revoked. Create a new one, then disconnect and connect again in **Settings → Integrations**. |
| "This API key can't read activities" | Create a key with the `activities:read` scope and connect with that one. |
| "This doesn't look like Endurain 0.22 or newer" | Check that the URL is Endurain's own address, and update Endurain if it is older. |
| "Endurain is busy or finishing an upgrade" | Wait until Endurain has finished, then try again. |
| An activity is imported without a track | Endurain has no GPS track for it, such as a treadmill run. Its totals are still imported. |

For more about API keys, see Endurain's [authentication guide](https://docs.endurain.com/developer-guide/authentication/).
