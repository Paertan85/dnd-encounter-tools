# Private files

Git ignores everything in this folder except this README, so files here stay on your computer.

- **Monster files:** any `.json` file in the `monsters.json` format (`{"id": {"name": ..., "sections": [...], ...}}`). The tools add these monsters to the SRD library. If a monster has the same id as an SRD one, your entry is used. Files are read in name order, and a later file wins.
- **`my-monsters.json`:** the monsters you made with **✎ Edit copy** in the Encounter Builder (desktop app). It is a normal monster file. If the `Statblocks Files` folder exists, a new one goes there instead.
- **Spell files:** a `.json` with a `"spells"` list, such as `spells-ddb.json` made by `import_spells.py --ddb` from your D&D Beyond books. The Spells window adds them to the SRD spells. `spells-ddb.raw.json` is the raw copy it was made from (ignored by the tools).
- **`party.json`:** your characters and their levels. It is used instead of the example `party.json`.
- **`CombatTracker.xlsx`:** your tracker template, with your characters in column C. It is used instead of `template/CombatTracker.xlsx`.

Other files (encounters, notes, raw copies) are ignored by the tools.

A `Statblocks Files` folder next to the repo folder works the same way. It is the safer place for a collection you care about, because deleting the clone or running `git clean -x` removes this folder too.
