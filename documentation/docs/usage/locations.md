# Locations and Visits

A **location** is a place: somewhere you've been, or somewhere you want to go. Locations are the building blocks of AdventureLog. Everything else, from trips to the world map, is made of them.

<AppShot name="locations" />

## What a location holds

Open a location to see its own page, with tabs for an overview, its visits, a map, and its photos and files.

<AppShot name="place" />

| On a location | What it is |
| ---------- | ---------- |
| **Visits** | The dates you were there, with notes. Add one for each time you went. |
| **Category** | One group per location, such as hiking, museums, or restaurants. Create your own with **Manage Categories**. |
| **Tags** | Any number of free-form labels, such as the cuisine at a restaurant. |
| **Rating** | Your own score out of five. |
| **Photos** | Uploaded from your device, or picked from [Immich](../configuration/immich_integration.md) when that integration is on. |
| **Attachments** | Files that belong with the location, such as a ticket, a brochure, or a map. |
| **Trails** | A route linked to the location, either as a link to another site or from [Wanderer](../configuration/wanderer_integration.md), which adds distance and elevation. |
| **Activities** | What you did on a visit, such as a hike or a ride, with time, distance, and a track. Drop in a GPX, FIT, TCX, KML, or KMZ file and AdventureLog fills in the rest, or import from [Strava](../configuration/strava_integration.md) or [Endurain](../configuration/endurain_integration.md). You can still enter one by hand. The same works for a day of a trip. |

## Activities from a file

Choose **Add activity** on a visit, or on a day of a trip, and drop in a recording. AdventureLog reads **GPX**, **FIT**, **TCX**, **KML**, and **KMZ** files and fills in the name, sport, start time, distance, moving and total time, elevation gain and loss, speeds, heart rate, and the route on a map with an elevation profile. You review everything, change what you like, and save. **Enter manually** skips the file.

- **Device totals win.** A FIT or TCX file, or a Strava or Endurain import, carries the totals the watch itself recorded, such as a barometric altimeter's climb. Those are used as they are. Anything the device didn't report is measured from the track.
- **Measured from the track** means distance along the ground, elevation with GPS noise filtered out (a climb counts once it passes about 3 m), and moving time without stops. Each value is marked **from device** or **from file** on the form.
- **Every file is stored as GPX**, whatever you uploaded, so the route works the same on maps, exports, and backups. The original FIT or KML file isn't kept.
- A file without timestamps has no times or speeds, and one without altitude has no climb. The form tells you which, and you can type them in.

You can edit a saved activity later, including replacing its file.

An activity you add to a visit is yours, even at someone else's place: it counts in your stats, and if you leave the trip it goes with your copy of the place.

## Visited or not visited

AdventureLog works this out from a location's visits:

- A location with at least one visit that has started and that you were on is **visited** for you.
- A location with no such visit (none, or only other people's) is **not visited**.

"Has started" goes by the visit's own time zone: a visit for today in Auckland counts as soon as it is today in Auckland, wherever the server is.

Each person has their own: a place a friend visited without you is still not visited for you. Inside a trip, the location says who went: **Visited** when you did, **Visited by Sam** when only Sam did. Your stats count the places you own plus every place you were a traveler on, so the visited share is never more than all of them.

A visit can't start in the future, but it can end later: on the first day of a three-day hike, you can log all three days. To plan ahead, add the location to a [trip](trips.md) and mark it visited once you've been. If someone puts you on a visit you weren't on, take yourself off it from your **Inbox**.

## Who sees which visits

At a place shared through trips, you see the visits you were on, the visits of the trips you are on, and, at your own places, every visit. A coworker on a work trip to your cabin sees the work trip's visit, not your anniversary there, nor its notes, photos, or activities. If the cabin is public, anyone who opens it also sees the visits you went on, and a signed-in reader also sees the visits they went on themselves. Making it public reveals nobody else's visits: the coworker sees the work trip's visit and yours, never a visit someone else made on another trip. A published trip story shows the photos and ratings of that trip's visits, and their notes when the owner turns **Visit notes** on.

Only the place's owner can take someone else off a visit; anyone can take themselves off. Someone the owner takes off is told in their **Inbox**.

**Add Today** in the visits menu records a visit for the current day in one click.

## Adding a location

Choose **Add New Location** and search for the location, or drop a marker on the map. AdventureLog looks up the city, region, and country in the background, so the location is saved right away and its region fills in a moment later.

While you type, AdventureLog checks for a location you already have with a similar name, address, or nearby coordinates. If it finds one it asks **Did you mean …?** and offers to open the existing location instead of creating a duplicate.

## Finding locations again

The Locations page lists everything you've saved. The sidebar narrows it down:

- **Categories** to show one or more groups.
- **Status** to show visited or not visited locations only.
- **Include Collection Locations** to also show locations that belong to a trip or folder.
- **Sort** by name, date, rating, or when a location was last updated.

For a search across everything in your account, use the search box in the top bar.

## Sharing a location

A location is private unless you make it public. Public locations can be seen by anyone with the link, and appear on your profile if your profile is visible. See [Sharing and Privacy](sharing.md).
