# Prayer bot

A small Telegram app for keeping and sharing prayer requests. It opens inside
Telegram, so there is nothing to install and no account to create.

It is for groups who already talk on Telegram, such as churches, small groups and
friends. In a busy chat, prayer requests scroll away and are forgotten. Here they stay
in one list. You can also ask for prayer without giving your name, or keep a request
to yourself.

**Status:** early version. No public bot has been announced yet, but you can
[set up your own](backend/prayer-bot/README.md#put-it-online).

| Your requests | Adding one | Everyone's requests |
| --- | --- | --- |
| ![The Mine tab, listing two of the user's own requests with Add update, Edit and Delete buttons, one of them prayed for by 2 people](docs/images/mine.png) | ![The form for a new request, with My groups and one group chosen](docs/images/add.png) | ![The Everyone tab, listing requests from two people, one of them shown as Anonymous, with Follow links and Pray for this buttons](docs/images/everyone.png) |

| Praying for one | A group | Following one |
| --- | --- | --- |
| ![One request in large text with its details, above the I prayed button, which has an arrow at its side](docs/images/pray.png) | ![A group in the Groups tab, with its members and two requests shared with it](docs/images/group.png) | ![The Following tab, listing one request with its latest update, and links to read more or unfollow](docs/images/following.png) |

The names and requests in these pictures are made up.

## How to use it

New here? The [picture guide](https://prayer-bot-v2.vercel.app/guide.html) shows each
screen and the messages that the bot sends. In the app, tap **How it works** in the
**Mine** tab to open it. The details are below.

Open the bot's chat in Telegram and tap the menu button beside the message box. On a
phone the app opens as a half-height panel. Telegram Desktop opens a separate window.

- **Add:** tap **Add prayer request**, write up to 1,000 characters, add
  more details if you like, choose who can see
  it, then tap **Save**.
- **Edit:** tap **Edit** under one of your requests. You can change the text, the
  details and who sees it.
- **Delete:** tap **Delete**, then **Yes, delete**. You can't undo this. Private backups
  can still hold the request for about 30 days.
- **Pray:** in the **Groups** or **Everyone** tab, tap **Pray for this** under someone's
  request. It opens on a screen of its own, with any details they added. Then choose one
  of these. The arrow beside **I prayed** opens the other two. You can do this once for each request, and can't undo it.
  - **I prayed** only counts your prayer.
  - **Write a prayer** sends the person your words, up to 2,000 characters.
  - **Record a prayer** sends a voice recording of up to 3 minutes. You can listen to it
    first. Telegram asks once whether the app may use your microphone.
- **Follow:** tap **Follow** under someone's request to hear how it goes. The bot sends
  you each new update, and the **Following** tab lists what you follow. Tap **Unfollow** to
  stop. Nobody is told that you follow a request.
- **Add update:** tell people how your own request is going, in up to 1,000 characters.
  Everyone who can see the request can read its 20 newest updates. To remove one, tap **Read more**,
  then **Delete update**. Messages that the bot already sent stay in people's
  chats, also if you hide or delete the request.
- **Read more:** this appears under requests that have more details or updates.

When people pray for your request, the bot sends you a message such as "3 more people
prayed for you!", counting those since its last message. It sends at most one an hour for
each request. Prayers after that are counted in the next message, once someone else
prays. The total is always shown under your request. Written and voice prayers come
straight away, each in a message of its own. Nothing says who prayed, but you may
recognise a voice.
If Telegram asks whether the bot may message you, allow it, or no messages will arrive.

To keep the lists useful for everyone, there are limits on how many requests, updates and
written or voice prayers one person can send. The app tells you if you reach one. Tapping **I prayed**
has no limit.

You can only edit or delete your own requests. If the app says your session has ended,
close it and open it again from the bot.

### Groups

Groups are made inside the bot. They are separate from Telegram's group chats.

- **Start one:** in the **Groups** tab, tap **New group** and name it. You are its owner.
- **Add people:** open the line with the number of members and enter someone's Telegram
  username. They need to have a username, and to have opened this bot once.
- **Share a request:** choose **My groups** in the form, and tick one or more groups.
- **Leave:** your requests stop being shared with that group, but stay in your own list.

| Who | What they can do |
| --- | --- |
| Everyone in the group | See the members' names and the group's requests, and leave |
| People the owner chose | Also add people, and remove ordinary members |
| The owner | Also remove anyone, choose who may add and remove people, and make someone else the owner |

If the owner leaves, the member who has been there longest becomes the owner. Nobody can
delete a group, but it disappears when the last person leaves. No request is ever deleted
because of a group.

Anyone who knows your username can add you to a group, and then sees your first name. You
can leave at any time.

### Who can see a request

Your choice also covers the request's updates.

| Your choice | What other users see |
| --- | --- |
| **Only me** (already chosen, unless you start inside a group) | Nothing |
| **My groups** | Members of the groups you ticked see your request, any details, its date and your Telegram first name |
| **Everyone using the bot** | Your request, any details, its date and your Telegram first name |
| **Hide my name**, with either of those two | The name is "Anonymous". In a small group, people may still guess |

If you change who can see a request, people who can no longer see it stop getting its
updates, and it leaves their **Following** tab. The same happens when someone leaves the
group. If they can see it again later, they still follow it. The bot never adds your name to an
update.

The **Mine** tab shows all your own requests. The **Everyone** tab shows the 100 newest
requests shared with everyone, including yours. "Everyone" means anyone who opens the bot, not only
people you know.

**Whoever runs the bot can still read everything in its database.** That includes "Only
me" requests, the names and Telegram user IDs behind "Anonymous" ones, the user IDs of
people who prayed or follow a request, whether they sent a written or voice prayer, every update, and the name and username of everyone who has opened the bot. Don't write anything you would not want them to read.

Written and voice prayers are not saved in the database. They pass through the bot, and
stay in the Telegram chat of the person who received them.

## How it works

```mermaid
flowchart TD
    T[Telegram] -->|opens it with signed user details| P[Page<br>React]
    P -->|sends requests with those details| B[Backend<br>FastAPI]
    B -->|checks the signature, then reads or saves| D[(Postgres)]
```

The backend also serves the page, so the whole app runs from one address. Telegram's
signature proves who the user is, so there are no passwords.

## What is in this repository

| Folder | What it holds |
| --- | --- |
| [`backend/prayer-bot`](backend/prayer-bot) | The API, the sign-in check, the database code and the tests |
| [`frontend/prayer-bot`](frontend/prayer-bot) | The page that people see |
| [`docs/images`](docs/images) | The pictures above |

## Set it up or work on it

- [Put it online](backend/prayer-bot/README.md#put-it-online) with your own bot, on
  free plans.
- [Run it on your computer](backend/prayer-bot/README.md#run-it-on-your-computer), then
  [change it](backend/prayer-bot/README.md#work-on-it).
- [Work on the page](frontend/prayer-bot/README.md).

## Planned, not built yet

In no promised order:

- Get a daily reminder to pray.
- Share a request with chosen people only.
