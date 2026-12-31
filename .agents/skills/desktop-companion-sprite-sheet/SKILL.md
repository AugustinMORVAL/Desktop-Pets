---
name: desktop-companion-sprite-sheet
description: Generate a game-ready 2D pixel-art sprite sheet (8 animation rows, equal cells) for a desktop companion or desktop pet, keeping the character identical and facing the same way in every frame. Use when asked for a desktop pet or companion sprite sheet, or to turn a pet, character or photo into one.
---

# Desktop Companion Sprite Sheet

## Summary

Generate game-ready 2D pixel-art sprite sheets tailored for interactive Windows desktop companions. Every sheet keeps character identity, proportions, pixel texture, baseline alignment, and facing orientation consistent across sequential animation frames arranged in equal-sized grid cells on a transparent background.

## When to Use

Use this skill when the user asks to:

  - Create a sprite sheet or multi-animation asset grid for a Windows desktop companion or desktop pet
  - Produce sequential pixel-art animation rows such as idle/blinking, walking, running, sitting, sleeping, jumping, playing with paws, and stretching
  - Adapt or maintain a consistent 2D pixel-art character design across multiple companion poses and actions
  - Prepare clean, borderless, label-free sprite sheets with equal cells and transparent backgrounds for companion apps

## Steps

1.  **Lock the character design:** Establish or preserve the character's silhouette, proportions, palette, markings, eyes, outline weight, pixel-art shading, and facing direction before generating frames. Keep the design unchanged across every animation.
2.  **Preserve left/right facing orientation:** Follow the user's or reference character's facing orientation (such as facing right in the reference) across all frames and animations unless the user explicitly asks to change facing orientation. Do not flip or reverse left/right direction just to suggest turning or mirroring unless the user requests orientation changes.
3.  **Build natural, smooth sequential motion:** Keep sequential frames tightly connected in pose progression, limb/tail/ear arc, breathing/blinking timing, and ground contact so loops and actions animate smoothly without jarring jumps or abrupt pose resets—matching the natural flow seen in `iris.jpg`.
4.  **Define the animation set:** Draw exactly 8 rows, one animation per row, in this order from top to bottom: idle and blinking, walking, running, sitting, sleeping, jumping, playing with paws, stretching. Draw exactly 6 frames in every row, never fewer or more.
5.  **Set grid and canvas rules:** Lay the sheet out as a grid of exactly 6 columns × 8 rows (48 drawings) of equal-sized cells, with no empty cell and clear space around every drawing so no pose clips or touches neighboring cells. Maintain a consistent ground baseline or pivot across grounded poses, and keep cyclic loops smooth from end to start.
6.  **Render cleanly for desktop companions:** Produce polished 2D pixel-art sprites on a transparent background with no text, labels, borders, drop shadows, or decorative props.
7.  **Verify and disclose limitations:** Inspect frame alignment, cell consistency, orientation consistency, clipping, and background transparency. Disclose any unverified technical properties or artifacts rather than assuming a single-pass image output is exact.

## Gotchas

  - **Checkerboard backgrounds:** A rendered checkerboard pattern is not real alpha transparency. Treat it as an opaque background unless a real alpha channel is verified or produced.
  - **Identity, orientation, and scale drift:** Complex actions like jumping, stretching, or paw play easily stretch limbs, flip left/right facing unexpectedly, or shrink the character. Anchor proportions, facing direction, and baseline alignment to the base character design unless the user asks to change orientation.
  - **Crowded cells:** Wide stretches, leaps, or tail swings can clip cell edges if margins are too tight. Size cells generously for the widest pose in the set.
