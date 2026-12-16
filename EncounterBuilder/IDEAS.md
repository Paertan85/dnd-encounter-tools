# Ideas

Features that might be worth adding later, found by looking at similar tools (Kobold+ Fight Club, D&D Beyond's encounter builder and combat tracker, Improved Initiative, D&D Battle Tracker, Encounter+, the Obsidian initiative plugins, Foundry VTT modules). Not planned yet.

## Encounter Builder

- **Damage check next to the XP check.** XP doesn't show how dangerous a fight is. A line such as "Enemies deal about 45 damage a round · party HP 160" would warn about fights that can drop a player in one round. Work out the average damage from the Multiattack and attack lines that the Easy Read layout already reads. (Seen in: a 2024 combat simulator on EN World.)
- **Magic Items window.** Like ✨ Spells: the SRD 5.2 magic items with search and filters, one key away in Run battle. Same pattern as `import_spells.py`, from the Open5e `srd-2024` item data. (Seen in: 5e tools, donjon.)
- **Printable battle sheet.** One page per battle with its statblocks and notes, as a paper backup at the table. A print stylesheet for Run battle.

## Combat Tracker

- **Roll from the statblock.** Click "+5 to hit" or "2d6+3" in a statblock to roll it; with a mob table (how many of 8 goblins hit AC 16) for groups of the same monster. (Seen in: D&D Beyond.)
- **Show the order to the players.** The initiative order on the tablet or a TV, with health in words instead of numbers (Healthy / Bloodied / Down). The biggest one: the PC and the tablet would have to talk to each other, and the app only listens on `127.0.0.1` today. (Seen in: D&D Beyond Maps, Improved Initiative.)
- **End-of-battle summary.** From the Damage and Heal cells: damage dealt and taken per player, who went down, XP per player. Saved as a small text file, it could feed the session summaries. (Seen in: Foundry's Combat Stats module.)
- **Reinforcements.** Mark monsters as "arrive later" in the builder; **Add reinforcements** in the tracker puts them on the sheet mid-fight and rolls their initiative.
