# Desktop Pets

Little animals that live on the user's screen, managed from a pet shop under the menu-bar (tray) icon.

## Pets and their looks

**Pet**:
One animal the shop knows about, identified by its name; it may be out on the screen or at home.
_Avoid_: cat (as a generic word), sprite, character

**Sprite sheet**:
The single image a pet is drawn from: 6 columns × 8 rows, one row per animation, pet facing right.
_Avoid_: spritesheet, atlas, image

**Frame**:
One cell cut from a sprite sheet: a given animation at a given index.
_Avoid_: sprite, tile

**Species**:
What kind of animal a pet is (Dog, Cat, Pokémon…); pets are grouped by species on the shelf and the Pets page, like a category. A pet with no species of its own is its own species. On disk, the folder its pets sit in: `<pets folder>/<species>/<name>/`.
_Avoid_: family (that is the user's lineup), category, kind, variant

**Family**:
A lineup the user builds from any pets, the ones that came with the app or their own, each at most once. A pet can be in several families. Letting a family out brings exactly its pets out and sends every other pet home; a family is *out* when exactly its pets are out. The user can build as many as they like.
_Avoid_: group, team, preset, species

**Catalogue**:
Every pet the shop has, with its sprite sheet, frames and species.
_Avoid_: library, collection, registry

**Pets folder**:
The user's own copy of the catalogue on disk, in their app-data folder. Pets that come with the app (`assets/pets/`) are copied into it once; the app never writes to `assets/pets/`.
_Avoid_: assets folder, library

**New arrival**:
A sprite sheet the user has picked and is unpacking, before it is named and joins the catalogue.
_Avoid_: draft pet, import

## The shop

**Pet shop**:
The panel under the menu-bar icon where pets and families are let out, pets brought home, added, renamed and removed.
_Avoid_: panel, menu, settings window

**Desktop Pets window**:
An ordinary window with a sidebar of pages (Home, My list, Pets, Marketplace, Friends, Settings) that manages the same pet shop; Families, Add a pet and Treasures are entries under Pets, shown while Pets is open. The tray icon opens it on Windows.
_Avoid_: hub, dashboard, settings window

**Need**:
What the user wants at this moment, one big tile each on Home, under "What do you need right now?": Focus, Take a break, Play, Rough day. A tile opens its choice under it.
_Avoid_: mood, action, category, shortcut

**Pet menu**:
What a right-click on a pet on the screen opens: focus, hold a thought, my list (with reminders and notes), take a break, play, rough day, open the window, send that pet home. The tray's menu on Windows has the same entries.
_Avoid_: context menu, pop-up (that is the pet shop)

**Shelf**:
The rows of spots in the pet shop: one spot per family first, then one per pet, by species.
_Avoid_: grid, list

**Out / Home**:
A pet is *out* when it lives on the screen, *home* when it only sits on the shelf.
_Avoid_: active/inactive, shown/hidden, enabled

**Interaction**:
Something the user asks of every pet that is out: Call, Treat, Play, Nap, or turning Chase on/off.
_Avoid_: action, command (in user-facing talk)

**Pace**:
How lively pets are: Calm, Balanced or Playful. One choice, for every pet. Someone new starts with Calm.
_Avoid_: mode, speed, mood

**Focus**:
A stretch of work, 15, 25 or 50 minutes (or just 5), during which every pet sleeps; once time is up they wake. Stopped early, it brings no break and no treasure, but a kind word all the same.
_Avoid_: pomodoro, session (in user-facing talk), work mode

**Just 5 minutes**:
A focus of 5 minutes, for when starting is the hard part. When time is up, the pet asks whether to keep going. It never
changes the usual length.
_Avoid_: mini focus, short session, trial

**One thing**:
What a focus is for, in the user's words, if they want to say; it can come from My list. It hangs under the cushion and is
forgotten afterwards (a thing on My list stays there until it is ticked).
_Avoid_: goal, objective

**Thought**:
An idea that comes up during a focus, handed to the pet, which holds it and gives it back afterwards. The user ticks it away.
_Avoid_: note and reminder (other things now), task, distraction (in user-facing talk)

**Reminder**:
A few words the user wants to hear again at a moment they pick, once, every day or on weekdays. A pet comes over and says it.
Until it is done it is *waiting*, at the top of its list.
_Avoid_: alarm, alert, notification, overdue, late, snooze

**Note**:
A few words on a small paper that stays on the screen, held by a paw-shaped pin. *Pinned up*, *folded* to a tab, or *taken
down* into the list of notes. Five at most are up at once; *Hide notes* takes them all off the screen for a while.
_Avoid_: sticky note, post-it, memo, widget

**My list**:
What the user would like to do or not forget, kept by the pets: *things*, each with its words and, if they want, up to five
*tiny steps*. Nothing on it is counted, late or judged, and nothing moves by itself.
_Avoid_: to-do list, tasks, backlog, project (in user-facing talk)

**Today / Later**:
The two parts of My list. *Today* has room for three things; *Later*, folded away, holds the rest.
_Avoid_: priority, due, overdue, inbox

**Done today**:
What was ticked today, and what they add because it never was on the list. It starts afresh when the next day begins, at four
in the morning.
_Avoid_: history, completed, statistics, streak

**Pick one for me**:
A pet picks one thing from My list, for when choosing is the hard part, and offers to begin with 5 minutes. Not on a rough day.
_Avoid_: suggestion, random task

**Enough for today**:
The user closes the day: a pet has a warm word, what was done is in sight, and the pets have a nap. Never offered by itself.
_Avoid_: end of day review, shutdown, summary

**Treasure**:
A small thing a pet brings back after a finished focus or a moment of rest: a leaf, a shell, a button… Kept for good on
the shelf in the window, under Pets.
_Avoid_: reward, prize, badge, collectible, achievement

**Cushion**:
The small pet bed that keeps the time during a focus, with one pet asleep in it instead of on the screen.
_Avoid_: timer window, widget, basket

**Break**:
Time off with a pet. *Take a break* offers the exercises at any moment. The five minutes after a finished focus are one too:
the pet on the cushion offers them, and the game.
_Avoid_: reward, pause

**Exercise**:
Something short a pet does with you: Breathe with me, Stretch with me or Look away. One at a time; the other pets keep their
place meanwhile. Stopped early, it ends with a kind word too.
_Avoid_: session, therapy, training, workout

**Breathe with me**:
One pet sits and breathes slowly for about a minute, swelling and shrinking, its bubble saying when to breathe in and out.
_Avoid_: meditation

**Stretch with me**:
One pet stretches slowly while its bubble proposes four easy stretches, about 50 seconds in all. They can be done sitting.
_Avoid_: gymnastics, yoga

**Look away**:
A rest for the eyes: a pet asks you to look at something far away, goes to the edge of the screen for 20 seconds, and comes
back to tell you.
_Avoid_: eye exercise, 20-20-20

**Rough day**:
For a day when the user feels low, anxious or worn out: the pets that are out lie down close by and stay quiet for about half
an hour, and one of them offers a *tiny idea* at a time. Nothing is asked about how they feel, and nothing is kept.
_Avoid_: mood, crisis mode, depression mode, therapy, check-in

**Tiny idea**:
One very small thing offered on a rough day, such as a sip of water. Never a list, never followed up.
_Avoid_: task, goal, tip, advice

**Fetch**:
One pet runs after the *ball* the user throws, and brings it back. The one asked does it, else the nearest.
_Avoid_: ball game, catch

**Stroll / Run**:
The two ways to play the game of the break. *Stroll*: the pet walks, nothing ends it and nothing is counted. *Run*: faster and
faster, until the pet bumps into something, with a score.
_Avoid_: easy / hard mode, level

**Less motion**:
Pets keep their place (sit, lie down, look around) because the user's system asks to reduce motion. They still answer what they are asked. A switch in Settings lets the app ignore the system.
_Avoid_: still mode, reduced pace, accessibility mode

**Size**:
How big pets are drawn, from Tiny to Large.
_Avoid_: scale, zoom

## The marketplace

**Marketplace**:
Where people share pets and families, browsed from the Desktop Pets window; it lives on a server, not on your computer.
_Avoid_: store, gallery, shop (that is the pet shop)

**Creator**:
Someone who has shared something, known by the name they chose. No account: a key kept in their app proves it is them.
_Avoid_: author, user, account

**Share**:
Put one of your pets or families on the marketplace, or update what is there.
_Avoid_: publish, upload

**Report**:
Tell the marketplace's owner, in public on GitHub, that a shared pet shouldn't be there.
_Avoid_: flag, complaint

**Friend**:
Another creator who shares private pets with you, and you with them: one asked with a friend code, the other accepted.
They have their own page in the window, apart from the marketplace.
_Avoid_: contact, follower

**Friend code**:
What you give someone so they can ask to be your friend. It opens nothing by itself, and can be replaced; the key stays secret.
_Avoid_: key, invite, link, ID

**Who can see it**:
Who a shared pet is for: *Everyone* (the marketplace) or *Friends* (all of them, or the ones picked). A pet for friends is *private*.
_Avoid_: visibility (in user-facing talk), permissions, unlisted

**Card**:
The window about one pet: what it does, its species, who made it and its bio.
_Avoid_: profile (that is a creator's), details page

**Bio**:
What a pet's maker says about it on its card: a line or two, its character, its favourite thing.
_Avoid_: description

**Pet file**:
One of your pets saved as a single `.deskpet` file, to give to someone without the marketplace.
_Avoid_: export, archive, package

## A pet's life on screen

**Bubble**:
What a pet says, over its head: one short line, and a choice or two at most (four in the bubble over the cushion, once a focus is finished). Only one is on the screen at a time; ignored, it fades.
_Avoid_: notification, tooltip, message, popup

**Posture**:
How a pet's body is set: standing, sitting or lying. Moving from one posture to another takes a transition animation.
_Avoid_: pose, state

**Behaviour**:
Something a pet chooses to do on its own or in response to the user: idle, wander, zoomies, sit, play, stretch, nap, hop, chase, run away.
_Avoid_: activity, mood

**Step**:
One piece of a behaviour: a pose held, a move along the ground, a jump through the air, a chase, a sleep.
_Avoid_: action, animation (for the whole piece)

**Routine**:
The planned sequence of steps a pet will perform, including the posture transitions between them.
_Avoid_: queue, plan, script

**Chase**:
A pet running after a cursor that the user waves quickly near it.
_Avoid_: follow, track

**Energy**:
How rested a pet is; running drains it, napping and petting restore it.
_Avoid_: stamina, tiredness
