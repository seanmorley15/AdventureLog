# Environment Variables

AdventureLog configuration is driven by environment variables. The file you edit depends on your install type:

| Install type        | Env file        | Compose file                         |
| ------------------- | --------------- | ------------------------------------ |
| Standard Deployment | `.env`          | `docker-compose.yml`                 |
| Advanced Deployment | `.env.advanced` | `docker/docker-compose.advanced.yml` |
| Traefik             | `.env.advanced` | `docker/docker-compose.traefik.yaml` |
| Development         | `.env`          | `docker/docker-compose.dev.yml`      |

Validate before deploying:

```bash
bash scripts/validate-env.sh
# or for Standard Deployment:
bash scripts/validate-env.sh .env
```

::: tip Standard Deployment minimal setup
Standard Deployment only requires `POSTGRES_PASSWORD` in `.env`. URLs, `SECRET_KEY`, and admin defaults are derived at container startup. See [Standard Deployment](../install/standard.md).
:::

<TableFilter label="Filter variables, for example: S3, email, RATE_LIMIT" />

## URL and networking

These variables control how the browser, SvelteKit SSR, and Django talk to each other.

| Variable               | Required  | Used by                     | Description                                                                                                                                                                               | Default                                       |
| ---------------------- | --------- | --------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------- |
| `SITE_URL`             | No        | Both                        | Single public URL when frontend and backend share one domain. Derives `ORIGIN`, `FRONTEND_URL`, `PUBLIC_URL`, and `CSRF_TRUSTED_ORIGINS` when those are unset.                            | —                                             |
| `PUBLIC_SERVER_URL`    | Yes       | Frontend SSR                | Internal backend URL for server-side requests. **Keep `http://server:8000` in Advanced Deployment.** Standard Deployment uses `http://127.0.0.1:8000`.                                    | `http://server:8000`                          |
| `ORIGIN`               | Sometimes | Frontend                    | Public frontend origin (needed without HTTPS).                                                                                                                                            | `http://localhost:8015`                       |
| `FRONTEND_URL`         | Yes       | Backend                     | Public frontend URL for emails and redirects.                                                                                                                                             | `http://localhost:8015`                       |
| `PUBLIC_URL`           | Yes       | Backend                     | Public backend URL for media and OAuth callbacks.                                                                                                                                         | `http://localhost:8016`                       |
| `CSRF_TRUSTED_ORIGINS` | Yes       | Backend                     | Comma-separated browser origins allowed to submit forms.                                                                                                                                  | `http://localhost:8015,http://localhost:8016` |
| `FRONTEND_PORT`        | Yes       | Compose                     | Host port for the frontend container.                                                                                                                                                     | `8015`                                        |
| `BACKEND_PORT`         | Yes       | Compose                     | Host port for the backend container.                                                                                                                                                      | `8016`                                        |
| `HOST_PORT`            | No        | Standard Deployment compose | Host port mapped to the single-container stack.                                                                                                                                           | `8015`                                        |
| `BODY_SIZE_LIMIT`      | Yes       | Frontend                    | Maximum upload size (such as a backup restore): bytes, or with a `K`, `M` or `G` suffix, or `Infinity`. Standard Deployment applies it to its built-in nginx too, and defaults to `100M`. | `Infinity`                                    |

See [Advanced Deployment](../install/docker.md#urls) for what each URL setting does.

## Database (PostgreSQL / PostGIS)

| Variable                           | Required | Description                                                                                                                                                                                                                              | Default       |
| ---------------------------------- | -------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------- |
| `PGHOST`                           | Yes      | Database hostname inside Docker network.                                                                                                                                                                                                 | `db`          |
| `POSTGRES_DB` / `PGDATABASE`       | Yes      | Database name.                                                                                                                                                                                                                           | `database`    |
| `POSTGRES_USER` / `PGUSER`         | Yes      | Database user.                                                                                                                                                                                                                           | `adventure`   |
| `POSTGRES_PASSWORD` / `PGPASSWORD` | Yes      | Database password. Change in production.                                                                                                                                                                                                 | `changeme123` |
| `PGPORT`                           | No       | Database port.                                                                                                                                                                                                                           | `5432`        |
| `PG_CONN_MAX_AGE`                  | No       | Seconds to reuse database connections between requests (`0` closes after each request). When `DEBUG` is on, this is forced to `0` unless the variable is set explicitly — Django's `runserver` cannot reuse connections across requests. | `300`         |

## Django core

| Variable                | Required | Description                                                                                                                                                                                                             | Default             |
| ----------------------- | -------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------- |
| `SECRET_KEY`            | Yes      | Django secret key. Auto-generated in Standard Deployment if unset.                                                                                                                                                      | `changeme123`       |
| `DEBUG`                 | No       | Enable debug mode. Use `False` in production.                                                                                                                                                                           | `False`             |
| `DJANGO_ADMIN_USERNAME` | Yes      | First-boot superuser username.                                                                                                                                                                                          | `admin`             |
| `DJANGO_ADMIN_PASSWORD` | No       | First-boot superuser password. Leave empty, or set a weak one such as `admin`, and a random password is generated on first start and printed once in the logs (`docker compose logs app \| grep -A3 "Admin username"`). | empty (generated)   |
| `DJANGO_ADMIN_EMAIL`    | Yes      | First-boot superuser email.                                                                                                                                                                                             | `admin@example.com` |
| `GUNICORN_WORKERS`      | No       | Gunicorn worker processes. Use `1` on small hosts; `(2 × CPU) + 1` on larger servers.                                                                                                                                   | `2`                 |
| `GUNICORN_THREADS`      | No       | Threads per Gunicorn worker. Each thread holds its own database connection.                                                                                                                                             | `4`                 |
| `GUNICORN_TIMEOUT`      | No       | Seconds a Gunicorn worker may spend on one request before it is restarted.                                                                                                                                              | `120`               |
| `GUNICORN_MAX_REQUESTS` | No       | Requests after which a Gunicorn worker is restarted, so memory grown by a heavy request is returned. `0` never restarts. Each restart can fail one in-flight request, so keep it high.                                  | `10000`             |
| `WORKER_ENABLED`        | No       | Set to `false` to idle the [background worker](background_jobs.md) in this container.                                                                                                                                   | `true`              |
| `WORKER_CONCURRENCY`    | No       | Background jobs the worker runs at the same time.                                                                                                                                                                       | `3`                 |
| `JOB_RESULT_TTL_HOURS`  | No       | Hours a finished export stays downloadable.                                                                                                                                                                             | `24`                |
| `SKIP_WORLD_DATA`       | No       | Set to `1` to skip the first-boot `download_countries` import (saves RAM; world travel data loads later).                                                                                                               | unset               |

## Caching

See [Caching](caching.md) for what is cached and how to use Redis.

| Variable                     | Required   | Description                                                                                                                                                                                                                                                                                                                     | Default                                          |
| ---------------------------- | ---------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------ |
| `CACHE_BACKEND`              | No         | `memcached` (bundled in the image), `redis`, `locmem`, or `dummy`.                                                                                                                                                                                                                                                              | `memcached`                                      |
| `MEMCACHED_LOCATION`         | No         | Memcached address when `CACHE_BACKEND=memcached`.                                                                                                                                                                                                                                                                               | `127.0.0.1:11211`                                |
| `REDIS_URL`                  | With Redis | Redis connection URL when `CACHE_BACKEND=redis`.                                                                                                                                                                                                                                                                                | `redis://127.0.0.1:6379/0`                       |
| `CACHE_KEY_PREFIX`           | No         | Prefix for cache keys. Set it if several apps share one cache server.                                                                                                                                                                                                                                                           | empty                                            |
| `EXTERNAL_API_CACHE_TIMEOUT` | No         | Seconds that geocoding, places and similar lookups are cached.                                                                                                                                                                                                                                                                  | `86400`                                          |
| `OSM_CACHE_TIMEOUT`          | No         | Seconds that OpenStreetMap lookups (Nominatim or Photon search and reverse geocoding, Overpass recommendations) are cached. Google Maps results are never cached, as Google's terms require.                                                                                                                                    | `86400`                                          |
| `PDF_MAP_TILES`              | No         | Draw map tiles into exported PDFs (the Trip Book and Field Guide). Set to `false` to never contact a tile server; the maps are then drawn without a basemap.                                                                                                                                                                    | `true`                                           |
| `PDF_MAP_TILE_URL`           | No         | The tile server for PDF maps, with `{z}`, `{x}` and `{y}`. An `@2x` in the URL is read as retina tiles. The default is the OpenStreetMap tile server, whose [usage policy](https://operations.osmfoundation.org/policies/tiles/) is for light use: point this at your own or a paid tile server if you export many large trips. | `https://tile.openstreetmap.org/{z}/{x}/{y}.png` |
| `PDF_MAP_ATTRIBUTION`        | No         | The credit printed in the corner of each PDF map. Match it to your tile server.                                                                                                                                                                                                                                                 | `© OpenStreetMap contributors`                   |
| `MAP_PICTURES`               | No         | Show a small map on locations, lodging and transportation that have no photo. The server draws it once per spot, in the background, and keeps it. Set to `false` to never contact a map server for it.                                                                                                                          | `true`                                           |
| `MAP_PICTURE_SOURCE_URL`     | No         | Where the data of those maps comes from: the address of a map style (`style.json`) or a TileJSON file, with vector tiles in the OpenMapTiles or Protomaps layout. Only the server uses it, so it may contain an API key. See [Map pictures](#map-pictures).                                                                     | `https://tiles.openfreemap.org/planet`           |
| `SESSION_CACHE_SECONDS`      | No         | How long a login session is kept in the cache before it is read from the database again.                                                                                                                                                                                                                                        | `300`                                            |

## Map pictures

A location, lodging or transportation with coordinates but no photo shows a small map of its surroundings (for transportation, where it arrives). Each map is drawn the first time someone looks at the item and takes a few seconds to appear, or longer when a whole page of items is new. With `MAP_PICTURES=false`, or while there is no map, they show a plain pattern instead.

To draw the maps of everything you already have at once, set `MAP_PICTURE_SOURCE_URL` to a map source of your own (self-hosted, or a provider that allows it), then run:

```bash
docker compose exec app python3 manage.py draw_map_pictures
```

It skips maps that are already there, so you can stop it and run it again. It refuses to run with the default source, because the free OpenFreeMap server does not allow drawing many maps at once.

The pictures are kept in the `map-pictures` folder of the media storage, at about 60 to 140 KB each. You can delete that folder at any time: the maps are drawn again when they are next looked at. Deleting an item does not delete its map, since other items at the same spot share it.

The elevation lines come from the public [Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) by Mapzen, whose [sources](https://github.com/tilezen/joerd/blob/master/docs/attribution.md) are credited in the About window.

## OpenStreetMap lookup providers

| Variable             | Required | Description                                                                                                                                                             | Default                                                                 |
| -------------------- | -------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------- |
| `NOMINATIM_BASE_URL` | No       | Base HTTP(S) URL of a Nominatim instance. AdventureLog appends `/search` for place search and `/reverse` for reverse geocoding. The base URL can include a path prefix. | `https://nominatim.openstreetmap.org`                                   |
| `OVERPASS_URL`       | No       | Full HTTP(S) interpreter URL used for nearby recommendations, place details and some searches. When configured, AdventureLog uses that endpoint exclusively.            | `https://overpass-api.de/api/interpreter`, with public mirror fallbacks |
| `PHOTON_URL`         | No       | Base HTTP(S) URL of a [Photon server](#photon), used for place search and reverse geocoding instead of Google and the public Nominatim server.                          | empty (off)                                                             |
| `PHOTON_API_KEY`     | No       | Sent to the Photon server in the `X-Api-Key` header. Requires an HTTPS `PHOTON_URL`.                                                                                    | empty                                                                   |

Set these in the backend environment (`.env` for Standard Deployment or `.env.advanced` for Advanced Deployment). The backend must be able to resolve and reach the configured hosts. Unset or empty values select the public defaults. Cached results are scoped to the endpoint configuration.

With the public Nominatim server, places are searched for when you press Enter or the search button, because its [usage policy](https://operations.osmfoundation.org/policies/nominatim/) forbids searching as you type. With your own Nominatim server, Photon or a Google Maps key, results appear as you type. Pressing Enter searches more thoroughly, and asks the next provider where there is one.

On a map that is zoomed in, or in a collection whose places are close together, Photon and Nominatim are also told roughly where that is (to about a kilometer), and list places there first.

### Who is asked for what

| Lookup                          | No settings                                           | With a Google Maps key                                                                                      | With `PHOTON_URL`                                                                                      |
| ------------------------------- | ----------------------------------------------------- | ----------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| Place search                    | Nominatim; Wikipedia and Overpass if nothing is found | Google, then Nominatim; Wikipedia and Overpass if nothing is found                                          | Photon, then Nominatim if `NOMINATIM_BASE_URL` is set too; Wikipedia, and Overpass if needed, on Enter |
| What is at a point              | Nominatim                                             | Google, then Nominatim                                                                                      | Photon, then Nominatim if `NOMINATIM_BASE_URL` is set too                                              |
| Recommendations                 | Overpass; Wikidata and Wikimedia Commons for photos   | Google, then Overpass                                                                                       | the same as without Photon                                                                             |
| Place details and photos        | Overpass, Wikidata, Wikipedia, Wikimedia Commons      | Google, then Wikipedia for a short description; Wikimedia Commons for photos taken nearby if there are none | as with no settings; Google for its own recommendations                                                |
| Descriptions and picture search | Wikipedia                                             | Wikipedia, or Google when you choose it                                                                     | the same as without Photon                                                                             |

The next provider is asked when the first one fails or finds too little. Everything you save is kept in AdventureLog, so your locations and photos do not depend on any of them.

Basemaps are configured separately.

### Photon

[Photon](https://github.com/komoot/photon) is a search engine for OpenStreetMap that finds places as you type and forgives typos. Run your own, or use a hosted server you trust: it receives what people search for and the coordinates of the points they open or save.

```env
PHOTON_URL=http://photon:2322
```

AdventureLog appends `/api` for place search and `/reverse` for reverse geocoding, so the base URL can include a path prefix. Use the final address, as redirects are not followed.

While `PHOTON_URL` is set, Google is not asked for these two lookups, even if Photon is unavailable. Places you search for then get their details and photos from OpenStreetMap, Wikipedia and Wikimedia Commons. Recommendations and basemaps are not affected.

Photon is quick, but does not know most abbreviations and nicknames, and forgives only small typing errors. When you press Enter, AdventureLog also asks Wikipedia which well-known place you mean, such as "uconn" or "colloseum rome", and looks that place up in Photon. If the map has it under its local name only, such as "Slovenski planinski muzej" for "Slovenian Alpine Museum", Overpass is asked for that name first. With Google or Nominatim alone, it does so when nothing was found.

To have a second search provider instead, set `NOMINATIM_BASE_URL` as well. Photon then answers while you type, and Enter asks both. This works with your own server, or for a small installation with the public one:

```env
PHOTON_URL=http://photon:2322
NOMINATIM_BASE_URL=https://nominatim.openstreetmap.org
```

Photon tells what is nearest to a point. In empty country close to a border, that can be on the other side.

## Registration and authentication

| Variable                                          | Required | Description                                                                                                                                                                                                                     | Default                        |
| ------------------------------------------------- | -------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------ |
| `DISABLE_REGISTRATION`                            | No       | Block new account signups.                                                                                                                                                                                                      | `False`                        |
| `DISABLE_REGISTRATION_MESSAGE`                    | No       | Message shown when registration is disabled.                                                                                                                                                                                    | Custom message                 |
| `ALLOW_PUBLIC_ACCESS`                             | No       | Let people who are not signed in see public and unlisted collections, public locations and profiles, and guest links. `False` makes the server signed-in only.                                                                  | `True`                         |
| `SOCIALACCOUNT_ALLOW_SIGNUP`                      | No       | Allow new accounts via social providers when registration is disabled.                                                                                                                                                          | `False`                        |
| `MOBILE_AUTH_REDIRECT_URIS`                       | No       | Comma-separated redirect URIs the mobile app may use when signing in with a social/OIDC provider. Only needed for a custom-built app.                                                                                           | `adventurelog://auth/callback` |
| `FORCE_SOCIALACCOUNT_LOGIN`                       | No       | Disable password login; social/OIDC only.                                                                                                                                                                                       | `False`                        |
| `SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT` | No       | When a social sign-in matches an existing account by email, also link the provider to it. Matching by email only happens for accounts whose address is verified; others link the provider from Settings → Account and security. | `False`                        |
| `SESSION_COOKIE_AGE`                              | No       | How long a login session lasts, in seconds.                                                                                                                                                                                     | `1209600` (2 weeks)            |
| `SESSION_TOUCH_INTERVAL_SECONDS`                  | No       | A session's expiry is extended at most this often while it is in use.                                                                                                                                                           | `86400` (1 day)                |
| `TERMS_OF_SERVICE_URL`                            | No       | Link to your terms of service, shown on the sign-up and sign-in pages when set.                                                                                                                                                 | empty                          |
| `PRIVACY_POLICY_URL`                              | No       | Link to your privacy policy, shown the same way.                                                                                                                                                                                | empty                          |
| `ACCOUNT_EMAIL_VERIFICATION`                      | No       | `none` (skip), `optional` (send link, still allow login), or `mandatory` (block login until verified). Requires working email (SMTP or console).                                                                                | `none`                         |
| `ACCOUNT_PASSWORD_MIN_LENGTH`                     | No       | Minimum password length enforced on signup, change, and reset.                                                                                                                                                                  | `10`                           |
| `AUTH_PASSWORD_VALIDATORS_ENABLED`                | No       | Enable Django password validators in addition to minimum length: rejects commonly used passwords, entirely numeric passwords, and passwords too similar to profile fields (username, email, name).                              | `False`                        |

Related guides: [Social Auth](social_auth.md), [Disable Registration](disable_registration.md), [Public Access](public_access.md), [API Keys](api_keys.md).

## Rate limiting

| Variable                              | Required | Description                                                                                 | Default      |
| ------------------------------------- | -------- | ------------------------------------------------------------------------------------------- | ------------ |
| `ENABLE_RATE_LIMITS`                  | No       | Enable API rate limiting. Recommended in production.                                        | `False`      |
| `RATE_LIMIT_USER`                     | No       | Default authenticated user throttle.                                                        | `10000/hour` |
| `RATE_LIMIT_IMAGE_PROXY`              | No       | Image proxy endpoint limit.                                                                 | `60/minute`  |
| `RATE_LIMIT_PLACE_PHOTO`              | No       | Google place photo endpoint limit.                                                          | `300/minute` |
| `RATE_LIMIT_IMAGE_IMPORT`             | No       | Image import limit.                                                                         | `12/minute`  |
| `RATE_LIMIT_EXTERNAL_GEOCODE`         | No       | External geocoding limit.                                                                   | `120/minute` |
| `RATE_LIMIT_EXTERNAL_RECOMMENDATIONS` | No       | Recommendations API limit.                                                                  | `30/minute`  |
| `RATE_LIMIT_EXTERNAL_WIKIPEDIA`       | No       | Wikipedia lookup limit.                                                                     | `60/minute`  |
| `RATE_LIMIT_EXTERNAL_SUNRISE_SUNSET`  | No       | Sunrise/sunset API limit.                                                                   | `30/minute`  |
| `RATE_LIMIT_ACCOUNT_PREVIEW`          | No       | Account deletion and privacy previews, per user.                                            | `30/minute`  |
| `RATE_LIMIT_SHARING_PREVIEW`          | No       | Collection and location previews (unlink, delete, leave, removal, add travelers), per user. | `60/minute`  |
| `RATE_LIMIT_ADD_TRAVELERS`            | No       | Adding people to a trip's visits (`add-travelers`), per user.                               | `30/minute`  |
| `RATE_LIMIT_ENDURAIN_AUTH`            | No       | Attempts to connect Endurain. Always applied, even when `ENABLE_RATE_LIMITS` is off.        | `10/minute`  |
| `RATE_LIMIT_MOBILE_AUTH`              | No       | The mobile app's sign-in code exchange. Always applied.                                     | `20/minute`  |

See [Advanced Configuration](advanced_configuration.md) for usage notes.

## Email (SMTP)

| Variable              | Required | Description                              |
| --------------------- | -------- | ---------------------------------------- |
| `EMAIL_BACKEND`       | No       | `console` (logs only) or `email` (SMTP). |
| `EMAIL_HOST`          | If SMTP  | SMTP server hostname.                    |
| `EMAIL_PORT`          | No       | SMTP port. Default `587`.                |
| `EMAIL_USE_TLS`       | No       | Enable TLS. Default `true`.              |
| `EMAIL_USE_SSL`       | No       | Enable SSL. Default `false`.             |
| `EMAIL_HOST_USER`     | If SMTP  | SMTP username.                           |
| `EMAIL_HOST_PASSWORD` | If SMTP  | SMTP password.                           |
| `DEFAULT_FROM_EMAIL`  | If SMTP  | Sender address.                          |

See [SMTP Email](email.md).

## Media storage

| Variable                    | Required   | Description                                                      | Default |
| --------------------------- | ---------- | ---------------------------------------------------------------- | ------- |
| `MEDIA_STORAGE`             | No         | `local` or `s3`.                                                 | `local` |
| `MEDIA_STORAGE_LIMIT_MB`    | No         | Per-user storage cap in MB (`0` = unlimited).                    | `0`     |
| `MEDIA_STORAGE_LIMIT_BYTES` | No         | Overrides MB limit when set.                                     | `0`     |
| `BACKUP_DATA_MAX_MB`        | No         | Largest unpacked `data.json` an import may hold, in MB.          | `50`    |
| `BACKUP_FILE_MAX_MB`        | No         | Largest unpacked photo, attachment or track in an import, in MB. | `100`   |
| `AWS_ACCESS_KEY_ID`         | If S3      | S3 access key.                                                   | —       |
| `AWS_SECRET_ACCESS_KEY`     | If S3      | S3 secret key.                                                   | —       |
| `AWS_STORAGE_BUCKET_NAME`   | If S3      | Bucket name.                                                     | —       |
| `AWS_S3_ENDPOINT_URL`       | If non-AWS | Provider endpoint (R2, MinIO, Spaces).                           | —       |
| `AWS_S3_REGION_NAME`        | No         | Region (`auto` for Cloudflare R2).                               | —       |
| `AWS_S3_CUSTOM_DOMAIN`      | No         | CDN or custom domain for media URLs.                             | —       |

See [S3 Media Storage](s3_storage.md).

## Integrations

| Variable                              | Required                | Description                                                                                                                                                                                                                                                                                                                                                                        |
| ------------------------------------- | ----------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `GOOGLE_MAPS_API_KEY`                 | If enabled              | Google Maps tiles and place search.                                                                                                                                                                                                                                                                                                                                                |
| `PUBLIC_CARTO_BASEMAP_API_KEY`        | If using CARTO basemaps | Free domain-restricted CARTO key sent by the browser with map tile requests. Enables Light, Dark, Positron, Positron + Labels, Voyager, and 3D Terrain, and makes the default basemap CARTO Positron in light mode and CARTO Dark Matter in dark mode. Without it, those styles stay hidden and the default is OpenFreeMap Bright in light mode and OpenFreeMap Dark in dark mode. |
| `INTEGRATIONS_ALLOW_PRIVATE_NETWORKS` | No                      | Let Immich, Wanderer and Endurain live on a LAN or loopback address. Turn off on an instance strangers can sign up to, so no user can reach the server's own network through an integration. Cloud-metadata addresses are always refused. Default `True`.                                                                                                                          |
| `STRAVA_CLIENT_ID`                    | If enabled              | Strava OAuth client ID.                                                                                                                                                                                                                                                                                                                                                            |
| `STRAVA_CLIENT_SECRET`                | If enabled              | Strava OAuth client secret.                                                                                                                                                                                                                                                                                                                                                        |
| `PUBLIC_UMAMI_SRC`                    | If enabled              | Umami analytics script URL.                                                                                                                                                                                                                                                                                                                                                        |
| `PUBLIC_UMAMI_WEBSITE_ID`             | If enabled              | Umami website ID.                                                                                                                                                                                                                                                                                                                                                                  |

## Traefik compose

Used with `docker/docker-compose.traefik.yaml`:

| Variable         | Required | Description                           |
| ---------------- | -------- | ------------------------------------- |
| `ACME_EMAIL`     | Yes      | Let's Encrypt registration email.     |
| `TRAEFIK_DOMAIN` | Yes      | Public domain for the Traefik router. |

## Operations

These are not application settings but affect management scripts:

| Variable               | Description                                                                                                                                 | Default       |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------- | ------------- |
| `COMPOSE_FILE`         | Override compose file (`scripts/deploy.sh`, backup, restore).                                                                               | Auto-detected |
| `ADVENTURELOG_COMPOSE` | Set to `advanced` to prefer Advanced Deployment when both env files exist. Legacy `aio`/`standard` values still select Standard Deployment. | unset         |
| `BACKUP_DIR`           | Backup output directory for `scripts/backup.sh`.                                                                                            | `backups`     |
| `ADVENTURELOG_REF`     | Git ref for installer downloads.                                                                                                            | `main`        |

See [Operations & Maintenance](operations.md).

## Source of truth

- Standard Deployment env template: [`.env.example`](https://github.com/seanmorley15/AdventureLog/blob/main/.env.example)
- Advanced Deployment env template: [`.env.advanced.example`](https://github.com/seanmorley15/AdventureLog/blob/main/.env.advanced.example)
- Django settings: [`backend/server/main/settings.py`](https://github.com/seanmorley15/AdventureLog/blob/main/backend/server/main/settings.py)
- Standard Deployment derivation: [`docker/aio/env-setup.sh`](https://github.com/seanmorley15/AdventureLog/blob/main/docker/aio/env-setup.sh)
