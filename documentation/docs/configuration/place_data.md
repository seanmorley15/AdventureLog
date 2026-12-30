# Place Data

AdventureLog looks places up when you search, click on a map, open a place or ask for recommendations. It works without any setup or key, using OpenStreetMap, Wikipedia and Wikimedia Commons.

Everything you save is stored in your own database and media storage. If a service is down or you change to another one, your locations, photos, trips and maps stay as they are, and you can still add locations by hand.

**Who sets it up:** the server admin, once, for everyone on the server.

## Pick a setup

Add the settings to your env file (`.env` for Standard Deployment, `.env.advanced` for Advanced), then restart.

### Nothing to set (the default)

The public OpenStreetMap servers are used. They are free, shared by everyone and meant for light use, so places are searched for when you press Enter, not while you type. This is enough for a family or a small group.

### Your own or a hosted OpenStreetMap server

For results as you type and for more people. Each setting works alone, so you can start with search only:

```env
# Search, and what is at a point on the map
PHOTON_URL=http://photon:2322
# Recommendations and place details
OVERPASS_URL=http://overpass/api/interpreter
```

Some hosted services put your key in the address, and others take it as `PHOTON_API_KEY`. Keys stay on your server and are never sent to a browser. Check that the plan you use allows your kind of use.

Running them yourself takes a large machine if you want the whole world:

| Server                                             | What it needs for the whole world                | Smaller                              |
| -------------------------------------------------- | ------------------------------------------------ | ------------------------------------ |
| [Photon](https://github.com/komoot/photon)         | About 95 GB of disk; 64 GB of RAM is recommended | Ready-made data for a single country |
| [Overpass](https://github.com/drolbr/Overpass-API) | Several hundred GB of fast disk                  | An extract of a country or region    |

### Google Maps

For Google's photos, ratings and opening hours. It needs a key and a billing account. See [Google Maps](google_maps_integration.md).

```env
GOOGLE_MAPS_API_KEY=your_api_key
```

## Who is asked for what

| Lookup                          | No settings                                           | With a Google Maps key                                                                                      | With `PHOTON_URL`                                                                                      |
| ------------------------------- | ----------------------------------------------------- | ----------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| Place search                    | Nominatim; Wikipedia and Overpass if nothing is found | Google, then Nominatim; Wikipedia and Overpass if nothing is found                                          | Photon, then Nominatim if `NOMINATIM_BASE_URL` is set too; Wikipedia, and Overpass if needed, on Enter |
| What is at a point              | Nominatim                                             | Google, then Nominatim                                                                                      | Photon, then Nominatim if `NOMINATIM_BASE_URL` is set too                                              |
| Recommendations                 | Overpass; Wikidata and Wikimedia Commons for photos   | Google, then Overpass                                                                                       | the same as without Photon                                                                             |
| Place details and photos        | Overpass, Wikidata, Wikipedia, Wikimedia Commons      | Google, then Wikipedia for a short description; Wikimedia Commons for photos taken nearby if there are none | as with no settings; Google for its own recommendations                                                |
| Descriptions and picture search | Wikipedia                                             | Wikipedia, or Google when you choose it                                                                     | the same as without Photon                                                                             |

The next provider is asked when the first one fails or finds too little. Everything you save is kept in AdventureLog, so your locations and photos do not depend on any of them.

The maps you look at are separate: pick a style on the map itself.

## Use a Photon server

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

## Credits

Map data is © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, under the Open Database License. Photos from Wikimedia Commons are saved with the name of the photographer and the license, which the app shows with the photo. Keep both visible if you publish them elsewhere.
