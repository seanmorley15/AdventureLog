# Trips and Collections

A **collection** groups locations together. There are two kinds:

- A **Trip** plans an itinerary day by day.
- A **Folder** simply groups locations, with no dates needed. Use one for a bucket list, a set of local trails, or restaurants you want to try.

<AppShot name="collections" />

## Planning a trip day by day

Create a trip with its **dates**, or with a **number of days** and set the start date later. Each day gets its own list of stops, shown next to a map of the route.

<AppShot name="trip" />

On a trip you can add:

| Item | Use it for |
| ---- | ---------- |
| **Places** | The stops on each day. Add new ones, pick from locations you already have, or browse places near the trip. |
| **Transportation** | Flights, trains, buses, drives, and other journeys, with times and details such as a flight number. |
| **Lodging** | Where you're staying, with check-in and check-out times and reservation details. |
| **Notes** | Anything you want to write down, for one day or for the whole trip. |
| **Checklists** | Packing lists and to-dos, for one day or for the whole trip. |

A few things that make planning easier:

- **Ideas** holds locations you might fit in. Drag one onto a day when you decide.
- **Trip-wide** holds the notes and checklists that belong to the whole journey.
- **Drag and drop** a stop within a day, onto another day, or back to Ideas.
- Lodging and transport can **span several days**, and a stop can sit on more than one day.
- Mark a stop as **optional**, and give it a **start and end time**.
- **Day actions** insert, duplicate, move, or delete a day, and let you choose where its stops go.
- **Shift dates** moves the whole trip to new dates and keeps every day, order, and clock time as it was.
- **Connect stops** draws a line through a day's stops in order on the map.

## When you're on the trip

Open a running trip and it jumps to **today**. Use **Log visit** on a stop, or **Log day** for the whole day, to record that you were there. That is what turns a planned location into a visited one. See [Locations and Visits](locations.md#visited-or-planned).

## Recommendations

The **Recommendations** tab finds places near your trip by category, such as attractions, nature and parks, or cafés. Search near a city or the current map area, sort by best match, distance, or rating, and add a result to a day or to Ideas.

## Being added to a visit

When someone adds you to a visit (by logging a visit with you, using **Log day**, or adding people to a trip's visits), you get a notification in the **Inbox** in the top bar, with a badge for what is new. It says who added you, where and when, and links to the place or trip. If you were not there, choose **Remove me** to take yourself off the visit. If the server can send email, you also get one message with the same link, at most one an hour from the same person about the same trip; when it is about several visits, open each location from the trip and choose **I wasn't there**. Notifications never list the other people on the visit.

When someone with a guest link logs a visit without naming anyone, the visit is yours as the trip owner, and you get the same notification, so you can remove yourself if you were not there.

A notification about several visits lists them, so you can pick the ones you were not on and leave them all at once. It warns you about any visit you are the only one on, because leaving it deletes it.

**Add to this trip's visits** shows the trip's visits as a checklist, so you can add someone to only some of them. **I was there too** reaches only the visits of trips you are on, never an older visit the owner made on their own.

Logging the same place on two trips with overlapping dates makes a visit for each trip: logging a stop never takes over a visit that another trip logged.

## What happens when you stop being part of a trip

Visits record who was there. When someone stops having a way to reach a place, they keep their own history of it, and nothing is taken from people who are still on the trip. The rules are the same everywhere:

- **They get a copy.** Each place they traveled to and do not own is copied into their account, under the same name, with their visits and the photos, files and activities they added. They come off the original visits. The copy shows the same photos and files as the original without storing them twice, and deleting either one never removes them from the other. Photos the place owner linked from their Immich library are not copied, because only the owner's Immich account can show them, and trails are not copied either. Photos stored in AdventureLog, and the Immich photos you added to your own visits, are.
- **Everyone else keeps the place.** Other travelers stay on their visits, and the place owner keeps the place as it is. Someone who still reaches the place through another trip is not affected.
- **Some things are deleted.** A visit that only the person leaving was on goes with the original place, and so do the photos, files and activities other people added to it. AdventureLog tells you how many before you confirm.

| When | Who is affected | What happens |
| --- | --- | --- |
| You **leave** a trip | You | You choose whether to keep copies of the places you traveled to. When you keep them, you also choose whether to take the photos, files and activities you added with you: by default they move into your copies and leave the visits you shared with others, so they are only in your account. Other people's photos stay where they are, and are not copied. Places you own stay yours. |
| The owner **removes** you from a trip | You | You always get your copies, and a notification in your **Inbox** saying how many places were copied to your account. What you added stays on the trip's visits too, since you did not choose to go. |
| A place is **taken out of a trip** | People who traveled there and cannot reach it another way, including the trip owner when the place is a member's | They get their own copy with their visits. The place owner is never affected. Only the trip owner, the place owner, or the person who added the place (while they are still an editor of the trip) can take a place out; anyone else can still remove it from the plan. A place a collaborator added belongs to the trip owner, so taking it out of the trip leaves it on the owner's map and list. |
| A trip is **deleted** | The same people, for every place in it | They get their own copy of each place they traveled to and can no longer reach. Places the owner owns stay in their account. |
| An account is **deleted** | People who traveled to its places, and the trips it was a member of | Co-members who traveled to the deleted person's places get their own copy. The deleted person comes off the visits they were on at other people's places. |
| A profile is made **private** | That person | They leave the trips shared with them and keep copies of the places they traveled to there. |
| A place is **deleted** | Everyone else who traveled there | They get their own copy with their visits, whichever trips it was in. The person deleting it gets no copy: when that is the person who added it to someone else's trip (allowed only while nobody else traveled there or added anything to it), their own visits go with it. |

Each of these shows a summary first: who will get a copy, how many visits and uploads would be deleted, and what stays. The summary names only the people you share a trip with; others are counted.

If you come back to a trip later (you accept a new invite, or the owner adds you again), AdventureLog can merge your copies back into the trip's places. You are put back on the trip's visits on the same days as your copy's, the photos, files and activities you added move back with you, and the copy goes. A copy that would lose something, such as a visit on days the trip's place has no visit for, or notes you changed, stays as it is.

## The calendar

The Calendar page shows every trip, with its stops, transport, and lodging laid out by day. **Download Calendar** saves it as a file you can add to your own calendar app.

<AppShot name="calendar" />

## Printing a trip

**Download PDF** exports a collection to take with you:

- A trip becomes a **Trip Book**: a cover, an overview map, bookings and costs, and a page for every day.
- A folder becomes a **Field Guide**: an overview map, a checklist, and an entry for each location.

Choose A4 or Letter, include or leave out photos, and add space to write if you want to use it as a travel journal.

A Trip Book's cover names the people who traveled on the trip's logged visits; before anything is logged, it says who the trip is shared with. Each place lists only the visits you were on.

## Exporting and importing a collection

A collection can be saved to a ZIP file and added to any AdventureLog account, which is handy for moving a trip to another server or keeping a copy. Open the collection's menu and choose **Export ZIP**. On the Collections page, choose **Import from file**.

- **What the file contains:** the collection and everything in it: locations with their visits, trails, activities, photos and attachments, plus transportation, lodging, notes, checklists, the day-by-day plan, and comments.
- **What it leaves out:** who the collection is shared with and any guest links, so the file can be passed around without giving anyone access. Comments keep the name of whoever wrote them but are not linked to their accounts. Who traveled on each visit is not included either, and only the visits you were on are: an imported visit lists you as its only traveler. Your world travel visits are not included; use a full backup from Settings for those.
- **Importing:** the collection is added next to what you already have. If you already have a collection with the same name, the new one is called "Name (1)".
- **Locations you already have:** with **Use locations I already have** on (the default), a location in the file that matches one in your account is added to the new collection instead of being copied, and its visits and photos in your account are left as they are. Turn it off to create a new copy of every location.

A full backup from Settings is a different file. It replaces everything in your account, so it cannot be imported as a collection, and a collection file cannot be restored as a full backup. Collection files exported by older versions can still be imported.

## Planning with other people

Share a trip so the people you travel with can edit it too, or publish it as a travel story for friends and family. See [Sharing and Privacy](sharing.md).
