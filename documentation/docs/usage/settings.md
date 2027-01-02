# Account and Settings

Open **Settings** from the menu under your avatar and choose a section. Switches and lists are saved as soon as you change them; your name, username and photo are saved with **Save changes**.

## Profile

- **Name and photo**: your username, first and last name, and profile picture.
- **Profile visibility**: who can see your profile and find you to share collections.

  | Setting | Who can see you |
  | ------- | --------------- |
  | **Private** | Only you. Nobody can find you to share a collection. Choosing this removes you from collections shared with you and cancels pending invites. |
  | **Signed-in users** | Everyone signed in to this server, who can also invite you to collections |
  | **Public** | Anyone, including visitors who aren't signed in. Unavailable when the server [turns off public access](../configuration/public_access.md). |

## Preferences

- **Units and formats**: metric or imperial units, your date format, and the currency that pre-fills money fields.
- **Appearance**: theme, language, and the default map style. Theme and language are also in the avatar menu.
- **Emails**: whether you get trip emails.

**Trip emails** are the messages about trips and visits: someone added you to a visit, or mentioned you in a trip's comments. They are on by default. Turn them off and you still see everything in the **Inbox**, but no email is sent. Every trip email has a link back to this setting.

## Account and security {#security}

| Section | What you can do |
| ------- | --------------- |
| **Email addresses** | Add addresses, verify them, and choose the primary one, which gets invitations, password resets, and notifications. A verified address is needed to turn on multi-factor authentication. |
| **Change password** | Set a new password. You're signed out afterward. |
| **Active sessions** | See every device you're signed in on, and sign out the ones you don't recognize, or all others at once. |
| **Multi-factor authentication** | Require a code from an authenticator app when you sign in. Scan the QR code to set it up. |
| **Sign-in methods** | Link an account from an identity provider, such as Authentik or GitHub, with **Manage connected accounts**. The providers come from the server admin; see [Social Auth & OIDC](../configuration/social_auth.md). |
| **API keys** | Create keys for scripts and other apps. A key is shown once, when you create it. See [API Keys](../configuration/api_keys.md). |
| **Delete account** | Permanently remove your account and everything in it: locations, collections, media, integrations, and settings. You confirm with your username and password. Staff accounts can't be deleted here; another admin removes staff status first, or deletes the account from the admin panel. |

## Integrations

Connect other apps to your account. Each user connects their own.

| App | What it adds |
| --- | ------------ |
| [Immich](../configuration/immich_integration.md) | Pick photos from your Immich library for a location |
| [Strava](../configuration/strava_integration.md) | Import activities into visits. The server admin must turn it on first. |
| [Endurain](../configuration/endurain_integration.md) | Import activities and their GPS tracks into visits |
| [Wanderer](../configuration/wanderer_integration.md) | Link trails to locations |
| [Google Maps](../configuration/google_maps_integration.md) | Shown as on or off. The server admin sets it up for everyone. |

## Your data {#data-and-storage}

- **Media storage** shows how much space your photos, attachments, and profile picture use, and your limit if the server sets one.
- **Back up your data** downloads one file with locations, visits, collections, and media. Your profile, settings, and integrations are not in it. Large accounts take a while; the button shows progress and the download starts when the file is ready.
- **Restore data** uploads a backup file. **It replaces everything in your account**, so you have to confirm first.
- **Region updates** marks the regions and cities of your locations as visited right away instead of waiting for the nightly update.

Use an account backup to move your account to another AdventureLog server, or to keep your own copy. To move a single trip instead, export the collection; see [Trips and Collections](trips.md#exporting-and-importing-a-collection). Server admins back up the whole server separately; see [Backups and Restore](../configuration/backups.md).

## Administration

Only staff see this section. It opens the [Admin Panel](../guides/admin_panel.md).

## About AdventureLog

Below the sections: the version the server runs, the changelog, and links to the documentation and community. It is also in the avatar menu.
