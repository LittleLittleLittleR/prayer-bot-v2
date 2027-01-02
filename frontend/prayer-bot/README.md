# Prayer bot page

The page people see when they open the prayer bot in Telegram. It is built with React,
TypeScript and Vite. The [main README](../../README.md) shows what it looks like.

## Files

| File | What it does |
| --- | --- |
| `index.html` | Loads Telegram's script, then the app |
| `public/guide.html` | The picture guide, a plain page that also opens outside Telegram. Its pictures are in `public/guide` |
| `src/App.tsx` | The whole screen: the tabs, the list, and when the form is open |
| `src/RequestCard.tsx` | One request, with its latest update. It has Add update, Edit and Delete buttons, or "Follow" and "Pray for this" on other people's |
| `src/PrayerScreen.tsx` | One request opened on its own screen, with the ways to pray for it |
| `src/VoiceRecorder.tsx` | Recording a prayer, listening back and sending it |
| `src/voice.ts` | Uses the microphone |
| `src/voiceFile.ts` | Turns a recording into a file that Telegram plays |
| `src/RequestForm.tsx` | The form for adding or editing a request |
| `src/UpdateForm.tsx` | The form for adding an update to a request |
| `src/UpdateList.tsx` | The updates on an opened request, and deleting them |
| `src/GroupList.tsx` | The list of groups, and the form to create one |
| `src/GroupMembers.tsx` | One group's members, adding and removing them, and leaving |
| `src/useIsOpen.ts` | Stops a late answer from moving the user to another view |
| `src/api.ts` | All calls to the backend, their types and their error messages |
| `src/telegram.ts` | The parts of Telegram's script that the page uses |
| `src/index.css` | Colours, taken from the user's Telegram theme |
| `src/App.css` | Layout and styles |

## Commands

You need Node.js 22.13 or newer. Run `npm ci` in this folder first.

| Command | What it does |
| --- | --- |
| `npm run dev` | Serves the page at http://localhost:5173 and reloads it as you edit |
| `npm run build` | Checks the types and builds the page for the backend |
| `npm run lint` | Looks for common mistakes |

`npm run build` puts the page in `backend/prayer-bot/dist`, and the backend serves it
from there. Git ignores that folder. When the app is put online, Vercel builds the page
again, so you never commit the result.

## Developing the page

Start the backend first, as described in its
[guide](../../backend/prayer-bot/README.md#run-it-on-your-computer), then run
`npm run dev`. Calls to `/api` go to the backend at http://localhost:8000.

In a normal browser the page only says to open it from Telegram, because Telegram
provides the sign-in. To see the rest, follow
[Try it in Telegram](../../backend/prayer-bot/README.md#try-it-in-telegram).

### The picture guide

With `npm run dev`, it is at http://localhost:5173/guide.html. When you change a screen or
a message of the bot, update the guide too. Its pictures are 375 by 660 pixels at double
size, and show only made-up people.

### Recording

Telegram asks the user before the page may use the microphone. Where there is none, or it
is refused, the page suggests writing instead.

Most devices record WebM, and older iPhones MP4 in small pieces. `voiceFile.ts` uses
[Mediabunny](https://mediabunny.dev) to put the same sound into an Ogg or an ordinary MP4
file. It is a big library, so it loads only after someone has recorded.

There are no automated tests for the page. Before you merge a change, run
`npm run lint` and `npm run build`, and try the page.
