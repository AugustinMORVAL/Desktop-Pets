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

**Family**:
A group of pets of the same kind that share one spot on the shelf (e.g. the Dog family). A pet with no family is its own family. On disk, the folder its pets sit in: `assets/pets/<family>/<name>/`.
_Avoid_: group, species, category

**Variant**:
One pet within a family.
_Avoid_: skin, version

**Lead variant**:
The variant a family's spot shows, and the one let out when the spot is clicked.
_Avoid_: default variant, main pet

**Catalogue**:
Every pet the shop has, with its sprite sheet, frames and family.
_Avoid_: library, collection, registry

**New arrival**:
A sprite sheet the user has picked and is unpacking, before it is named and joins the catalogue.
_Avoid_: draft pet, import

## The shop

**Pet shop**:
The panel under the menu-bar icon where pets are let out, brought home, added, renamed and removed.
_Avoid_: panel, menu, settings window

**Desktop Pets window**:
An ordinary window with a sidebar of pages (Pets, Add a pet, Play, Settings) that manages the same pet shop; the tray icon opens it on Windows.
_Avoid_: hub, dashboard, settings window

**Shelf**:
The rows of spots in the pet shop, one spot per family.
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
