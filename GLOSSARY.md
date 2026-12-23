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
An ordinary window with a sidebar of pages (Pets, Families, Add a pet, Play, Settings) that manages the same pet shop; the tray icon opens it on Windows.
_Avoid_: hub, dashboard, settings window

**Shelf**:
The rows of spots in the pet shop: one spot per family first, then one per pet, by species.
_Avoid_: grid, list

**Out / Home**:
A pet is *out* when it lives on the screen, *home* when it only sits on the shelf.
_Avoid_: active/inactive, shown/hidden, enabled

**Interaction**:
Something the user asks of every pet that is out: Call, Treat, Play, Nap, or turning Chase on/off.
_Avoid_: action, command (in user-facing talk)

**Size**:
How big pets are drawn, from Tiny to Large.
_Avoid_: scale, zoom

**Pace**:
How lively pets are: Calm, Balanced or Playful. The user's choice, for every pet.
_Avoid_: mood, energy (that is how rested one pet is), mode

**Rest**:
What goes over the pace for a while: every pet *asleep* (focus, quiet time) or *still* (the system asks for less motion).
_Avoid_: pause, freeze

## The work day

**Focus**:
A stretch of work the user times, pets asleep beside them, followed by a **break** when they wake up and stretch, then again until stopped.
_Avoid_: pomodoro, session (that is an AI tool's), timer

**Quiet time**:
A while during which every pet sleeps and nobody says anything.
_Avoid_: do not disturb, mute, snooze

**Breathe with me**:
A pet sitting and swelling and shrinking with slow breaths, for the user to follow.
_Avoid_: meditation, exercise

**Bubble**:
What a pet has to say, over its head. A click takes it away.
_Avoid_: notification, toast, popup

**AI tool**:
A coding agent the user can connect: Claude Code, Codex, Copilot CLI, Cursor, Gemini CLI.
_Avoid_: agent (in user-facing talk), assistant, bot

**Session**:
One conversation at work in an AI tool, in one project folder: *working*, *needs you*, *hit a problem* or *done*.
_Avoid_: thread, task, job

**Signal**:
The two lines a connected tool leaves when a session changes: its state and its project folder.
_Avoid_: event, message

## A pet's life on screen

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
