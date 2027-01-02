# Desktop Pets: the full guide

Everything the app does, page by page. For a quick start, see the [README](../README.md).

## Your pets

The pets that come with the app (`assets/pets/`) are never changed. On first launch the app
copies them into your own pets folder, and pets you add, rename or remove stay there, across
restarts, updates and rebuilds:

- Windows: `%APPDATA%\DesktopPets\DesktopPets\pets`
- Mac: `~/Library/Application Support/DesktopPets/DesktopPets/pets`
- Linux: `~/.local/share/DesktopPets/DesktopPets/pets`

**Settings → General → Open folder** opens it. A pet that a newer version brings along joins yours; one
you removed doesn't come back. (To work on the bundled pets themselves, start the app with
`PETS_DIR=assets/pets`.)

To change which pets come with the app:

- **Add:** put a sheet in `assets/pets/<species>/<name>/`. Everyone gets it with the next release.
- **Change its art:** only new users see it; a copy someone already has is never overwritten.
- **Remove:** delete its folder, and add its sheet's SHA-256 to `RETIRED` in `src/market.py`, so nobody shares
  their copy as their own. People who have it keep it.

There is no main window to keep open: just the pets, and a paw icon in the menu bar (tray on Windows).
The pets never take keyboard focus, clicks around them go through to the window
behind, and they stay on top of other apps.

## The Desktop Pets window

On **Windows**, click the tray icon: the Desktop Pets window opens, an ordinary window that
stays until you close it. Right-click the icon for **Everyone out**, **All home**, **Let a family
out**, **Focus**, **Just 5 minutes**, **My list**, **Take a break**, **Play**, **Rough
day** and **Quit**.
On a Mac, the **Window ↗** link at the bottom of the pet shop opens it.

![Home: a greeting, and four tiles under "What do you need right now?"](img/home.png)

- **Home:** where the window opens. It asks **What do you need right now?** Click a tile, and a small choice opens under
  it; click it again to close it.
  - **Focus:** pick how long, then **Start**; or **Just 5 minutes**. See [Focus with your pets](#focus-with-your-pets).
  - **Take a break:** **Breathe**, **Stretch** or **Look away**. See [Take a break](#take-a-break).
  - **Play:** **Call**, **Treat**, **Play** or **Nap**, for every pet that is out, or [a ball](#throw-a-ball) to throw. If everyone is
    home, one comes out.
  - **Rough day:** your pets come and lie down close to you. See [Rough day](#rough-day).

  What is going on comes first on the page, with how to end it: a focus, an exercise or a rough day. Once a focus is
  finished, Home asks the same as the pet on the cushion. [Your thoughts](#hold-this-thought) are there too, while there
  are some; on a rough day they wait until you ask for them. **Everyone out** and **All home** are in the banner, with the
  pets that are out.

  ![Focus is open: what you have in Today to pick from, 15, 25 or 50 minutes, and Start](img/home-focus.png)

  ![During a focus: the one thing, the time left and Stop come first](img/home-focusing.png)

  ![After a focus: what to do in the break, and the thoughts that were kept](img/home-break.png)
- **My list:** three things for today, the rest for later; your reminders and your notes below. See [My list](#my-list),
  [Reminders](#reminders) and [Pinned notes](#pinned-notes).
- **Pets** opens your pets, and shows **Families**, **Add a pet** and **Treasures** under it in the sidebar.

  ![The Pets page and the entries under it](img/pets-menu.png)

  - **Pets:** every pet, grouped by species. A switch lets it out or brings it home. Click a pet to open its **card**:
    pick what it does (sleep, play, run…) or **See them all at once**, read its bio, or **Share** it.
    **Edit** on the card is where you change it: its name, its bio, its character and its favourite thing, its frames,
    or **Remove…** (click twice). **Edit frames…** opens every frame of the pet in one grid:
    - drag a frame onto another to swap them, also across animations; hold **Option/Alt** to copy it;
    - drag an animation's name onto another to swap the two;
    - drag the blue crop box to move it, or its sides or corners to resize it, when a drawing is clipped or shows its
      neighbour. Pick several frames first (click an animation's name for its whole line) to crop them all alike;
    - click a frame to pick it, or an animation's name to pick its whole line; **Cmd/Ctrl** + click adds or takes
      away, **Shift** + click picks everything up to there, **Select all** picks every frame;
    - **Mirror** and **Reset frame** change everything picked, and one **Undo** takes it back. A frame already
      mirrored turns back;
    - arrows pick a frame, **Shift** + arrows move it, **M** mirrors what is picked.

    Changes show at once, also on the pet on screen, and can be undone. **Done** keeps them; **Cancel** puts the pet back
    as it was when you opened the window. The sprite sheet is never changed.
  - **Families:** build your own families from any pets, the ones that came with the app or
    your own, as many as you like. A new family starts with the pets out on screen; **Pets**
    picks the rest. **Let out** brings exactly that family onto the screen and sends the
    others home. A pet can be in several families.
  - **Add a pet:** **Choose a sheet**, watch it walk, name it, optionally pick a species.
    Something faces left or is clipped? **Edit frames…** opens the same frame editor before you add it;
    **Cancel** drops the pet and its edits.
    No sheet? **Make your own with AI**: name or describe an animal or a character (or take a **Random idea**), and add a
    reference photo if you have one (without, the AI draws from your words). Then **Copy** the ready-made
    prompt or click **ChatGPT ↗** (opens with the prompt typed in, the photo ready to paste),
    **Gemini ↗** or **Copilot ↗** (prompt copied to paste, then **Copy the photo**), and choose
    the image the AI makes.
  - **Treasures:** the shelf of [little treasures](#little-treasures) your pets brought you.
- **Marketplace** and **Friends:** see [The marketplace](#the-marketplace) and [Friends](#friends).
- **Settings:** the sidebar turns into its sections (**Back** returns to where you were):
  - **General:** start with Windows or with your Mac; open the pets folder; **Quit**. On a Mac, the app must be in
    Applications; turn this off before you delete the app. If your pets don't come out when you log in, check **System
    Settings → General → Login Items**, where macOS lets you block it.
  - **Your pets:** how they behave, and how they are on your screen. **Pace and size** on the Pets page opens it too.
    - **Pace** is for all your pets: *Calm* ones stroll, sit and nap, and never run, hop or chase on their own; *Playful*
      ones dash about; *Balanced* is in between. You start with *Calm*; if you used the app before there was a choice,
      your pets stay *Balanced*. They still answer Call, Treat, Play and Nap.
    - **Chase the mouse:** wave the mouse quickly near a pet and it runs after it. It is greyed out while they are calm,
      and comes back as you left it.
    - **Less motion when your computer asks** (on by default): if your system is set to reduce motion, pets keep their
      place. They sit, lie down and look around, without walking about, hopping or dropping in from the top, and still
      answer when you call them or give a treat.
    - **Size:** from Tiny to Large.
    - On a Mac, **Follow me to every desktop** (on by default) shows the pets on all your desktops (Spaces) and over
      full-screen apps; off, they stay on the desktop they are on. Windows always shows them on every virtual desktop.

    ![Settings, Your pets: the keyboard's focus ring is around the Less motion switch](img/less-motion.png)
  - **Appearance:** the window's palette, picked from previews (Warm, the default, Neutral or High contrast), and zoom
    (also **Ctrl +**, **Ctrl −**, **Ctrl 0**; on a Mac, **⌘ +**, **⌘ −**, **⌘ 0**).
  - **About:** links to the project, reporting an issue and the changelog; **Copy** system
    information for a bug report (versions and pet counts, no names or files).

## The marketplace

The **Marketplace** page of the window shows the pets and families other people share.

- **Add** brings a pet into your shop and out onto your screen; **Add family** brings the whole lineup. A pet whose
  name you already use gets its creator's too (Olive Zoe).
- Click a pet to open its card: pick what it does or **See them all at once**, before you add it. The card also has
  its bio, its species, who made it, how often it was downloaded and the creator's other pets.
- Pick a species to see only its pets, and choose **Newest first** or **Most downloaded**.
- Click **by …** to see everything one creator shares, or search by pet or creator.
- **Share** on a pet's card (**Pets**) or on a family (**Pets → Families**) puts it there: choose the name you're shown as and
  confirm you made it. It appears on the marketplace at once.
  The pets that come with the app can't be shared, alone or in a family: everyone has them already.
  Under **Who can see it**, choose **Everyone** or [**Friends**](#friends).
  **Share** again to update it, also after changing its bio; **Stop sharing** (or **Remove** on its card) to take it down.
- Something that shouldn't be there? Open the pet and click **Report**: it starts a GitHub issue with the pet's details,
  for you to add why and post. It is public, and you need a GitHub account.
- There is no account. **Settings → Marketplace** has your name and your key: copy the key to keep your profile on a
  new computer, and don't post it.

Sharing sends the pet's sprite sheet, its name, species, bio and frame edits, your chosen name, and who can see it.
Nothing else.

## Friends

Share a pet with your friends only, and see what they share with you, on the **Friends** page of the window.

1. Open **Friends**, choose your name and click **Get my friend code**.
2. **Copy** the code and send it to your friend. They type it on their own Friends page, and you **Accept** their request.
   Or type theirs: one of you is enough.
3. Click **Share a pet** and pick one of yours. **Friends** is already chosen: all of them, or turn **All my friends** off and pick.

- What your friends share with you is under **From friends**. A new pet or a request also shows as a notification: click
  it to see the pet's card, then **Add to shop**. Once you have a friend code, the app looks at startup and every
  30 minutes.
- A dot on the menu-bar (tray) icon means something new: click the icon to see it.
- You can change who sees a pet at any time: **Share** on its card. From **Everyone** to **Friends**, it leaves the marketplace.
- **Remove** a friend, or **Stop sharing**, and they no longer see the pet. If they had already added it, they keep it.
- A code only lets someone ask. **Get a new code** stops the old one; your friends stay.
- The person who runs the marketplace can see these pets too.
- A family is for everyone, so it can't have a pet that is only for friends.

## Give a pet to someone

To send a pet without putting it on the marketplace, click it on the Pets page, then **Share** and **Save as a file…**. You
get a `.deskpet` file with its sprite sheet, name, species, frame edits, bio and the name you're shown as. Your key is
never in it. Send it like any file; in a chat app, send it as a document.

To open one, double-click it, go to **Pets → Add a pet → Open a pet file**, or pick it from the pet shop's cardboard box on a
Mac. With a double-click or from Add a pet, the pet's card opens first, to see everything it does and what its maker says
about it; **Add to shop** keeps it. Double-clicking needs the installed app, not a copy run from source.

Only pets you made can be saved. A pet someone sent you stays theirs: it says who made it, and you can't share it or
pass it on from the app.

## The pet shop

Click the menu-bar icon (Mac). The shop stays open until you press Esc or click outside it.

- **Families** (top shelf): click one to let that family out and send the others home;
  click it again to bring it home. **+ Family**, or right-click a family, opens the
  window's **Pets → Families** to build or change one.
- **Pets:** one spot per pet, grouped by species. Click a pet to let it out on your screen
  or bring it home; pets that are out walk and glow, pets at home sit faded.
  **Everyone out · All home** under the shelves does it for all of them. With many pets, the shelves scroll.
- **Right-click a pet** to rename it or remove it from the shop (it asks twice, and the
  pet's folder goes to the Trash).
- **The cardboard box (+ New pet):** pick a sprite sheet, give the pet a name and,
  optionally, a species: one you have (Dog, Cat…), or a new one (e.g. Pokémon).
  **Edit frames ↗** carries on in the window's **Pets → Add a pet**, with its frames open to edit.
- **Interactions** (for every pet that is out; if everyone is home, one comes out): **Call** them over, give a **Treat**,
  **Play**, **Nap**, and **Chase** on/off (they run after a waving mouse; not while their pace is Calm).
- **Size:** from one paw (Tiny) to four paws (Large).
- **Focus**, **Just 5 minutes** and **Take a break:** the buttons at the bottom start or stop them: see
  [Focus with your pets](#focus-with-your-pets) and [Take a break](#take-a-break).
- **My list:** opens the same entries as in a pet's menu. See [My list](#my-list).
- **Ball** and **Rough day:** start them here too; while one is on, its button opens what you can do with it. See
  [Throw a ball](#throw-a-ball) and [Rough day](#rough-day).

In the window and in the shop, **Tab** moves from button to button, with a ring around the one you are on. On a Mac, turn on
**System Settings → Keyboard → Keyboard navigation** first.

## Focus with your pets

On the window's **Home**, click **Focus**, pick 15, 25 or 50 minutes and press **Start**. **Focus for 25 min** in the pet shop (Mac)
or in the tray icon's right-click menu (Windows) starts one of the length you picked last.

- Every pet falls asleep, whatever its pace. You can still click or call one: it goes back to sleep afterwards.
- One of them, picked at random among those that are out, sleeps in a small pet bed, the **cushion**, that keeps the time: five
  paws fill up as you go. Drag it wherever you like; it comes back there next time.
- To stop early, use the cushion's **✕** (click twice), or **Stop** where you started it.
- Stopping early is fine: a pet has a kind word for you.
- When time is up the pets wake and stretch, and a notification tells you. A moment later the pet on the cushion shows you
  the [little treasure](#little-treasures) it brought. Then you have a 5-minute break, and it asks what you would like:
  **Breathe**, **Stretch**, **Look away** (see [Take a break](#take-a-break)) or **Play** its game.
  Leave the question and it fades; a click on the cushion asks again, as often as you like, and Home shows the same choice.
  The **✕**, or **Not now** on Home, puts the cushion away.
  It leaves by itself after the break, without cutting short what you are doing.

![The pet on the cushion brought a button, and asks what you would like in your break](img/break-choice.png)

**The game:** walk or run through the house with your pet. Pick with the mouse, or with **←** **→** and **Space**; your choice is
remembered.

- **Stroll:** the pet walks at an even pace and hops over the few things in its way by itself. No score, and nothing ends
  it: stop when you like with **Esc**. **Space** or a click makes it hop, just for fun. It is slower with less motion.
- **Run:** you make it jump over what is in the way with **Space**, **↑** or a click. Press again in the air to go higher: a
  tower of boxes takes two jumps. Under a lamp, stay on the ground. It gets faster as you go, and things come closer together.
  Your best score, and who did it, stay on Home, under **Focus**.

![A stroll through the house](img/stroll.png)

Play as often as you like during the break; a game already started is never cut short. The only way to play again after that is
to finish another focus. The game waits if you switch to another window; **Esc** closes it.

While the computer sleeps, the time stands still. Quitting the app ends the session.

### Just 5 minutes

For when starting is the hard part. It is in a pet's menu, on Home under **Focus**, in the pet shop (Mac) and in the tray icon's
menu (Windows). After 5 minutes the pet asks whether you want **15 more** or **Break time**, which leads to the usual
choice. Leave the question, and it fades: you finished a focus like any other. Your usual length stays as it was.

![After 5 minutes, the pet on the cushion shows a marble and asks: Keep going?](img/just-five.png)

### One thing

On Home, under **Focus**, you can say what the one thing is before you start. It hangs under the cushion while you focus,
and Home shows it too; rest the mouse on it to read a long one whole. You can always leave it empty. It is forgotten when the focus is over.

What is in Today on [My list](#my-list) is there too, to click instead of typing. Then the tag under the cushion has a box: click the tag when it is
done, during the focus or in the break after it. Click it again if it isn't done after all.

![The cushion during a focus, its one thing with a box to tick](img/list-cushion.png)

### Hold this thought

Something comes to mind while you focus? Click the cushion, type it, press **Enter**: the pet holds it, and you go on. **Esc**
closes the box. **Hold this thought** is also in a pet's menu, in the pet shop (Mac), in the tray icon's menu (Windows),
and on Home (**Hold a thought**).

![The box for a thought, over the cushion with its one thing](img/hold-thought.png)

When time is up, a tag under the cushion says how many thoughts it has for you: click it when you are ready. If you don't, or
if you stopped early, a pet tells you once the cushion is gone, and **Show me** opens them. They are at the top of Home, to
copy, or to tick away with **Done**, one by one or all at once. **Undo** brings back what you ticked last, until you leave
the page. **Your thoughts** in the same menus opens them later. **Add to my list** moves one to [My list](#my-list).

![Three thoughts, each with Copy and Done](img/your-thoughts.png)

Thoughts stay on this computer, in the app's settings, until you tick them away, even if the app quits in the middle of a
focus. A pet can hold 50 of them, up to 200 letters each, and says so when it can't take one more.

## My list

What you would like to do, or not forget. Your pets keep it, and you only see a little at a time. It is on the **My list** page
of the window, and under **My list** in a pet's menu, in the pet shop (Mac) and in the tray icon's menu (Windows).

![My list: three things in Today, one of them open with its tiny steps](img/my-list.png)

- **Today** has room for three things. The rest waits in **Later**, folded away. When Today is full, what you add goes to Later,
  and the page says so.
- Tick what is done: it goes to **Done today**, and a pet hops with a heart (with less motion, it sits). **Undo** takes back what
  you did last, and a click on a ticked box puts the thing back on your list.
- **Focus on it** starts a focus with that as its [one thing](#one-thing).
- **More** opens a thing: cut it into up to five **tiny steps**, start with **Just 5 minutes**, move it up or down, leave it for
  later with **Not today**, change its words, or remove it. Closed again, it only shows its next step. After the last step, it asks
  whether the whole thing is done.
- Whatever is left in Today is still there tomorrow. Nothing is counted, and nothing is ever late.

### Remember this

**Remember this…** opens a small box by the pet. Type, press **Enter**, and it is on your list. The box stays for another one;
**Esc** closes it.

### Pick one for me

For when choosing is the hard part. A pet picks one thing, from Today if there is something: **Just 5 minutes** starts with it,
**Another one** picks again. It isn't there on a [rough day](#rough-day): nothing asks you to choose then.

![A pet asks: How about "Put the washing on"?](img/pick-one.png)

### Done today, and enough for today

**Done today** has what you ticked. **Add something you did** is for all the rest: getting up counts. It starts afresh at four in the
morning, so a late evening stays in one piece.

**Enough for today** closes the day when you say so. A pet has a warm word, the page shows what you did, and your pets have a
nap. What is left can stay, or **Put the rest in Later**. You can go on whenever you like.

![Enough for today: what was done, and nothing else](img/enough.png)

Your list stays on this computer, in the app's settings, and is saved at each change. Later holds 100 things, of up to 200 letters
each.

## Little treasures

After a finished focus, and now and then after a whole [exercise](#take-a-break), a pet brings you something small it found: a leaf,
a button, an old key… They are all on a shelf in the window, under **Pets → Treasures**, and they are yours to keep.

![The shelf of treasures, with outlines for the others](img/treasures.png)

## Reminders

Something to do later? Give it to a pet, and forget about it until then.

![A few words, then one click on a moment](img/remind-me.png)

1. Pick **My list → Remind me…** in a pet's menu, in the pet shop (Mac) or in the tray icon's menu (Windows), or
   **Remind me…** on the window's [My list](#my-list) page. For something on your list, open it with **More** and click **Remind me**.
2. Type a few words, up to 200 letters.
3. Click a moment, and it is set. **Another time, or every day…** has the rest: a day and a time of your choice, **Every day**
   or **Weekdays**, and **Even while I focus, or on a rough day**.

When it is time, a pet walks over to your mouse and tells you: **Done**, or **In 10 minutes** to hear it again a little later.
With less motion, it tells you from where it is.

![A pet says: You asked me: call the dentist](img/reminder.png)

- Leave the bubble and it fades. The reminder then waits, without a word: there is a yellow dot on the menu-bar (tray) icon
  until you have seen it, and it is on top of your reminders; **1 reminder waiting** in the menus takes you there. A pet
  says it once more when you come back to your computer after a while, and that's all.
- During a focus, a rough day, an exercise or the game, and while you type a thought or a note, reminders wait for the end.
- The app was closed, or your computer asleep? You are told soon after, and several at once make one line.
- When no pet is out, you get a notification instead. Click it to open the list.
- 9:00 is 9:00 on the clock where you are, also after a flight and when summer time starts or ends.
- In the list you can change or remove a reminder, and undo a removal until you leave the page.

**Please don't count on reminders for medicine or anything vital:** the app may be closed.

## Pinned notes

A few words on a small paper that stays in sight.

![Two notes open and one folded, beside a pet](img/notes.png)

- **Pin a note…** is next to **Remind me…** everywhere. Type up to 200 letters, pick one of four papers, and press **Enter**.
  **Shift + Enter** starts a new line. A click elsewhere keeps your words too.
- Drag a note anywhere. It stays there, also after a restart. If its screen is gone, it moves to one you have, and goes back
  when that screen returns.
- Click its **paw** to fold it to a small tab, and again to open it. Double-click it, or use its **pencil**, to edit it.
- Its **cross** takes it down: it stays in your list, where you can put it up again or throw it away.
- **Hide notes** takes them all off the screen at once, for a call or a shared screen. While notes are up, it is at the first
  level of the same menus, on the **My list** page, and in the menu of a note (right-click it). They stay
  hidden, also after a restart, until you pick **Show notes**.
- Five at most are up at once. Now and then, a pet that passes by sits down beside one for a moment.

What you type in reminders and notes stays on this computer.

## Take a break

Three things to do with a pet, at any moment: from its menu, the window's Home, the pet shop (Mac) or the tray icon's
menu (Windows).

- From a pet's menu, that pet does it with you; from elsewhere, one that is out. If everyone is home, one comes out.
- The other pets keep their place until it is over.
- To stop early, click the pet, or **Stop** where you started it. However short, it counts.
- It works during a focus too: the pet goes back to sleep afterwards.

### Breathe with me

A pet sits down and breathes slowly for about a minute. It swells as you breathe in and shrinks as you breathe out, and a
bubble over its head says when.

![A pet breathing in, then slowly out](img/breathe.png)

### Stretch with me

A pet has a long, slow stretch, and its bubble proposes four easy ones for you, about 50 seconds in all: shoulders, neck, hands,
arms. You can stay seated. Do only what feels good, and skip the rest.

![A pet stretching, its bubble proposing a stretch](img/stretch.png)

### Look away

A rest for your eyes. The pet asks you to look at something far away, goes off to the edge of the screen, and keeps quiet for 20
seconds. Then it comes back, hops, and says so. There is no sound, so its bubble waits until you move the mouse, for a minute at most. With less
motion, the pet turns its back and lies down instead, and stretches when it is time.

## Rough day

For a day when you feel low, anxious or worn out. Pick **Rough day** in a pet's menu, on the window's Home, in the pet
shop (Mac) or in the tray icon's menu (Windows).

![Four pets lying close together, one of them offering one tiny idea](img/rough-day.png)

- The pets that are out walk over, lie down close to each other near your mouse, and stay quiet for about half an hour. If
  everyone is home, one comes.
- One of them says hello. **Just stay with me** is a full answer: they stay, and say nothing more. **One tiny idea** offers one
  very small thing, such as a sip of water; **Another one** offers something else. Nobody asks whether you did it.
- For more ideas, or to end it with **Back to usual**, go back to where you started it. Your pets are then as lively as before.
- **It feels too heavy** is there the whole time, with who to turn to when it is too much to carry alone. Home shows
  those words for as long as it is on.
- A focus or a break in the middle doesn't end it. Quitting the app does. Nothing about it is written down or sent anywhere.

![The menu of a pet, on an ordinary day and during a rough day](img/rough-day-menu.png)

![Home on a rough day: the pets lying down, who to turn to, One tiny idea and Back to usual](img/home-rough-day.png)

Your pets are company. They try to help, but nothing they say is medical advice.

## Throw a ball

**Throw a ball**, under **Play** in a pet's menu and in the tray icon's menu (Windows), on the window's Home (under
**Play** too) or in the pet shop (Mac), brings out a ball.

![A pet runs after the ball, brings it back and is happy](img/fetch.png)

- Drag the ball and let go to throw it. Or just click it, or pick **Throw the ball** in the same menu: it goes by itself.
- The pet you asked fetches it and brings it back where you threw it from; otherwise, the nearest one does. The others don't mind.
- Right-click the ball, or pick **Put the ball away**, when you have had enough. Left alone for a minute, it leaves by itself.
- A *Calm* pet trots. With less motion, the ball only rolls a little and the pet walks.
- There is no ball during a focus, an exercise or a rough day.

## Playing with a pet on screen

**Right-click a pet** to open its menu: start or stop a focus, open your list, ask it to remind you of something, pin a note,
take a break with it, play, throw a ball, have a rough day together, open the window, or send it home.

![The menu of a pet, with My list open](img/pet-menu.png)

Now and then a pet says something in a **bubble** over its head, sometimes with a choice or two. Leave it, and it fades by
itself. It never takes the keyboard from what you are doing.

![A pet asks something, with two choices](img/bubble.png)

| You do | The pet does |
|---|---|
| Wave the mouse quickly near it | Gets curious ("!"), runs after the cursor, swats at it, or jumps at it if it's above |
| Click it | A heart, then a hop, a swat or a happy pause |
| Click it while it sleeps | Wakes up startled and stretches |
| Click it 4 times fast | Gets annoyed and runs off |
| Rest the mouse on it | Purrs: hearts float up, eyes close |
| Drag it | Picks it up by the scruff; let go and it falls (or flies, if you throw it) |

## Sprite sheets

A pet is one image of **6 columns × 8 rows**, rows from top to bottom: idle, walk, run,
sit, sleep, jump, play, stretch, with the pet facing right. The background can be
transparent or a plain colour (white, black…): it is removed automatically.

A sheet with another number of columns works too: the app counts them. With fewer than 6, some drawings show twice
in a row; with more, some are left out.

Adding one through the cardboard box or **Pets → Add a pet** is easiest. By hand: make a folder
`<species>/<name>/` in your pets folder (see [Your pets](#your-pets)), put the image in it as `sheet.png`
(or `.webp` / `.jpg`), and restart.
The species folder groups pets of a kind (`assets/pets/dog/biscuit/`); a pet with no species
gets a folder of its own (`assets/pets/<name>/<name>/`). Pet names must be unique across species.
Families are not folders: they live in the app's settings.
Optional `pet.json` next to the sheet: `{"flip": ["idle"]}` or `{"flip": "all"}` mirrors rows
drawn facing left. Frame edits made in the app are kept there too, under `"order"`.

## Make sprite sheets with your AI agent

The prompt behind **Make your own with AI** is also an agent skill:
`.agents/skills/desktop-companion-sprite-sheet/SKILL.md`, linked from `.claude/skills/` for Claude Code.
Edit that one file: the app and the agents both use it.

- **In this repo:** agents that read `.agents/skills/` or `.claude/skills/` pick it up on their own.
- **Everywhere on your computer:** link it into your agent's own skills folder, e.g. for Claude Code
  `ln -s "$PWD/.agents/skills/desktop-companion-sprite-sheet" ~/.claude/skills/` (Mac, Linux), or
  `mklink /J "%USERPROFILE%\.claude\skills\desktop-companion-sprite-sheet" .agents\skills\desktop-companion-sprite-sheet`
  (Windows, from the repo folder). Copy the folder instead if you prefer it frozen.
- **Claude.ai, ChatGPT, Gemini:** no install needed: **Make your own with AI** sends it as the prompt.

On Windows, git checks the `.claude/skills/` link out as a small text file unless symlinks are on
(`git config core.symlinks true`, with Developer Mode); `.agents/skills/` always works.
