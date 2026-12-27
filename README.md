# Files Store Bot

Telegram file store bot with clone support.

## Features
- File and batch links (random, cannot be guessed)
- Up to 4 force subscribe channels
- Auto delete (survives restarts)
- Forward ON/OFF
- Auto accept join requests
- `/clone`: users run their own bot with their own settings
- Clone files are copied to your Bin channel by the main bot

## Required variables
`API_ID`, `API_HASH` (my.telegram.org), `BOT_TOKEN` (@BotFather), `OWNER_ID`,
`DB_URL` (MongoDB), `CHANNEL_ID` (Bin channel, bot must be admin)

## Optional variables
| Name | Default | Meaning |
|---|---|---|
| `ADMINS` | empty | Extra admin user ids, space separated |
| `DB_NAME` | madflixbotz | Database name |
| `FORCE_SUB_CHANNEL`, `_2`, `_3`, `_4` | off | Main bot force sub channels |
| `FILE_AUTO_DELETE` | 600 | Seconds, 0 = off |
| `PROTECT_CONTENT` | False | True = forwarding OFF |
| `AUTO_ACCEPT` | False | Approve join requests |
| `CLONE_ENABLED` | True | Allow `/clone` |
| `MAX_CLONES` / `MAX_CLONES_PER_USER` | 20 / 3 | Limits |
| `BACKUP_MAX_MB` | 2000 | Larger clone files are not copied |
| `ALLOW_OLD_LINKS` | False | Old links work again, but anyone can forge them |
| `START_MESSAGE`, `FORCE_SUB_MESSAGE` | built in | HTML; `{first} {last} {id} {mention} {username}` |
| `START_PIC`, `FORCE_PIC` | none | Picture URL |
| `CUSTOM_CAPTION` | none | `{filename}`, `{previouscaption}` |
| `DISABLE_CHANNEL_BUTTON` | True | Share button on Bin posts |

## Commands
Everyone (main bot): `/start` `/id` `/clone` `/myclones` `/cancel`

Admin / clone owner: send a file to get a link, `/batch`, `/genlink`, `/broadcast`, `/stats`

Main admin only: `/clones`, `/delclone <id>`

## Notes
- Use a persistent host. On free plans that sleep, clones stop while asleep.
- Clone bot tokens are stored in your MongoDB, so keep `DB_URL` private.
- Clone users can upload anything, and copies land in your channel. Check it and remove abusers with `/delclone`.

## Credits
Based on the File Sharing Bot by [Madflix Bots](https://github.com/JishuDeveloper/File-Sharing-Bot). GPL-3.0.
