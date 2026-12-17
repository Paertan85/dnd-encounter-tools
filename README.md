# D&D encounter tools

Two small Windows desktop apps for running D&D 5e (2024 rules) battles at the table.

- **Encounter Builder** (`encounter-builder.html`): browse and filter the monster library, build an encounter with several battles and see their XP against the 2024 budget. **🎲 Random battle** fills a battle with monsters that fit the budget (pick the difficulty, the kind of group, the creature type), and **⇄** swaps one monster for another with the same CR. **✎ Edit copy** on a statblock makes your own copy of a monster to change (HP, AC, attacks…), with a name of its own, and estimates its CR as you change it; the desktop app saves it with your private files (`my-monsters.json`), a browser in its own storage. **Run battle** shows the battle's statblocks side by side, with Conditions, Quick rules and Spells one key away. **Spells** has the 339 SRD 5.2 spells: search by name (or in the descriptions), or pick a class to get its spell list by level. Each spell shows its attack or save, damage dice and damage type at a glance, and the spell names in a monster's Spellcasting open the spell. **Excel tracker…** makes the combat tracker as an Excel file. **📱 QR code…** puts the encounter in a link: scan it with the tablet and it opens there.
- **Combat Tracker** (`combat-tracker.html`): initiative, HP, temp HP, damage, conditions and concentration for one battle per sheet, plus tick boxes for Legendary Resistance, Legendary actions, X/Day and Recharge abilities, for spells a monster can cast only so many times a day (the Mage's 2/Day Fireball) and for allies' death saves. **In its lair** (row menu) gives a lair monster its lair uses (an adult dragon: 4 Legendary Resistance and 4 Legendary actions instead of 3; a Ravenloft darklord in its domain the same way). Type a number in **Current** to set the HP, or -10 / +10 for damage and healing. **Statblock** shows the statblock of the enemy you click next to the sheet, so one screen is enough. It opens the encounter files that the Encounter Builder exports.

The monster library that comes with it has the 331 monsters and animals of the SRD 5.2.

## Getting started

You need Windows 10 or 11.

1. Download the zip from the latest release: https://github.com/Paertan85/dnd-encounter-tools/releases/latest and unpack it. The exe files need the rest of the folder (the pages, `EncounterBuilder\monsters.json`…): keep them together.
2. Start `Encounter Builder.exe`. Try one of the encounters in `EncounterBuilder\examples\` (**Open…** in the Encounter panel).

**Updating:** unpack the new zip over the old `dnd-encounter-tools` folder and replace the files. Your saved encounters, sheets and settings (`EncounterBuilder\_appdata`) and your `EncounterBuilder\private` folder stay as they are. (Unpacked somewhere else, the new version starts empty: copy those two folders over from the old one. The v1.0 zip had a folder named `dnd-encounter-tools-v1.0`.)

From a clone of the repo, with Python 3: `EncounterBuilder\build_exe.bat` builds `Encounter Builder.exe` and `Combat Tracker.exe` in the top folder (the first build installs its tools into `EncounterBuilder\_buildenv`). Without building: `EncounterBuilder\Encounter Builder.bat` starts the same app with your normal Python. The two `.html` pages also work in a browser on their own; drop `EncounterBuilder\monsters.json` on the Encounter Builder page once.

## On a tablet

Both tools also run as a website, with bigger buttons for fingers and a layout for a tablet held either way. Nothing to install:

- Encounter Builder: https://paertan85.github.io/dnd-encounter-tools/encounter-builder.html
- Combat Tracker: https://paertan85.github.io/dnd-encounter-tools/combat-tracker.html

Open a link in Chrome, then ⋮ → **Add to Home screen**: the tool gets its own icon and opens full screen like an app. After the first visit it also works without internet (`sw.js` keeps an offline copy). When the website changes, the tablet shows the new version the second time you open the tool.

The tablet keeps its own encounters and sheets. To move an encounter from the PC to the tablet, click **📱 QR code…** in the Encounter panel and scan the code with the tablet's camera; pick whether it opens in the Encounter Builder or the Combat Tracker. The whole encounter is in the link (after the `#`), so it is never sent to a server. Monsters in your `private` folder are not on the website, only the SRD library: tick **Also send … statblocks** and they go along in the link, and the tablet keeps them (it never replaces its own monsters or the SRD ones with them). **💾 Save…** and **📂 Open…** / **Import encounter** work too. After the website has changed, the tablet still shows the old version the first time it opens a tool; if a scanned link does nothing then, scan it again.

## Your own monsters and party

Put your own monster files (stat blocks from books you own, homebrew) in `EncounterBuilder\private\`. Git never tracks that folder, and the tools add every monster `.json` in it to the SRD library. Your own `party.json` and tracker template go there too. See [EncounterBuilder/private/README.md](EncounterBuilder/private/README.md) and [EncounterBuilder/README.md](EncounterBuilder/README.md).

## License

The code is under the [MIT License](LICENSE). The monster and spell data is not: it includes material from the System Reference Document 5.2 ("SRD 5.2") by Wizards of the Coast LLC, available at https://www.dndbeyond.com/srd. The SRD 5.2 is licensed under the Creative Commons Attribution 4.0 International License, available at https://creativecommons.org/licenses/by/4.0/legalcode.
