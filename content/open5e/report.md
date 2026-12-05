# Open5e import: mapping report

Written by `uv run python -m tools.open5e.map` from the records `tools.open5e.fetch` took from
https://api.open5e.com/v2/; dnd-sheet names at dnd-sheet `f767edbc9f2a0b71a158cdd27803521d4ef2bafd` (`tools/open5e/dnd_names/`).
Do not edit: run the mapper again.

## Counts

| Document | Kind | Fetched | Mapped | Skipped (dnd-sheet) | Skipped (duplicate) | Unmappable | Held out |
|---|---|---:|---:|---:|---:|---:|---:|
| deepm | spell | 515 | 511 | 4 | 0 | 0 | 0 |
| toh | spell | 91 | 91 | 0 | 0 | 0 | 0 |
| a5e-ag | spell | 371 | 200 | 171 | 0 | 0 | 0 |
| spells-that-dont-suck | spell | 180 | 180 | 0 | 0 | 0 | 0 |
| open5e | spell | 2 | 0 | 2 | 0 | 0 | 0 |
| deepmx | spell | 64 | 64 | 0 | 0 | 0 | 0 |
| wz | spell | 43 | 43 | 0 | 0 | 0 | 0 |
| kp | spell | 31 | 31 | 0 | 0 | 0 | 0 |
| vom | item | 1063 | 1063 | 0 | 0 | 0 | 0 |
| toh | feat | 13 | 13 | 0 | 0 | 0 | 0 |
| tdcs | feat | 1 | 1 | 0 | 0 | 0 | 0 |
| a5e-ag | feat | 59 | 59 | 0 | 0 | 0 | 0 |
| toh | background | 19 | 19 | 0 | 0 | 0 | 0 |
| tdcs | background | 5 | 4 | 0 | 0 | 1 | 0 |
| a5e-ag | background | 21 | 21 | 0 | 0 | 0 | 0 |
| a5e-ddg | background | 4 | 4 | 0 | 0 | 0 | 0 |
| a5e-gpg | background | 2 | 2 | 0 | 0 | 0 | 0 |
| open5e | background | 2 | 1 | 0 | 1 | 0 | 0 |
| toh | species | 40 | 32 | 7 | 0 | 1 | 0 |
| open5e | species | 1 | 0 | 1 | 0 | 0 | 0 |
| a5e-ag | class | 1 | 0 | 0 | 0 | 1 | 0 |
| toh | subclass | 76 | 73 | 0 | 0 | 3 | 0 |
| tdcs | subclass | 4 | 4 | 0 | 0 | 0 | 0 |
| a5e-ag | subclass | 3 | 0 | 0 | 0 | 3 | 0 |
| open5e | subclass | 17 | 0 | 17 | 0 | 0 | 0 |
| **all** | **spell** | **1297** | **1120** | **177** | **0** | **0** | **0** |
| **all** | **item** | **1063** | **1063** | **0** | **0** | **0** | **0** |
| **all** | **feat** | **73** | **73** | **0** | **0** | **0** | **0** |
| **all** | **background** | **53** | **51** | **0** | **1** | **1** | **0** |
| **all** | **species** | **41** | **32** | **8** | **0** | **1** | **0** |
| **all** | **class** | **1** | **0** | **0** | **0** | **1** | **0** |
| **all** | **subclass** | **100** | **77** | **17** | **0** | **6** | **0** |

## Batches (81 files)

- `content/open5e/spell/`: 32
- `content/open5e/item/`: 27
- `content/open5e/feat/`: 4
- `content/open5e/background/`: 7
- `content/open5e/species/`: 2
- `content/open5e/class/`: 0
- `content/open5e/subclass/`: 9

## Skipped: dnd-sheet already has it (202)

### spell (177)

- `a5e-ag_acid-splash` Acid Splash: dnd-sheet has a spell named 'Acid Splash'; same 1d6 acid on one or two targets and the same cantrip scaling (checked by hand)
- `a5e-ag_animal-friendship` Animal Friendship: dnd-sheet has a spell named 'Animal Friendship'; the same charm of a beast and one more beast per slot level (checked by hand)
- `a5e-ag_animal-messenger` Animal Messenger: dnd-sheet has a spell named 'Animal Messenger'; same 25-word message, 50 or 25 miles a day, 48 more hours per slot (checked by hand)
- `a5e-ag_animal-shapes` Animal Shapes: dnd-sheet has a spell named 'Animal Shapes'; the same beast forms up to CR 4, hit points and reverting (checked by hand)
- `a5e-ag_antilife-shell` Antilife Shell: dnd-sheet has a spell named 'Antilife Shell'; the same barrier against all but undead and constructs, ended the same way (checked by hand)
- `a5e-ag_antimagic-field` Antimagic Field: dnd-sheet has a spell named 'Antimagic Field'; the same suppression of spells, items, summons and travel in the sphere (checked by hand)
- `a5e-ag_antipathysympathy` Antipathy/Sympathy: dnd-sheet has a spell named 'Antipathy/Sympathy'; the same Wisdom saves, fear or attraction within 60 feet, 1-minute immunity (checked by hand)
- `a5e-ag_arcane-sword` Arcane Sword: dnd-sheet has a spell named 'Mordenkainen’s Sword' (the SRD calls it 'Arcane Sword'); the same 3d10 force sword moved 20 feet a bonus action (checked by hand)
- `a5e-ag_bane` Bane: dnd-sheet has a spell named 'Bane'; the same d4 off attacks and saves for three targets, one more per slot level (checked by hand)
- `a5e-ag_beacon-of-hope` Beacon of Hope: dnd-sheet has a spell named 'Beacon of Hope'; the same advantage on Wisdom and death saves and maximum healing (checked by hand)
- `a5e-ag_bless` Bless: dnd-sheet has a spell named 'Bless'; the same d4 on attacks and saves and one more target per slot level (checked by hand)
- `a5e-ag_blight` Blight: dnd-sheet has a spell named 'Blight'; the same 8d8 necrotic, plants worst hit, undead and constructs unaffected, same scaling (checked by hand)
- `a5e-ag_blindnessdeafness` Blindness/Deafness: dnd-sheet has a spell named 'Blindness/Deafness'; the same blinding or deafening, resaves and scaling (checked by hand)
- `a5e-ag_blink` Blink: dnd-sheet has a spell named 'Blink'; the same d20 roll of 11 or higher into the Ethereal Plane (checked by hand)
- `a5e-ag_burning-hands` Burning Hands: dnd-sheet has a spell named 'Burning Hands'; the same 3d6 fire and the same scaling (checked by hand)
- `a5e-ag_charm-person` Charm Person: dnd-sheet has a spell named 'Charm Person'; the same charm with advantage in a fight and one more target per slot level (checked by hand)
- `a5e-ag_chill-touch` Chill Touch: dnd-sheet has a spell named 'Chill Touch'; the same 1d8 necrotic, no healing, undead hindered, same cantrip scaling (checked by hand)
- `a5e-ag_clairvoyance` Clairvoyance: dnd-sheet has a spell named 'Clairvoyance'; the same invisible sensor for sight or hearing (checked by hand)
- `a5e-ag_clone` Clone: dnd-sheet has a spell named 'Clone'; the same clone maturing in 120 days (checked by hand)
- `a5e-ag_cloudkill` Cloudkill: dnd-sheet has a spell named 'Cloudkill'; the same 5d8 poison fog moving 10 feet a turn, same scaling (checked by hand)
- `a5e-ag_command` Command: dnd-sheet has a spell named 'Command'; the same one-word commands and one more target per slot level (checked by hand)
- `a5e-ag_commune` Commune: dnd-sheet has a spell named 'Commune'; the same three questions and the same 25% per recast (checked by hand)
- `a5e-ag_commune-with-nature` Commune with Nature: dnd-sheet has a spell named 'Commune with Nature'; the same 3 miles (300 feet underground) and three facts (checked by hand)
- `a5e-ag_cone-of-cold` Cone of Cold: dnd-sheet has a spell named 'Cone of Cold'; the same 8d8 cold and scaling, frozen statues alike (checked by hand)
- `a5e-ag_contingency` Contingency: dnd-sheet has a spell named 'Contingency'; the same stored spell of 5th level or lower and trigger (checked by hand)
- `a5e-ag_continual-flame` Continual Flame: dnd-sheet has a spell named 'Continual Flame'; the same heatless flame that cannot be put out (checked by hand)
- `a5e-ag_control-weather` Control Weather: dnd-sheet has a spell named 'Control Weather'; the same weather stages and timing (checked by hand)
- `a5e-ag_create-or-destroy-water` Create or Destroy Water: dnd-sheet has a spell named 'Create or Destroy Water'; the same 10 gallons, rain or fog and scaling; A5E's Supply is bookkeeping (checked by hand)
- `a5e-ag_creation` Creation: dnd-sheet has a spell named 'Creation'; the same object, durations by material and scaling (checked by hand)
- `a5e-ag_cure-wounds` Cure Wounds: dnd-sheet has a spell named 'Cure Wounds'; the same 1d8 + modifier healing and scaling (checked by hand)
- `a5e-ag_dancing-lights` Dancing Lights: dnd-sheet has a spell named 'Dancing Lights'; the same four lights moved 60 feet a bonus action (checked by hand)
- `a5e-ag_darkness` Darkness: dnd-sheet has a spell named 'Darkness'; the same magical darkness and its dispelling of low-level light (checked by hand)
- `a5e-ag_daylight` Daylight: dnd-sheet has a spell named 'Daylight'; the same 60-foot light dispelling darkness of 3rd level or lower (checked by hand)
- `a5e-ag_death-ward` Death Ward: dnd-sheet has a spell named 'Death Ward'; the same drop to 1 hit point or negated instant death (checked by hand)
- `a5e-ag_demiplane` Demiplane: dnd-sheet has a spell named 'Demiplane'; the same door to a 30-foot room (checked by hand)
- `a5e-ag_dimension-door` Dimension Door: dnd-sheet has a spell named 'Dimension Door'; the same 500 feet, one passenger and 4d6 force on a failure (checked by hand)
- `a5e-ag_disintegrate` Disintegrate: dnd-sheet has a spell named 'Disintegrate'; the same 10d6 + 40 force, dust and scaling (checked by hand)
- `a5e-ag_dispel-magic` Dispel Magic: dnd-sheet has a spell named 'Dispel Magic'; the same automatic end up to 3rd level, checks above and scaling (checked by hand)
- `a5e-ag_divination` Divination: dnd-sheet has a spell named 'Divination'; the same single question about the next 7 days and the same 25% per recast (checked by hand)
- `a5e-ag_divine-favor` Divine Favor: dnd-sheet has a spell named 'Divine Favor'; the same extra 1d4 radiant on weapon attacks (checked by hand)
- `a5e-ag_divine-word` Divine Word: dnd-sheet has a spell named 'Divine Word'; the same hit point thresholds and banishing of outsiders (checked by hand)
- `a5e-ag_dominate-beast` Dominate Beast: dnd-sheet has a spell named 'Dominate Beast'; the same charm, commands and durations by slot level (checked by hand)
- `a5e-ag_dominate-monster` Dominate Monster: dnd-sheet has a spell named 'Dominate Monster'; the same charm, commands, direct control and resave on damage; 8 hours as at 9th (checked by hand)
- `a5e-ag_dominate-person` Dominate Person: dnd-sheet has a spell named 'Dominate Person'; the same charm, commands and durations by slot level (checked by hand)
- `a5e-ag_druidcraft` Druidcraft: dnd-sheet has a spell named 'Druidcraft'; the same four small nature effects (checked by hand)
- `a5e-ag_earthquake` Earthquake: dnd-sheet has a spell named 'Earthquake'; the same tremor, fissures and 50 damage to structures (checked by hand)
- `a5e-ag_enthrall` Enthrall: dnd-sheet has a spell named 'Enthrall'; the same disadvantage on Perception for others (checked by hand)
- `a5e-ag_etherealness` Etherealness: dnd-sheet has a spell named 'Etherealness'; the same ethereal step and three more creatures per slot level (checked by hand)
- `a5e-ag_eyebite` Eyebite: dnd-sheet has a spell named 'Eyebite'; the same asleep, panicked or sickened effects each turn (checked by hand)
- `a5e-ag_fabricate` Fabricate: dnd-sheet has a spell named 'Fabricate'; the same object sizes and craft limits (checked by hand)
- `a5e-ag_faerie-fire` Faerie Fire: dnd-sheet has a spell named 'Faerie Fire'; the same outline, dim light and advantage (checked by hand)
- `a5e-ag_false-life` False Life: dnd-sheet has a spell named 'False Life'; the same 1d4 + 4 temporary hit points and 5 more per slot level (checked by hand)
- `a5e-ag_fear` Fear: dnd-sheet has a spell named 'Fear'; the same fear, dropped items, dashing away and resave out of sight (checked by hand)
- `a5e-ag_fire-bolt` Fire Bolt: dnd-sheet has a spell named 'Fire Bolt'; the same 1d10 fire and cantrip scaling (checked by hand)
- `a5e-ag_flame-blade` Flame Blade: dnd-sheet has a spell named 'Flame Blade'; the same 3d6 fire blade and 1d6 per two slot levels (checked by hand)
- `a5e-ag_flame-strike` Flame Strike: dnd-sheet has a spell named 'Flame Strike'; the same 4d6 fire and 4d6 radiant and scaling (checked by hand)
- `a5e-ag_flaming-sphere` Flaming Sphere: dnd-sheet has a spell named 'Flaming Sphere'; the same 2d6 fire sphere moved 30 feet and scaling (checked by hand)
- `a5e-ag_fly` Fly: dnd-sheet has a spell named 'Fly'; the same 60-foot fly speed and one more target per slot level (checked by hand)
- `a5e-ag_fog-cloud` Fog Cloud: dnd-sheet has a spell named 'Fog Cloud'; the same fog growing 20 feet per slot level (checked by hand)
- `a5e-ag_forbiddance` Forbiddance: dnd-sheet has a spell named 'Forbiddance'; the same ward against travel, 5d10 damage, password and 30 days (checked by hand)
- `a5e-ag_foresight` Foresight: dnd-sheet has a spell named 'Foresight'; the same no surprise, advantage and disadvantage to be hit (checked by hand)
- `a5e-ag_gate` Gate: dnd-sheet has a spell named 'Gate'; the same portal and calling by true name; a portal up to 25 feet across, not 20 (checked by hand)
- `a5e-ag_glibness` Glibness: dnd-sheet has a spell named 'Glibness'; the same 15 on Charisma checks and protection from lie detection (checked by hand)
- `a5e-ag_globe-of-invulnerability` Globe of Invulnerability: dnd-sheet has a spell named 'Globe of Invulnerability'; the same barrier against 5th-level spells and the same scaling (checked by hand)
- `a5e-ag_grease` Grease: dnd-sheet has a spell named 'Grease'; the same slick difficult terrain and Dexterity saves (checked by hand)
- `a5e-ag_greater-invisibility` Greater Invisibility: dnd-sheet has a spell named 'Greater Invisibility'; the same invisibility that does not end on attacks (checked by hand)
- `a5e-ag_greater-restoration` Greater Restoration: dnd-sheet has a spell named 'Greater Restoration'; the same cures; fatigue and strife stand for exhaustion (a minor edit) (checked by hand)
- `a5e-ag_guardian-of-faith` Guardian of Faith: dnd-sheet has a spell named 'Guardian of Faith'; the same guardian dealing 20 radiant up to 60 in all (checked by hand)
- `a5e-ag_guards-and-wards` Guards and Wards: dnd-sheet has a spell named 'Guards and Wards'; the same corridor, door and stair wards and extra effects (checked by hand)
- `a5e-ag_guidance` Guidance: dnd-sheet has a spell named 'Guidance'; an expertise die for dnd-sheet's d4 on one check (a minor edit) (checked by hand)
- `a5e-ag_guiding-bolt` Guiding Bolt: dnd-sheet has a spell named 'Guiding Bolt'; the same 4d6 radiant, advantage on the next attack, scaling (checked by hand)
- `a5e-ag_gust-of-wind` Gust of Wind: dnd-sheet has a spell named 'Gust of Wind'; the same 15-foot push, doubled cost to approach and bonus-action turn (checked by hand)
- `a5e-ag_hallow` Hallow: dnd-sheet has a spell named 'Hallow'; the same barred creature types and the same list of extra effects (checked by hand)
- `a5e-ag_heal` Heal: dnd-sheet has a spell named 'Heal'; the same 70 hit points, cures and 10 more per slot level (checked by hand)
- `a5e-ag_healing-word` Healing Word: dnd-sheet has a spell named 'Healing Word'; the same 1d4 + modifier healing and scaling (checked by hand)
- `a5e-ag_heat-metal` Heat Metal: dnd-sheet has a spell named 'Heat Metal'; the same 2d8 fire each bonus action, dropping or disadvantage, scaling (checked by hand)
- `a5e-ag_heroism` Heroism: dnd-sheet has a spell named 'Heroism'; the same fearlessness, temporary hit points each turn and one more target per slot (checked by hand)
- `a5e-ag_hold-person` Hold Person: dnd-sheet has a spell named 'Hold Person'; the same paralysis, resave each turn and one more target per slot level (checked by hand)
- `a5e-ag_holy-aura` Holy Aura: dnd-sheet has a spell named 'Holy Aura'; the same light, advantage on saves, disadvantage to hit and blinding of fiends and undead (checked by hand)
- `a5e-ag_hypnotic-pattern` Hypnotic Pattern: dnd-sheet has a spell named 'Hypnotic Pattern'; the same charm, incapacitation and ending on damage or a shake (checked by hand)
- `a5e-ag_ice-storm` Ice Storm: dnd-sheet has a spell named 'Ice Storm'; the same 2d8 bludgeoning and 4d6 cold and scaling (checked by hand)
- `a5e-ag_identify` Identify: dnd-sheet has a spell named 'Identify'; the same properties, attunement, charges and spells learned (checked by hand)
- `a5e-ag_imprisonment` Imprisonment: dnd-sheet has a spell named 'Imprisonment'; the same five prisons, components and ending conditions (checked by hand)
- `a5e-ag_inflict-wounds` Inflict Wounds: dnd-sheet has a spell named 'Inflict Wounds'; the same melee spell attack for 3d10 necrotic and scaling (checked by hand)
- `a5e-ag_insect-plague` Insect Plague: dnd-sheet has a spell named 'Insect Plague'; the same 4d10 piercing swarm and scaling (checked by hand)
- `a5e-ag_instant-summons` Instant Summons: dnd-sheet has a spell named 'Drawmij’s Instant Summons' (the SRD calls it 'Instant Summons'); the same bond, summoning and knowing who holds the item (checked by hand)
- `a5e-ag_invisibility` Invisibility: dnd-sheet has a spell named 'Invisibility'; the same invisibility ending on attacks or spells and scaling (checked by hand)
- `a5e-ag_lesser-restoration` Lesser Restoration: dnd-sheet has a spell named 'Lesser Restoration'; the same cure of one disease or condition (checked by hand)
- `a5e-ag_light` Light: dnd-sheet has a spell named 'Light'; the same 20-foot bright and 20-foot dim light (checked by hand)
- `a5e-ag_lightning-bolt` Lightning Bolt: dnd-sheet has a spell named 'Lightning Bolt'; the same 8d6 lightning line and scaling (checked by hand)
- `a5e-ag_locate-animals-or-plants` Locate Animals or Plants: dnd-sheet has a spell named 'Locate Animals or Plants'; the same 5-mile search (its range is dnd-sheet's distance) (checked by hand)
- `a5e-ag_locate-creature` Locate Creature: dnd-sheet has a spell named 'Locate Creature'; the same 1,000-foot search and running-water limit (checked by hand)
- `a5e-ag_locate-object` Locate Object: dnd-sheet has a spell named 'Locate Object'; the same 1,000-foot search and lead limit (checked by hand)
- `a5e-ag_longstrider` Longstrider: dnd-sheet has a spell named 'Longstrider'; the same 10 feet of speed and one more target per slot level (checked by hand)
- `a5e-ag_mage-hand` Mage Hand: dnd-sheet has a spell named 'Mage Hand'; the same hand within 30 feet carrying 10 pounds (checked by hand)
- `a5e-ag_magic-missile` Magic Missile: dnd-sheet has a spell named 'Magic Missile'; the same three 1d4 + 1 force darts and one more per slot level (checked by hand)
- `a5e-ag_magic-mouth` Magic Mouth: dnd-sheet has a spell named 'Magic Mouth'; the same 25-word message on a trigger within 30 feet (checked by hand)
- `a5e-ag_magic-weapon` Magic Weapon: dnd-sheet has a spell named 'Magic Weapon'; the same +1, +2 at 4th and +3 at 6th level (checked by hand)
- `a5e-ag_magnificent-mansion` Magnificent Mansion: dnd-sheet has a spell named 'Mordenkainen’s Magnificent Mansion' (the SRD calls it 'Magnificent Mansion'); the same 50-cube mansion with servants; A5E's food counts Supply (checked by hand)
- `a5e-ag_major-image` Major Image: dnd-sheet has a spell named 'Major Image'; the same illusion and the same until-dispelled 6th-level casting (checked by hand)
- `a5e-ag_mass-cure-wounds` Mass Cure Wounds: dnd-sheet has a spell named 'Mass Cure Wounds'; the same 3d8 + modifier healing and scaling (checked by hand)
- `a5e-ag_mass-healing-word` Mass Healing Word: dnd-sheet has a spell named 'Mass Healing Word'; the same 1d4 + modifier healing and scaling (checked by hand)
- `a5e-ag_mass-suggestion` Mass Suggestion: dnd-sheet has a spell named 'Mass Suggestion'; the same suggestion and the same durations by slot level (checked by hand)
- `a5e-ag_mending` Mending: dnd-sheet has a spell named 'Mending'; the same mending; A5E adds only an expertise die on upkeep checks (checked by hand)
- `a5e-ag_message` Message: dnd-sheet has a spell named 'Message'; the same whispered message and what blocks it (checked by hand)
- `a5e-ag_mind-blank` Mind Blank: dnd-sheet has a spell named 'Mind Blank'; the same immunities against the mind and divination (checked by hand)
- `a5e-ag_minor-illusion` Minor Illusion: dnd-sheet has a spell named 'Minor Illusion'; the same sound or image (checked by hand)
- `a5e-ag_mirage-arcane` Mirage Arcane: dnd-sheet has a spell named 'Mirage Arcane'; the same tangible terrain illusion (checked by hand)
- `a5e-ag_misty-step` Misty Step: dnd-sheet has a spell named 'Misty Step'; the same 30-foot teleport (checked by hand)
- `a5e-ag_modify-memory` Modify Memory: dnd-sheet has a spell named 'Modify Memory'; the same memory changes and scaling; A5E adds only a Persuasion note (checked by hand)
- `a5e-ag_moonbeam` Moonbeam: dnd-sheet has a spell named 'Moonbeam'; the same 2d10 radiant beam, shapechangers and scaling (checked by hand)
- `a5e-ag_move-earth` Move Earth: dnd-sheet has a spell named 'Move Earth'; the same reshaping of earth every 10 minutes (checked by hand)
- `a5e-ag_nondetection` Nondetection: dnd-sheet has a spell named 'Nondetection'; the same hiding from divination (checked by hand)
- `a5e-ag_passwall` Passwall: dnd-sheet has a spell named 'Passwall'; the same 5 by 8 by 20-foot passage (checked by hand)
- `a5e-ag_phantom-steed` Phantom Steed: dnd-sheet has a spell named 'Phantom Steed'; the same steed with 100-foot speed (checked by hand)
- `a5e-ag_planar-ally` Planar Ally: dnd-sheet has a spell named 'Planar Ally'; the same bargaining and payment per minute, hour or day (checked by hand)
- `a5e-ag_planar-binding` Planar Binding: dnd-sheet has a spell named 'Planar Binding'; the same binding and the same durations by slot (checked by hand)
- `a5e-ag_polymorph` Polymorph: dnd-sheet has a spell named 'Polymorph'; the same beast form by CR or level (checked by hand)
- `a5e-ag_prayer-of-healing` Prayer of Healing: dnd-sheet has a spell named 'Prayer of Healing'; the same 2d8 + modifier healing and scaling (checked by hand)
- `a5e-ag_prismatic-wall` Prismatic Wall: dnd-sheet has a spell named 'Prismatic Wall'; the same seven layers, damage and ways to destroy them (checked by hand)
- `a5e-ag_private-sanctum` Private Sanctum: dnd-sheet has a spell named 'Mordenkainen’s Private Sanctum' (the SRD calls it 'Private Sanctum'); the same protections and 100 feet more per slot level (checked by hand)
- `a5e-ag_produce-flame` Produce Flame: dnd-sheet has a spell named 'Produce Flame'; the same light and 1d8 fire throw, same cantrip scaling (checked by hand)
- `a5e-ag_programmed-illusion` Programmed Illusion: dnd-sheet has a spell named 'Programmed Illusion'; the same triggered 5-minute performance and 10-minute rest (checked by hand)
- `a5e-ag_project-image` Project Image: dnd-sheet has a spell named 'Project Image'; the same illusory double and senses (A5E's record lacks the range) (checked by hand)
- `a5e-ag_protection-from-evil-and-good` Protection from Evil and Good: dnd-sheet has a spell named 'Protection from Evil and Good'; the same protection against six creature types (checked by hand)
- `a5e-ag_protection-from-poison` Protection from Poison: dnd-sheet has a spell named 'Protection from Poison'; the same cure of one poison, advantage and resistance (checked by hand)
- `a5e-ag_ray-of-frost` Ray of Frost: dnd-sheet has a spell named 'Ray of Frost'; the same 1d8 cold and 10 feet off speed, same cantrip scaling (checked by hand)
- `a5e-ag_regenerate` Regenerate: dnd-sheet has a spell named 'Regenerate'; the same 4d8 + 15 and a hit point each turn, limbs regrown (checked by hand)
- `a5e-ag_reincarnate` Reincarnate: dnd-sheet has a spell named 'Reincarnate'; the same new body and the same rules (checked by hand)
- `a5e-ag_resistance` Resistance: dnd-sheet has a spell named 'Resistance'; an expertise die for dnd-sheet's d4 on one save (a minor edit) (checked by hand)
- `a5e-ag_resurrection` Resurrection: dnd-sheet has a spell named 'Resurrection'; the same return, -4 penalty and toll for a long-dead creature (checked by hand)
- `a5e-ag_revivify` Revivify: dnd-sheet has a spell named 'Revivify'; the same return with 1 hit point (checked by hand)
- `a5e-ag_rope-trick` Rope Trick: dnd-sheet has a spell named 'Rope Trick'; the same extradimensional space for eight (checked by hand)
- `a5e-ag_sacred-flame` Sacred Flame: dnd-sheet has a spell named 'Sacred Flame'; the same 1d8 radiant ignoring cover and cantrip scaling (checked by hand)
- `a5e-ag_sanctuary` Sanctuary: dnd-sheet has a spell named 'Sanctuary'; the same Wisdom save to attack the warded creature (checked by hand)
- `a5e-ag_scorching-ray` Scorching Ray: dnd-sheet has a spell named 'Scorching Ray'; the same three 2d6 fire rays and one more per slot level (checked by hand)
- `a5e-ag_scrying` Scrying: dnd-sheet has a spell named 'Scrying'; the same save modifiers and sensor (checked by hand)
- `a5e-ag_secret-chest` Secret Chest: dnd-sheet has a spell named 'Leomund’s Secret Chest' (the SRD calls it 'Secret Chest'); the same ethereal chest and 5% a day after 60 days (checked by hand)
- `a5e-ag_see-invisibility` See Invisibility: dnd-sheet has a spell named 'See Invisibility'; the same sight of the invisible and the Ethereal Plane (checked by hand)
- `a5e-ag_seeming` Seeming: dnd-sheet has a spell named 'Seeming'; the same disguise of many creatures (checked by hand)
- `a5e-ag_sending` Sending: dnd-sheet has a spell named 'Sending'; the same 25 words anywhere and 5% across planes (checked by hand)
- `a5e-ag_sequester` Sequester: dnd-sheet has a spell named 'Sequester'; the same hiding and suspended animation (checked by hand)
- `a5e-ag_shapechange` Shapechange: dnd-sheet has a spell named 'Shapechange'; the same forms by CR, proficiencies and reverting (checked by hand)
- `a5e-ag_shatter` Shatter: dnd-sheet has a spell named 'Shatter'; the same 3d8 thunder and scaling (checked by hand)
- `a5e-ag_shield` Shield: dnd-sheet has a spell named 'Shield'; the same +5 AC and magic missile protection (checked by hand)
- `a5e-ag_shillelagh` Shillelagh: dnd-sheet has a spell named 'Shillelagh'; the same d8 magic weapon using your spellcasting ability (checked by hand)
- `a5e-ag_shocking-grasp` Shocking Grasp: dnd-sheet has a spell named 'Shocking Grasp'; the same 1d8 lightning, no reactions, advantage against metal (checked by hand)
- `a5e-ag_silence` Silence: dnd-sheet has a spell named 'Silence'; the same silence, deafness and thunder immunity (checked by hand)
- `a5e-ag_silent-image` Silent Image: dnd-sheet has a spell named 'Silent Image'; the same purely visual illusion (checked by hand)
- `a5e-ag_spare-the-dying` Spare the Dying: dnd-sheet has a spell named 'Spare the Dying'; the same stabilizing (checked by hand)
- `a5e-ag_speak-with-animals` Speak with Animals: dnd-sheet has a spell named 'Speak with Animals'; the same speech with beasts (checked by hand)
- `a5e-ag_speak-with-plants` Speak with Plants: dnd-sheet has a spell named 'Speak with Plants'; the same plant speech and terrain change (checked by hand)
- `a5e-ag_spiritual-weapon` Spiritual Weapon: dnd-sheet has a spell named 'Spiritual Weapon'; the same 1d8 + modifier force weapon and 1d8 per two slot levels (checked by hand)
- `a5e-ag_storm-of-vengeance` Storm of Vengeance: dnd-sheet has a spell named 'Storm of Vengeance'; the same storm rounds and damage (checked by hand)
- `a5e-ag_thaumaturgy` Thaumaturgy: dnd-sheet has a spell named 'Thaumaturgy'; the same minor wonders (checked by hand)
- `a5e-ag_thunderwave` Thunderwave: dnd-sheet has a spell named 'Thunderwave'; the same 2d8 thunder and 10-foot push and scaling (checked by hand)
- `a5e-ag_time-stop` Time Stop: dnd-sheet has a spell named 'Time Stop'; the same 1d4 + 1 turns and the same end conditions (checked by hand)
- `a5e-ag_tongues` Tongues: dnd-sheet has a spell named 'Tongues'; the same understanding and being understood (checked by hand)
- `a5e-ag_true-polymorph` True Polymorph: dnd-sheet has a spell named 'True Polymorph'; the same three transformations and permanence (checked by hand)
- `a5e-ag_true-seeing` True Seeing: dnd-sheet has a spell named 'True Seeing'; the same 120-foot truesight and secret doors (checked by hand)
- `a5e-ag_true-strike` True Strike: dnd-sheet has a spell named 'True Strike'; the same advantage on your first attack against the target (checked by hand)
- `a5e-ag_vampiric-touch` Vampiric Touch: dnd-sheet has a spell named 'Vampiric Touch'; the same 3d6 necrotic healing you by half, scaling (checked by hand)
- `a5e-ag_wall-of-fire` Wall of Fire: dnd-sheet has a spell named 'Wall of Fire'; the same 5d8 fire wall and scaling (checked by hand)
- `a5e-ag_wall-of-ice` Wall of Ice: dnd-sheet has a spell named 'Wall of Ice'; the same 10d6 and 5d6 cold and scaling (checked by hand)
- `a5e-ag_wall-of-stone` Wall of Stone: dnd-sheet has a spell named 'Wall of Stone'; the same panels, hit points and permanence (checked by hand)
- `a5e-ag_wall-of-thorns` Wall of Thorns: dnd-sheet has a spell named 'Wall of Thorns'; the same 7d8 piercing and slashing and scaling (checked by hand)
- `a5e-ag_water-breathing` Water Breathing: dnd-sheet has a spell named 'Water Breathing'; the same water breathing for 24 hours (checked by hand)
- `a5e-ag_weird` Weird: dnd-sheet has a spell named 'Weird'; the same fear and 4d10 psychic each turn (checked by hand)
- `a5e-ag_wind-walk` Wind Walk: dnd-sheet has a spell named 'Wind Walk'; the same cloud form at 300 feet and the same reverting (checked by hand)
- `a5e-ag_wish` Wish: dnd-sheet has a spell named 'Wish'; the same uses and the same stress (checked by hand)
- `a5e-ag_word-of-recall` Word of Recall: dnd-sheet has a spell named 'Word of Recall'; the same teleport to your sanctuary (checked by hand)
- `deepm_catapult` Catapult: dnd-sheet has a spell named 'Catapult'
- `deepm_frostbite` Frostbite: dnd-sheet has a spell named 'Frostbite'
- `deepm_power-word-pain` Power Word Pain: dnd-sheet has a spell named 'Power Word Pain'
- `deepm_thunderclap` Thunderclap: dnd-sheet has a spell named 'Thunderclap'
- `open5e_eye-bite` Eye bite: dnd-sheet has a spell named 'Eyebite'
- `open5e_ray-of-sickness` Ray of Sickness: dnd-sheet has a spell named 'Ray of Sickness'

### species (8)

- `open5e_stoor-halfling` Stoor Halfling: the PHB's Stout Halfling, which dnd-sheet has
- `toh_bhain-kwai` Bhain Kwai: a subspecies of `toh_minotaur`: dnd-sheet offers that people as its species «Minotaur»
- `toh_boghaid` Boghaid: a subspecies of `toh_minotaur`: dnd-sheet offers that people as its species «Minotaur»
- `toh_delver` Delver: a subspecies of `toh_drow`: dnd-sheet offers that people as its species «Dark Elf (Drow)»
- `toh_drow` Drow: dnd-sheet offers this people as its species «Dark Elf (Drow)»
- `toh_fever-bit` Fever-Bit: a subspecies of `toh_drow`: dnd-sheet offers that people as its species «Dark Elf (Drow)»
- `toh_minotaur` Minotaur: dnd-sheet offers this people as its species «Minotaur»
- `toh_purified` Purified: a subspecies of `toh_drow`: dnd-sheet offers that people as its species «Dark Elf (Drow)»

### subclass (17)

- `open5e_abjurationist` Abjurationist: an Open5e Original re-creating a subclass dnd-sheet has («Defend Allies and Disable Enemy Magic. Compare to the core book’s Abjurer.»)
- `open5e_arcane-warrior` Arcane Warrior: an Open5e Original re-creating a subclass dnd-sheet has («Compare to the core book's Eldritch Knight»)
- `open5e_circle-of-the-many` Circle of the Many: an Open5e Original re-creating a subclass dnd-sheet has («Compare to core book’s Circle of the Moon»)
- `open5e_college-of-skalds` College of Skalds: an Open5e Original re-creating a subclass dnd-sheet has («Compare to the core book's College of Valor»)
- `open5e_demise-domain` Demise Domain: an Open5e Original re-creating a subclass dnd-sheet has («Compare to the core book’s Death Domain»)
- `open5e_eldritch-trickster` Eldritch Trickster: an Open5e Original re-creating a subclass dnd-sheet has («Compare to the core book's Arcane Trickster»)
- `open5e_mischief-domain` Mischief Domain: an Open5e Original re-creating a subclass dnd-sheet has («Compare to the core book's Trickery Domain»)
- `open5e_oathless-betrayer` Oathless Betrayer: an Open5e Original re-creating a subclass dnd-sheet has («Compare to the core book's Oathbreaker»)
- `open5e_school-of-abjuring-and-warding` School of Abjuring and Warding: an Open5e Original re-creating a subclass dnd-sheet has («Compare to the core book’s school of Abjuration»)
- `open5e_school-of-divining-and-soothsaying` School of Divining and Soothsaying: an Open5e Original re-creating a subclass dnd-sheet has («Compare to the core book's School of Divination»)
- `open5e_school-of-illusions-and-phantasms` School of Illusions and Phantasms: an Open5e Original re-creating a subclass dnd-sheet has («Compare to the core book's School of Illusion»)
- `open5e_school-of-necrotic-arts` School of Necrotic Arts: an Open5e Original re-creating a subclass dnd-sheet has («Compare to the core book’s school of Necromancy»)
- `open5e_storm-domain` Storm Domain: an Open5e Original re-creating a subclass dnd-sheet has («Compare to the core book's Tempest Domain»)
- `open5e_the-ancient-fey-court` The Ancient Fey Court: an Open5e Original re-creating a subclass dnd-sheet has («Compare to core book’s Pact of the Archfey»)
- `open5e_the-great-elder-thing` The Great Elder Thing: an Open5e Original re-creating a subclass dnd-sheet has («Compare to core book’s Pact of the Great Old One»)
- `open5e_way-of-shadowdancing` Way of Shadowdancing: an Open5e Original re-creating a subclass dnd-sheet has («Compare to the core book's Way of Shadow»)
- `open5e_wyrd-magic` Wyrd Magic: an Open5e Original re-creating a subclass dnd-sheet has («Compare to the core book's Wild Magic»)

## Skipped: the same name in another taken document (1)

### background (1)

- `open5e_scoundrel` Scoundrel: a reprint of `toh_scoundrel` (toh), kept there: texts 85% alike, feature Urban Explorer

## Unmappable (9)

### background (1)

- `tdcs_fate-touched` Fate-Touched: no benefits

### species (1)

- `toh_shade` Shade: no traits in Open5e's data

### class (1)

- `a5e_marshal` Marshal: class mechanics not read without guessing: saving throws: Constitution, Wisdom in its data, Wisdom, Charisma in its text; multiclass requirements: not in Open5e's data; starting equipment: prose packages only

### subclass (6)

- `a5e_gambling-general` Gambling General: its class `a5e_marshal` is not imported: class mechanics not read without guessing: saving throws: Constitution, Wisdom in its data, Wisdom, Charisma in its text; multiclass requirements: not in Open5e's data; starting equipment: prose packages only
- `a5e_swift-strategist` Swift Strategist: its class `a5e_marshal` is not imported: class mechanics not read without guessing: saving throws: Constitution, Wisdom in its data, Wisdom, Charisma in its text; multiclass requirements: not in Open5e's data; starting equipment: prose packages only
- `a5e_talented-tactician` Talented Tactician: its class `a5e_marshal` is not imported: class mechanics not read without guessing: saving throws: Constitution, Wisdom in its data, Wisdom, Charisma in its text; multiclass requirements: not in Open5e's data; starting equipment: prose packages only
- `toh_animal-lords` Animal Lords: a spell table of 5 columns: Spell Level | Animal Lord Spells | Air Spells | Earth Spells | Water Spells
- `toh_hunt-domain` Hunt Domain: spells neither dnd-sheet nor wave 1 has: bloodbound
- `toh_path-of-hellfire` Path of Hellfire: no features in Open5e's data

## Held out until the owner decides (0)

None.

## Imported although the name is shared (each keeps its own name) (168)

### spell (153)

- `a5e-ag_acid-arrow` Acid Arrow (A5E): dnd-sheet has a spell named 'Melf’s Acid Arrow' (the SRD calls it 'Acid Arrow'), but A5E's rules differ, imported as «Acid Arrow (A5E)»: only the range differs (A5E 120 feet, dnd-sheet 90 feet): same attack, 4d4 acid and 2d4 a round later, half on a miss, same scaling (checked by hand)
- `a5e-ag_aid` Aid (A5E): dnd-sheet has a spell named 'Aid', but A5E's rules differ, imported as «Aid (A5E)»: only the range differs (A5E 60 feet, dnd-sheet 30 feet): same 5 more hit points (maximum and current) per target, same scaling (checked by hand)
- `a5e-ag_alarm` Alarm (A5E): dnd-sheet has a spell named 'Alarm', but A5E's rules differ, imported as «Alarm (A5E)»: higher slots add alarms or options (600-foot range, 24 hours, louder or planar alarm) (checked by hand)
- `a5e-ag_alter-self` Alter Self (A5E): dnd-sheet has a spell named 'Alter Self', but A5E's rules differ, imported as «Alter Self (A5E)»: a 5th-level slot adds forms (stronger natural weapons, undead mask, wings) (checked by hand)
- `a5e-ag_animate-dead` Animate Dead (A5E): dnd-sheet has a spell named 'Animate Dead', but A5E's rules differ, imported as «Animate Dead (A5E)»: only the range differs (A5E touch, dnd-sheet 10 feet): same skeleton or zombie, 24-hour control, 4 reasserted, 2 more per slot (checked by hand)
- `a5e-ag_animate-objects` Animate Objects (A5E): dnd-sheet has a spell named 'Animate Objects', but A5E's rules differ, imported as «Animate Objects (A5E)»: up to 6 objects (sizes count 2/3/6), no size table, swarms of 4 or more (checked by hand)
- `a5e-ag_arcane-eye` Arcane Eye (A5E): dnd-sheet has a spell named 'Arcane Eye', but A5E's rules differ, imported as «Arcane Eye (A5E)»: only the range differs (A5E 60 feet, dnd-sheet 30 feet): the same invisible eye with darkvision 30 feet, moved 30 feet an action (checked by hand)
- `a5e-ag_arcane-hand` Arcane Hand (A5E): dnd-sheet has a spell named 'Bigby’s Hand' (the SRD calls it 'Arcane Hand'), but A5E's rules differ, imported as «Arcane Hand (A5E)»: shove and grab are saves against a maneuver DC 18, not contests; the stop gives 3/4 cover (checked by hand)
- `a5e-ag_arcane-lock` Arcane Lock (A5E): dnd-sheet has a spell named 'Arcane Lock', but A5E's rules differ, imported as «Arcane Lock (A5E)»: the lock's DC rises by 2 per slot level and is at least 20; dnd-sheet's has no scaling (checked by hand)
- `a5e-ag_arcanists-magic-aura` Arcanist's Magic Aura (A5E): dnd-sheet has a spell named 'Nystul’s Magic Aura' (the SRD calls it 'Arcanist's Magic Aura'), but A5E's rules differ, imported as «Arcanist's Magic Aura (A5E)»: cast with a 6th-level slot it lasts until dispelled at once (checked by hand)
- `a5e-ag_astral-projection` Astral Projection (A5E): dnd-sheet has a spell named 'Astral Projection', but A5E's rules differ, imported as «Astral Projection (A5E)»: only the range differs (A5E touch, dnd-sheet 10 feet): the same astral travel, tether and ending rules (checked by hand)
- `a5e-ag_augury` Augury (A5E): dnd-sheet has a spell named 'Augury', but A5E's rules differ, imported as «Augury (A5E)»: no ritual in A5E's record (dnd-sheet's is a ritual); the omens and the 25% per recast match (checked by hand)
- `a5e-ag_awaken` Awaken (A5E): dnd-sheet has a spell named 'Awaken', but A5E's rules differ, imported as «Awaken (A5E)»: one more target per slot level above 5th (checked by hand)
- `a5e-ag_banishment` Banishment (A5E): dnd-sheet has a spell named 'Banishment', but A5E's rules differ, imported as «Banishment (A5E)»: lasts 1d4+2 rounds with a save each turn at a growing penalty; a slot adds a round, not a target (checked by hand)
- `a5e-ag_barkskin` Barkskin (A5E): dnd-sheet has a spell named 'Barkskin', but A5E's rules differ, imported as «Barkskin (A5E)»: no concentration, and the AC grows by 1 for every two slot levels above 2nd (checked by hand)
- `a5e-ag_bestow-curse` Bestow Curse (A5E): dnd-sheet has a spell named 'Bestow Curse', but A5E's rules differ, imported as «Bestow Curse (A5E)»: no until-dispelled curse at 9th level; remove curse must use a slot as high as the curse (checked by hand)
- `a5e-ag_black-tentacles` Black Tentacles (A5E): dnd-sheet has a spell named 'Evard’s Black Tentacles' (the SRD calls it 'Black Tentacles'), but A5E's rules differ, imported as «Black Tentacles (A5E)»: the damage grows by 1d6 every two slot levels above 4th; range 60 feet, not 90 (checked by hand)
- `a5e-ag_blade-barrier` Blade Barrier (A5E): dnd-sheet has a spell named 'Blade Barrier', but A5E's rules differ, imported as «Blade Barrier (A5E)»: the damage grows by 1d10 per slot level above 6th; range 120 feet, not 90 (checked by hand)
- `a5e-ag_blur` Blur (A5E): dnd-sheet has a spell named 'Blur', but A5E's rules differ, imported as «Blur (A5E)»: higher slots blur one more willing creature each, within 30 feet (checked by hand)
- `a5e-ag_call-lightning` Call Lightning (A5E): dnd-sheet has a spell named 'Call Lightning', but A5E's rules differ, imported as «Call Lightning (A5E)»: only the range differs (A5E 100 feet, dnd-sheet 120 feet): the same storm cloud, 3d10 bolts, storm bonus and scaling (checked by hand)
- `a5e-ag_calm-emotions` Calm Emotions (A5E): dnd-sheet has a spell named 'Calm Emotions', but A5E's rules differ, imported as «Calm Emotions (A5E)»: the area grows by 10 feet per slot level above 2nd (checked by hand)
- `a5e-ag_ceremony` Ceremony (A5E): dnd-sheet has a spell named 'Ceremony', but A5E's rules differ, imported as «Ceremony (A5E)»: evocation, range 30 feet and other rites (offering with an expertise die, purification, passage) (checked by hand)
- `a5e-ag_chain-lightning` Chain Lightning (A5E): dnd-sheet has a spell named 'Chain Lightning', but A5E's rules differ, imported as «Chain Lightning (A5E)»: only the range differs (A5E 120 feet, dnd-sheet 150 feet): the same 10d8, three more arcs and one more per slot level (checked by hand)
- `a5e-ag_charm-monster` Charm Monster (A5E): dnd-sheet has a spell named 'Charm Monster', but A5E's rules differ, imported as «Charm Monster (A5E)»: only the range differs (A5E 60 feet, dnd-sheet 30 feet): the same charm with advantage in a fight and one more target per slot level (checked by hand)
- `a5e-ag_circle-of-death` Circle of Death (A5E): dnd-sheet has a spell named 'Circle of Death', but A5E's rules differ, imported as «Circle of Death (A5E)»: 9d6 necrotic, not 8d6; range 120 feet, not 150 (checked by hand)
- `a5e-ag_color-spray` Color Spray (A5E): dnd-sheet has a spell named 'Color Spray', but A5E's rules differ, imported as «Color Spray (A5E)»: blinds until the start of your next turn, not its end (checked by hand)
- `a5e-ag_comprehend-languages` Comprehend Languages (A5E): dnd-sheet has a spell named 'Comprehend Languages', but A5E's rules differ, imported as «Comprehend Languages (A5E)»: a +10 Insight bonus against DCs (+5 per slot level), not plain understanding (checked by hand)
- `a5e-ag_confusion` Confusion (A5E): dnd-sheet has a spell named 'Confusion', but A5E's rules differ, imported as «Confusion (A5E)»: A5E's confused condition (no d10 table) and rattled on a success; range 120 feet, not 90 (checked by hand)
- `a5e-ag_conjure-animals` Conjure Animals (A5E): dnd-sheet has a spell named 'Conjure Animals', but A5E's rules differ, imported as «Conjure Animals (A5E)»: summons up to three beasts and raises their CR a step per slot level, not more beasts (checked by hand)
- `a5e-ag_conjure-celestial` Conjure Celestial (A5E): dnd-sheet has a spell named 'Conjure Celestial', but A5E's rules differ, imported as «Conjure Celestial (A5E)»: A5E's own celestial stat block (three angels) growing per slot level, not CR 4 (checked by hand)
- `a5e-ag_conjure-elemental` Conjure Elemental (A5E): dnd-sheet has a spell named 'Conjure Elemental', but A5E's rules differ, imported as «Conjure Elemental (A5E)»: A5E's own elemental stat block growing per slot level, not CR 5 plus 1 per slot (checked by hand)
- `a5e-ag_conjure-fey` Conjure Fey (A5E): dnd-sheet has a spell named 'Conjure Fey', but A5E's rules differ, imported as «Conjure Fey (A5E)»: A5E's own fey stat block (hag, hound, redcap) growing per slot level, not CR 6 (checked by hand)
- `a5e-ag_conjure-minor-elementals` Conjure Minor Elementals (A5E): dnd-sheet has a spell named 'Conjure Minor Elementals', but A5E's rules differ, imported as «Conjure Minor Elementals (A5E)»: up to three minor elementals of A5E's own stat block, not 1 to 8 by CR (checked by hand)
- `a5e-ag_conjure-woodland-beings` Conjure Woodland Beings (A5E): dnd-sheet has a spell named 'Conjure Woodland Beings', but A5E's rules differ, imported as «Conjure Woodland Beings (A5E)»: up to three woodland beings of A5E's own stat block, not 1 to 8 fey by CR (checked by hand)
- `a5e-ag_contact-other-plane` Contact Other Plane (A5E): dnd-sheet has a spell named 'Contact Other Plane', but A5E's rules differ, imported as «Contact Other Plane (A5E)»: a failed save gives four levels of strife, not insanity (checked by hand)
- `a5e-ag_contagion` Contagion (A5E): dnd-sheet has a spell named 'Contagion', but A5E's rules differ, imported as «Contagion (A5E)»: the disease takes hold on a hit (no poisoned stage first); rattled and confused diseases (checked by hand)
- `a5e-ag_control-water` Control Water (A5E): dnd-sheet has a spell named 'Control Water', but A5E's rules differ, imported as «Control Water (A5E)»: the whirlpool pulls only on a failed check and holds no one; range 120 feet, not 300 (checked by hand)
- `a5e-ag_counterspell` Counterspell (A5E): dnd-sheet has a spell named 'Counterspell', but A5E's rules differ, imported as «Counterspell (A5E)»: stops spells of 2nd level or lower outright, the caster may recast, other upcast rule (checked by hand)
- `a5e-ag_create-food-and-water` Create Food and Water (A5E): dnd-sheet has a spell named 'Create Food and Water', but A5E's rules differ, imported as «Create Food and Water (A5E)»: turns a serving into 3 Supply (2 more per slot level), not 45 pounds of food (checked by hand)
- `a5e-ag_create-undead` Create Undead (A5E): dnd-sheet has a spell named 'Create Undead', but A5E's rules differ, imported as «Create Undead (A5E)»: castable anywhere out of sunlight, not only at night; range 30 feet, not 10 (checked by hand)
- `a5e-ag_darkvision` Darkvision (A5E): dnd-sheet has a spell named 'Darkvision', but A5E's rules differ, imported as «Darkvision (A5E)»: higher slots give 120-foot darkvision and one more target per slot level (checked by hand)
- `a5e-ag_delayed-blast-fireball` Delayed Blast Fireball (A5E): dnd-sheet has a spell named 'Delayed Blast Fireball', but A5E's rules differ, imported as «Delayed Blast Fireball (A5E)»: only the range differs (A5E 120 feet, dnd-sheet 150 feet): the same 12d6 growing bead and scaling (checked by hand)
- `a5e-ag_detect-evil-and-good` Detect Evil and Good (A5E): dnd-sheet has a spell named 'Detect Evil and Good', but A5E's rules differ, imported as «Detect Evil and Good (A5E)»: a Religion check against passive Deception to sense each creature (checked by hand)
- `a5e-ag_detect-magic` Detect Magic (A5E): dnd-sheet has a spell named 'Detect Magic', but A5E's rules differ, imported as «Detect Magic (A5E)»: higher slots drop concentration and lengthen it to 1 or 8 hours (checked by hand)
- `a5e-ag_detect-poison-and-disease` Detect Poison and Disease (A5E): dnd-sheet has a spell named 'Detect Poison and Disease', but A5E's rules differ, imported as «Detect Poison and Disease (A5E)»: a Perception check against DCs per affliction, not automatic (checked by hand)
- `a5e-ag_detect-thoughts` Detect Thoughts (A5E): dnd-sheet has a spell named 'Detect Thoughts', but A5E's rules differ, imported as «Detect Thoughts (A5E)»: a save even for surface thoughts; higher slots reach 1, 10 or 1,000 miles (checked by hand)
- `a5e-ag_disguise-self` Disguise Self (A5E): dnd-sheet has a spell named 'Disguise Self', but A5E's rules differ, imported as «Disguise Self (A5E)»: with a 3rd-level slot it works as seeming for 10 minutes (checked by hand)
- `a5e-ag_dispel-evil-and-good` Dispel Evil and Good (A5E): dnd-sheet has a spell named 'Dispel Evil and Good', but A5E's rules differ, imported as «Dispel Evil and Good (A5E)»: ending it deals 7d8 and stuns or lets three allies resave, scaling; no banishing (checked by hand)
- `a5e-ag_dream` Dream (A5E): dnd-sheet has a spell named 'Dream', but A5E's rules differ, imported as «Dream (A5E)»: a nightmare gives a level of fatigue or strife, not 3d6 psychic damage (checked by hand)
- `a5e-ag_enhance-ability` Enhance Ability (A5E): dnd-sheet has a spell named 'Enhance Ability', but A5E's rules differ, imported as «Enhance Ability (A5E)»: each option adds a rider (falls, cleaning, gaming sets, 30-foot darkvision) (checked by hand)
- `a5e-ag_enlargereduce` Enlarge/Reduce (A5E): dnd-sheet has a spell named 'Enlarge/Reduce', but A5E's rules differ, imported as «Enlarge/Reduce (A5E)»: a 4th-level slot grows the target two sizes with 2d4 extra damage (checked by hand)
- `a5e-ag_entangle` Entangle (A5E): dnd-sheet has a spell named 'Entangle', but A5E's rules differ, imported as «Entangle (A5E)»: only the range differs (A5E 120 feet, dnd-sheet 90 feet): the same restraining plants and Strength check (checked by hand)
- `a5e-ag_expeditious-retreat` Expeditious Retreat (A5E): dnd-sheet has a spell named 'Expeditious Retreat', but A5E's rules differ, imported as «Expeditious Retreat (A5E)»: your speed grows by 10 feet per slot level above 1st (checked by hand)
- `a5e-ag_faithful-hound` Faithful Hound (A5E): dnd-sheet has a spell named 'Mordenkainen’s Faithful Hound' (the SRD calls it 'Faithful Hound'), but A5E's rules differ, imported as «Faithful Hound (A5E)»: the hound bites any hostile creature in the warded area, not one next to it (checked by hand)
- `a5e-ag_feather-fall` Feather Fall (A5E): dnd-sheet has a spell named 'Feather Fall', but A5E's rules differ, imported as «Feather Fall (A5E)»: a 2nd-level slot lets the targets glide (checked by hand)
- `a5e-ag_feeblemind` Feeblemind (A5E): dnd-sheet has a spell named 'Feeblemind', but A5E's rules differ, imported as «Feeblemind (A5E)»: only the range differs (A5E 120 feet, dnd-sheet 150 feet): the same 4d6 psychic, Intelligence and Charisma 1, 30-day resaves (checked by hand)
- `a5e-ag_find-familiar` Find Familiar (A5E): dnd-sheet has a spell named 'Find Familiar', but A5E's rules differ, imported as «Find Familiar (A5E)»: only the range differs (A5E 30 feet, dnd-sheet 10 feet): the same familiar, senses, pocket dimension and touch delivery (checked by hand)
- `a5e-ag_find-steed` Find Steed (A5E): dnd-sheet has a spell named 'Find Steed', but A5E's rules differ, imported as «Find Steed (A5E)»: 20 more hit points per slot level and a swim or fly speed from 4th level (checked by hand)
- `a5e-ag_find-the-path` Find the Path (A5E): dnd-sheet has a spell named 'Find the Path', but A5E's rules differ, imported as «Find the Path (A5E)»: advantage on checks to find the way, not knowing the shortest path outright (checked by hand)
- `a5e-ag_find-traps` Find Traps (A5E): dnd-sheet has a spell named 'Find Traps', but A5E's rules differ, imported as «Find Traps (A5E)»: a 1-minute cast that tells only that a trap is there, not its nature (checked by hand)
- `a5e-ag_finger-of-death` Finger of Death (A5E): dnd-sheet has a spell named 'Finger of Death', but A5E's rules differ, imported as «Finger of Death (A5E)»: the damage grows by 2d8 per slot level above 7th (checked by hand)
- `a5e-ag_fire-shield` Fire Shield (A5E): dnd-sheet has a spell named 'Fire Shield', but A5E's rules differ, imported as «Fire Shield (A5E)»: lasts 1 hour with a 6th-level slot or 8 hours with an 8th (checked by hand)
- `a5e-ag_fire-storm` Fire Storm (A5E): dnd-sheet has a spell named 'Fire Storm', but A5E's rules differ, imported as «Fire Storm (A5E)»: only the range differs (A5E 120 feet, dnd-sheet 150 feet): the same 7d10 fire in ten cubes, plus 1d10 per slot level (checked by hand)
- `a5e-ag_fireball` Fireball (A5E): dnd-sheet has a spell named 'Fireball', but A5E's rules differ, imported as «Fireball (A5E)»: 6d6 fire, not 8d6; range 120 feet, not 150 (checked by hand)
- `a5e-ag_flesh-to-stone` Flesh to Stone (A5E): dnd-sheet has a spell named 'Flesh to Stone', but A5E's rules differ, imported as «Flesh to Stone (A5E)»: no verbal component; petrified on the second failed save, slowed on a success, more targets at 8th (checked by hand)
- `a5e-ag_floating-disk` Floating Disk (A5E): dnd-sheet has a spell named 'Tenser’s Floating Disk' (the SRD calls it 'Floating Disk'), but A5E's rules differ, imported as «Floating Disk (A5E)»: teleports as a bonus action, can be ridden, and grows with 3rd and 6th-level slots (checked by hand)
- `a5e-ag_forcecage` Forcecage (A5E): dnd-sheet has a spell named 'Forcecage', but A5E's rules differ, imported as «Forcecage (A5E)»: one opaque box, a Dexterity save to escape, broken by 25 force damage or high dispel (checked by hand)
- `a5e-ag_freedom-of-movement` Freedom of Movement (A5E): dnd-sheet has a spell named 'Freedom of Movement', but A5E's rules differ, imported as «Freedom of Movement (A5E)»: lasts 8 hours with a 6th-level slot or 24 with an 8th (checked by hand)
- `a5e-ag_freezing-sphere` Freezing Sphere (A5E): dnd-sheet has a spell named 'Otiluke’s Freezing Sphere' (the SRD calls it 'Freezing Sphere'), but A5E's rules differ, imported as «Freezing Sphere (A5E)»: the held globe is thrown 60 feet, not 40; range 120 feet, not 300 (checked by hand)
- `a5e-ag_friends` Friends (A5E): dnd-sheet has a spell named 'Friends', but A5E's rules differ, imported as «Friends (A5E)»: a bonus action, an expertise die on one check, no concentration, not a minute of advantage (checked by hand)
- `a5e-ag_gaseous-form` Gaseous Form (A5E): dnd-sheet has a spell named 'Gaseous Form', but A5E's rules differ, imported as «Gaseous Form (A5E)»: the fly speed grows by 10 feet per slot level above 3rd (checked by hand)
- `a5e-ag_geas` Geas (A5E): dnd-sheet has a spell named 'Geas', but A5E's rules differ, imported as «Geas (A5E)»: somatic too, and the spells that end it must use a slot as high as its own (checked by hand)
- `a5e-ag_gentle-repose` Gentle Repose (A5E): dnd-sheet has a spell named 'Gentle Repose', but A5E's rules differ, imported as «Gentle Repose (A5E)»: lasts a year with a 3rd-level slot and until dispelled with a 4th (checked by hand)
- `a5e-ag_giant-insect` Giant Insect (A5E): dnd-sheet has a spell named 'Giant Insect', but A5E's rules differ, imported as «Giant Insect (A5E)»: other insects (ants, ankhegs, a centipede) and longer durations with higher slots (checked by hand)
- `a5e-ag_glyph-of-warding` Glyph of Warding (A5E): dnd-sheet has a spell named 'Glyph of Warding', but A5E's rules differ, imported as «Glyph of Warding (A5E)»: only harmful stored spells, glyphs 20 feet apart, the material cost grows per slot level (checked by hand)
- `a5e-ag_goodberry` Goodberry (A5E): dnd-sheet has a spell named 'Goodberry', but A5E's rules differ, imported as «Goodberry (A5E)»: 2d4 berries (1d4 more every two slot levels) that do not nourish, not ten (checked by hand)
- `a5e-ag_hallucinatory-terrain` Hallucinatory Terrain (A5E): dnd-sheet has a spell named 'Hallucinatory Terrain', but A5E's rules differ, imported as «Hallucinatory Terrain (A5E)»: one more 50-foot cube per slot level above 4th (checked by hand)
- `a5e-ag_harm` Harm (A5E): dnd-sheet has a spell named 'Harm', but A5E's rules differ, imported as «Harm (A5E)»: the damage grows by 2d6 per slot level above 6th (checked by hand)
- `a5e-ag_haste` Haste (A5E): dnd-sheet has a spell named 'Haste', but A5E's rules differ, imported as «Haste (A5E)»: one more target per slot level above 3rd (checked by hand)
- `a5e-ag_heroes-feast` Heroes' Feast (A5E): dnd-sheet has a spell named 'Heroes’ Feast', but A5E's rules differ, imported as «Heroes' Feast (A5E)»: feeds twice your proficiency bonus, resistance (not immunity) to poison, advantage on saves (checked by hand)
- `a5e-ag_hideous-laughter` Hideous Laughter (A5E): dnd-sheet has a spell named 'Tasha’s Hideous Laughter' (the SRD calls it 'Hideous Laughter'), but A5E's rules differ, imported as «Hideous Laughter (A5E)»: one more target per slot level above 1st (checked by hand)
- `a5e-ag_hold-monster` Hold Monster (A5E): dnd-sheet has a spell named 'Hold Monster', but A5E's rules differ, imported as «Hold Monster (A5E)»: only the range differs (A5E 60 feet, dnd-sheet 90 feet): the same paralysis, resave each turn and one more target per slot level (checked by hand)
- `a5e-ag_illusory-script` Illusory Script (A5E): dnd-sheet has a spell named 'Illusory Script', but A5E's rules differ, imported as «Illusory Script (A5E)»: no ritual in A5E's record (dnd-sheet's is a ritual); the same script otherwise (checked by hand)
- `a5e-ag_incendiary-cloud` Incendiary Cloud (A5E): dnd-sheet has a spell named 'Incendiary Cloud', but A5E's rules differ, imported as «Incendiary Cloud (A5E)»: only the range differs (A5E 120 feet, dnd-sheet 150 feet): the same 10d8 fire cloud moving 10 feet a turn (checked by hand)
- `a5e-ag_irresistible-dance` Irresistible Dance (A5E): dnd-sheet has a spell named 'Otto’s Irresistible Dance' (the SRD calls it 'Irresistible Dance'), but A5E's rules differ, imported as «Irresistible Dance (A5E)»: disadvantage on all saves, not only Dexterity, and one more target per slot level (checked by hand)
- `a5e-ag_jump` Jump (A5E): dnd-sheet has a spell named 'Jump', but A5E's rules differ, imported as «Jump (A5E)»: a bonus action adding 15 feet up and 30 across (5 more per slot level), not tripling (checked by hand)
- `a5e-ag_knock` Knock (A5E): dnd-sheet has a spell named 'Knock', but A5E's rules differ, imported as «Knock (A5E)»: a check with your spell attack bonus, triggers traps, upcast against higher arcane locks (checked by hand)
- `a5e-ag_legend-lore` Legend Lore (A5E): dnd-sheet has a spell named 'Legend Lore', but A5E's rules differ, imported as «Legend Lore (A5E)»: advantage on an Investigation check per slot level above 6th (checked by hand)
- `a5e-ag_levitate` Levitate (A5E): dnd-sheet has a spell named 'Levitate', but A5E's rules differ, imported as «Levitate (A5E)»: a 5th-level slot lets the target float at will, a 7th lasts an hour without concentration (checked by hand)
- `a5e-ag_mage-armor` Mage Armor (A5E): dnd-sheet has a spell named 'Mage Armor', but A5E's rules differ, imported as «Mage Armor (A5E)»: 5 temporary hit points per slot level above 1st (checked by hand)
- `a5e-ag_magic-circle` Magic Circle (A5E): dnd-sheet has a spell named 'Magic Circle', but A5E's rules differ, imported as «Magic Circle (A5E)»: only the range differs (A5E 30 feet, dnd-sheet 10 feet): the same barred types, disadvantage, charisma save and 1 more hour per slot (checked by hand)
- `a5e-ag_magic-jar` Magic Jar (A5E): dnd-sheet has a spell named 'Magic Jar', but A5E's rules differ, imported as «Magic Jar (A5E)»: only the range differs (A5E 120 feet, dnd-sheet self): the same possession rules; the soul reaches 120 feet, not 100 (checked by hand)
- `a5e-ag_mass-heal` Mass Heal (A5E): dnd-sheet has a spell named 'Mass Heal', but A5E's rules differ, imported as «Mass Heal (A5E)»: unused healing can be handed out with a bonus action over the next minute (checked by hand)
- `a5e-ag_maze` Maze (A5E): dnd-sheet has a spell named 'Maze', but A5E's rules differ, imported as «Maze (A5E)»: escape is an Intelligence saving throw, not a DC 20 Intelligence check (checked by hand)
- `a5e-ag_meld-into-stone` Meld Into Stone (A5E): dnd-sheet has a spell named 'Meld into Stone', but A5E's rules differ, imported as «Meld Into Stone (A5E)»: no ritual in A5E's record; a 5th-level slot allows attacks from inside (checked by hand)
- `a5e-ag_meteor-swarm` Meteor Swarm (A5E): dnd-sheet has a spell named 'Meteor Swarm', but A5E's rules differ, imported as «Meteor Swarm (A5E)»: 14d6 fire and 14d6 bludgeoning, not 20d6 each (checked by hand)
- `a5e-ag_mirror-image` Mirror Image (A5E): dnd-sheet has a spell named 'Mirror Image', but A5E's rules differ, imported as «Mirror Image (A5E)»: a 5th-level slot makes it a concentration spell of up to 1 hour (checked by hand)
- `a5e-ag_mislead` Mislead (A5E): dnd-sheet has a spell named 'Mislead', but A5E's rules differ, imported as «Mislead (A5E)»: the invisibility ends only when you cast a spell, not when you attack (checked by hand)
- `a5e-ag_pass-without-trace` Pass Without Trace (A5E): dnd-sheet has a spell named 'Pass without Trace', but A5E's rules differ, imported as «Pass Without Trace (A5E)»: advantage and an expertise die on Stealth, not a +10 bonus (checked by hand)
- `a5e-ag_phantasmal-killer` Phantasmal Killer (A5E): dnd-sheet has a spell named 'Phantasmal Killer', but A5E's rules differ, imported as «Phantasmal Killer (A5E)»: the first failed save already deals 4d10 psychic (half on a success) (checked by hand)
- `a5e-ag_plane-shift` Plane Shift (A5E): dnd-sheet has a spell named 'Plane Shift', but A5E's rules differ, imported as «Plane Shift (A5E)»: a banished creature comes back unless you concentrate for a minute (checked by hand)
- `a5e-ag_plant-growth` Plant Growth (A5E): dnd-sheet has a spell named 'Plant Growth', but A5E's rules differ, imported as «Plant Growth (A5E)»: both uses take an action (no 8-hour casting); range 120 feet, not 150 (checked by hand)
- `a5e-ag_power-word-kill` Power Word Kill (A5E): dnd-sheet has a spell named 'Power Word Kill', but A5E's rules differ, imported as «Power Word Kill (A5E)»: a creature over 100 hit points takes 50 damage instead of nothing (checked by hand)
- `a5e-ag_power-word-stun` Power Word Stun (A5E): dnd-sheet has a spell named 'Power Word Stun', but A5E's rules differ, imported as «Power Word Stun (A5E)»: a creature over 150 hit points is rattled instead of unaffected (checked by hand)
- `a5e-ag_prestidigitation` Prestidigitation (A5E): dnd-sheet has a spell named 'Prestidigitation', but A5E's rules differ, imported as «Prestidigitation (A5E)»: only the range differs (A5E 30 feet, dnd-sheet 10 feet): the same small tricks, up to three at a time (checked by hand)
- `a5e-ag_prismatic-spray` Prismatic Spray (A5E): dnd-sheet has a spell named 'Prismatic Spray', but A5E's rules differ, imported as «Prismatic Spray (A5E)»: the indigo ray petrifies after two failed saves, not three (checked by hand)
- `a5e-ag_protection-from-energy` Protection from Energy (A5E): dnd-sheet has a spell named 'Protection from Energy', but A5E's rules differ, imported as «Protection from Energy (A5E)»: 2nd level and 1 minute, not 3rd and 1 hour; more resistances per slot level (checked by hand)
- `a5e-ag_purify-food-and-drink` Purify Food and Drink (A5E): dnd-sheet has a spell named 'Purify Food and Drink', but A5E's rules differ, imported as «Purify Food and Drink (A5E)»: purifies Supply by your proficiency bonus, one more per slot; range 30 feet (checked by hand)
- `a5e-ag_raise-dead` Raise Dead (A5E): dnd-sheet has a spell named 'Raise Dead', but A5E's rules differ, imported as «Raise Dead (A5E)»: the returned creature has 3 levels of fatigue and strife, not a -4 penalty (checked by hand)
- `a5e-ag_ray-of-enfeeblement` Ray of Enfeeblement (A5E): dnd-sheet has a spell named 'Ray of Enfeeblement', but A5E's rules differ, imported as «Ray of Enfeeblement (A5E)»: the target ends it with a Strength save, not a Constitution save (checked by hand)
- `a5e-ag_remove-curse` Remove Curse (A5E): dnd-sheet has a spell named 'Remove Curse', but A5E's rules differ, imported as «Remove Curse (A5E)»: ends only curses up to a spell level or CR, both growing per slot level (checked by hand)
- `a5e-ag_resilient-sphere` Resilient Sphere (A5E): dnd-sheet has a spell named 'Otiluke’s Resilient Sphere' (the SRD calls it 'Resilient Sphere'), but A5E's rules differ, imported as «Resilient Sphere (A5E)»: broken by 15 force damage or a 4th-level dispel, not only disintegrate (checked by hand)
- `a5e-ag_reverse-gravity` Reverse Gravity (A5E): dnd-sheet has a spell named 'Reverse Gravity', but A5E's rules differ, imported as «Reverse Gravity (A5E)»: only the range differs (A5E 120 feet, dnd-sheet 100 feet): the same reversed gravity and Dexterity save to hold on (checked by hand)
- `a5e-ag_shield-of-faith` Shield of Faith (A5E): dnd-sheet has a spell named 'Shield of Faith', but A5E's rules differ, imported as «Shield of Faith (A5E)»: the AC bonus grows by 1 every three slot levels above 1st (checked by hand)
- `a5e-ag_simulacrum` Simulacrum (A5E): dnd-sheet has a spell named 'Simulacrum', but A5E's rules differ, imported as «Simulacrum (A5E)»: the duplicate cannot cast spells of 7th level or higher (checked by hand)
- `a5e-ag_sleep` Sleep (A5E): dnd-sheet has a spell named 'Sleep', but A5E's rules differ, imported as «Sleep (A5E)»: 2d10 more hit points per slot level, not 2d8; rattles if it sleeps no one; range 60 feet (checked by hand)
- `a5e-ag_sleet-storm` Sleet Storm (A5E): dnd-sheet has a spell named 'Sleet Storm', but A5E's rules differ, imported as «Sleet Storm (A5E)»: 2nd level, not 3rd; range 120 feet, not 150 (checked by hand)
- `a5e-ag_slow` Slow (A5E): dnd-sheet has a spell named 'Slow', but A5E's rules differ, imported as «Slow (A5E)»: A5E's slowed condition and rattled on a success, not dnd-sheet's list of penalties (checked by hand)
- `a5e-ag_speak-with-dead` Speak with Dead (A5E): dnd-sheet has a spell named 'Speak with Dead', but A5E's rules differ, imported as «Speak with Dead (A5E)»: only the range differs (A5E touch, dnd-sheet 10 feet): the same five questions (checked by hand)
- `a5e-ag_spider-climb` Spider Climb (A5E): dnd-sheet has a spell named 'Spider Climb', but A5E's rules differ, imported as «Spider Climb (A5E)»: one more target per slot level above 2nd (checked by hand)
- `a5e-ag_spike-growth` Spike Growth (A5E): dnd-sheet has a spell named 'Spike Growth', but A5E's rules differ, imported as «Spike Growth (A5E)»: only the range differs (A5E 120 feet, dnd-sheet 150 feet): the same 2d4 per 5 feet and the hidden spikes (checked by hand)
- `a5e-ag_spirit-guardians` Spirit Guardians (A5E): dnd-sheet has a spell named 'Spirit Guardians', but A5E's rules differ, imported as «Spirit Guardians (A5E)»: 3d6 (1d6 per slot level), not 3d8 (1d8 per slot level) (checked by hand)
- `a5e-ag_stinking-cloud` Stinking Cloud (A5E): dnd-sheet has a spell named 'Stinking Cloud', but A5E's rules differ, imported as «Stinking Cloud (A5E)»: the area grows 5 feet every two slot levels; range 120 feet, not 90 (checked by hand)
- `a5e-ag_stone-shape` Stone Shape (A5E): dnd-sheet has a spell named 'Stone Shape', but A5E's rules differ, imported as «Stone Shape (A5E)»: one more target per slot level above 4th (checked by hand)
- `a5e-ag_stoneskin` Stoneskin (A5E): dnd-sheet has a spell named 'Stoneskin', but A5E's rules differ, imported as «Stoneskin (A5E)»: a 7th-level slot adds resistance to magical weapon damage (checked by hand)
- `a5e-ag_suggestion` Suggestion (A5E): dnd-sheet has a spell named 'Suggestion', but A5E's rules differ, imported as «Suggestion (A5E)»: higher slots lengthen it from 24 hours up to until dispelled (checked by hand)
- `a5e-ag_sunbeam` Sunbeam (A5E): dnd-sheet has a spell named 'Sunbeam', but A5E's rules differ, imported as «Sunbeam (A5E)»: an 8th-level slot adds 1d8 damage (checked by hand)
- `a5e-ag_sunburst` Sunburst (A5E): dnd-sheet has a spell named 'Sunburst', but A5E's rules differ, imported as «Sunburst (A5E)»: a 9th-level slot adds 2d6 damage; range 120 feet, not 150 (checked by hand)
- `a5e-ag_symbol` Symbol (A5E): dnd-sheet has a spell named 'Symbol', but A5E's rules differ, imported as «Symbol (A5E)»: a confusion glyph (A5E's confused condition) instead of insanity; glyphs 20 feet apart (checked by hand)
- `a5e-ag_telekinesis` Telekinesis (A5E): dnd-sheet has a spell named 'Telekinesis', but A5E's rules differ, imported as «Telekinesis (A5E)»: the target checks against your spell save DC, not a contest; no concentration at 8th (checked by hand)
- `a5e-ag_telepathic-bond` Telepathic Bond (A5E): dnd-sheet has a spell named 'Rary’s Telepathic Bond' (the SRD calls it 'Telepathic Bond'), but A5E's rules differ, imported as «Telepathic Bond (A5E)»: evocation, not divination, and 1d4 more hours per slot level (checked by hand)
- `a5e-ag_teleport` Teleport (A5E): dnd-sheet has a spell named 'Teleport', but A5E's rules differ, imported as «Teleport (A5E)»: a ritual in A5E's record (dnd-sheet's is not); the same familiarity outcomes (checked by hand)
- `a5e-ag_teleportation-circle` Teleportation Circle (A5E): dnd-sheet has a spell named 'Teleportation Circle', but A5E's rules differ, imported as «Teleportation Circle (A5E)»: only the range differs (A5E touch, dnd-sheet 10 feet): the same portal to a known circle (checked by hand)
- `a5e-ag_tiny-hut` Tiny Hut (A5E): dnd-sheet has a spell named 'Leomund’s Tiny Hut' (the SRD calls it 'Tiny Hut'), but A5E's rules differ, imported as «Tiny Hut (A5E)»: creatures and objects pass through the dome freely; it keeps out only weather and magic (checked by hand)
- `a5e-ag_transport-via-plants` Transport via Plants (A5E): dnd-sheet has a spell named 'Transport via Plants', but A5E's rules differ, imported as «Transport via Plants (A5E)»: only the range differs (A5E touch, dnd-sheet 10 feet): the same path between plants (checked by hand)
- `a5e-ag_tree-stride` Tree Stride (A5E): dnd-sheet has a spell named 'Tree Stride', but A5E's rules differ, imported as «Tree Stride (A5E)»: one more creature within reach per slot level above 5th (checked by hand)
- `a5e-ag_true-resurrection` True Resurrection (A5E): dnd-sheet has a spell named 'True Resurrection', but A5E's rules differ, imported as «True Resurrection (A5E)»: a new body costs 50,000 gp of diamonds, consumed (checked by hand)
- `a5e-ag_unseen-servant` Unseen Servant (A5E): dnd-sheet has a spell named 'Unseen Servant', but A5E's rules differ, imported as «Unseen Servant (A5E)»: one more servant per slot level above 1st (checked by hand)
- `a5e-ag_vicious-mockery` Vicious Mockery (A5E): dnd-sheet has a spell named 'Vicious Mockery', but A5E's rules differ, imported as «Vicious Mockery (A5E)»: 1d6 psychic per die, not 1d4 (checked by hand)
- `a5e-ag_wall-of-force` Wall of Force (A5E): dnd-sheet has a spell named 'Wall of Force', but A5E's rules differ, imported as «Wall of Force (A5E)»: broken by 25 force damage or a 5th-level dispel; an enclosed creature may escape (checked by hand)
- `a5e-ag_warding-bond` Warding Bond (A5E): dnd-sheet has a spell named 'Warding Bond', but A5E's rules differ, imported as «Warding Bond (A5E)»: 1 more hour per slot level above 2nd (checked by hand)
- `a5e-ag_water-walk` Water Walk (A5E): dnd-sheet has a spell named 'Water Walk', but A5E's rules differ, imported as «Water Walk (A5E)»: no ritual in A5E's record and 1 more hour per slot level (checked by hand)
- `a5e-ag_web` Web (A5E): dnd-sheet has a spell named 'Web', but A5E's rules differ, imported as «Web (A5E)»: higher slots summon one to three giant wolf spiders (checked by hand)
- `a5e-ag_wind-wall` Wind Wall (A5E): dnd-sheet has a spell named 'Wind Wall', but A5E's rules differ, imported as «Wind Wall (A5E)»: the damage grows by 1d8 per slot level above 3rd (checked by hand)
- `a5e-ag_zone-of-truth` Zone of Truth (A5E): dnd-sheet has a spell named 'Zone of Truth', but A5E's rules differ, imported as «Zone of Truth (A5E)»: liars take 2d4 psychic damage and may give themselves away (checked by hand)
- `deepm_benediction` Benediction: same name, different content: `spells-that-dont-suck_benediction` (spells-that-dont-suck, level 0 divination; texts 27% alike)
- `deepm_life-drain` Life Drain: same name, different content: `spells-that-dont-suck_life-drain` (spells-that-dont-suck, level 3 necromancy; texts 37% alike)
- `deepm_riptide` Riptide: same name, different content: `spells-that-dont-suck_riptide` (spells-that-dont-suck, level 3 conjuration; texts 34% alike)
- `spells-that-dont-suck_benediction` Benediction: same name, different content: `deepm_benediction` (deepm, level 0 abjuration; texts 28% alike)
- `spells-that-dont-suck_life-drain` Life Drain: same name, different content: `deepm_life-drain` (deepm, level 6 evocation; texts 36% alike)
- `spells-that-dont-suck_misdirection` Misdirection: same name, different content: `toh_misdirection` (toh, level 1 illusion; texts 14% alike)
- `spells-that-dont-suck_riptide` Riptide: same name, different content: `deepm_riptide` (deepm, level 3 conjuration; texts 35% alike)
- `toh_misdirection` Misdirection: same name, different content: `spells-that-dont-suck_misdirection` (spells-that-dont-suck, level 5 illusion; texts 15% alike)

### item (2)

- `vom_feather-token` Feather Token: dnd-sheet has a item named 'Feather Token', but this is another one: new kinds of feather token (Cloud, ...), not the DMG's Feather Token
- `vom_spider-staff` Spider Staff: dnd-sheet has a item named 'Spider Staff', but this is another one: a staff of spider-web carving with charges, not Princes of the Apocalypse's Spider Staff

### background (13)

- `a5e-ag_acolyte` Acolyte (A5E): dnd-sheet has a background named 'Acolyte': A5E's is another background, imported as «Acolyte (A5E)»
- `a5e-ag_charlatan` Charlatan (A5E): dnd-sheet has a background named 'Charlatan': A5E's is another background, imported as «Charlatan (A5E)»
- `a5e-ag_criminal` Criminal (A5E): dnd-sheet has a background named 'Criminal': A5E's is another background, imported as «Criminal (A5E)»
- `a5e-ag_entertainer` Entertainer (A5E): dnd-sheet has a background named 'Entertainer': A5E's is another background, imported as «Entertainer (A5E)»
- `a5e-ag_folk-hero` Folk Hero (A5E): dnd-sheet has a background named 'Folk Hero': A5E's is another background, imported as «Folk Hero (A5E)»
- `a5e-ag_gambler` Gambler (A5E): dnd-sheet has a background named 'Gambler': A5E's is another background, imported as «Gambler (A5E)»
- `a5e-ag_hermit` Hermit (A5E): dnd-sheet has a background named 'Hermit': A5E's is another background, imported as «Hermit (A5E)»
- `a5e-ag_noble` Noble (A5E): dnd-sheet has a background named 'Noble': A5E's is another background, imported as «Noble (A5E)»
- `a5e-ag_outlander` Outlander (A5E): dnd-sheet has a background named 'Outlander': A5E's is another background, imported as «Outlander (A5E)»
- `a5e-ag_sage` Sage (A5E): dnd-sheet has a background named 'Sage': A5E's is another background, imported as «Sage (A5E)»
- `a5e-ag_sailor` Sailor (A5E): dnd-sheet has a background named 'Sailor': A5E's is another background, imported as «Sailor (A5E)»
- `a5e-ag_soldier` Soldier (A5E): dnd-sheet has a background named 'Soldier': A5E's is another background, imported as «Soldier (A5E)»
- `a5e-ag_urchin` Urchin (A5E): dnd-sheet has a background named 'Urchin': A5E's is another background, imported as «Urchin (A5E)»

## Imported with a remark (0)

None.

## Spell classes from Open5e v1

A spell's classes are Open5e v2's `classes`; where v2 lists none, Open5e v1's `dnd_class`
(https://api.open5e.com/v1/spells/) of the same spell (the same name and level) of the same book
(`V1_DOCUMENTS`, `common.py`) gives them. Where v2 lists classes but not Paladin and v1's `dnd_class` names
it, Paladin is added to v2's (v2's lists come from a v1 field with no paladin list); no other v1 class is
taken there. Nothing else gives classes: none either way, none on the card.

| Document | Spells | Classes from v2 | v2 and Paladin from v1 | Classes from v1 | No classes |
|---|---:|---:|---:|---:|---:|
| deepm | 511 | 58 | 11 | 367 | 75 |
| toh | 91 | 0 | 0 | 91 | 0 |
| a5e-ag | 200 | 1 | 0 | 193 | 6 |
| spells-that-dont-suck | 180 | 180 | 0 | 0 | 0 |
| deepmx | 64 | 55 | 6 | 0 | 3 |
| wz | 43 | 0 | 0 | 43 | 0 |
| kp | 31 | 0 | 0 | 21 | 10 |

### Class words v1 names that are no dnd-sheet class (not taken: 2)

- Anti-Paladin: `deepmx_borrowing`, `deepmx_risen-road`, `deepmx_strength-of-the-underworld`, `kp_delay-passing`, `kp_feed-the-worms`, `kp_wield-soul`
- Herald: `a5e-ag_altered-strike`, `a5e-ag_arcane-muscles`, `a5e-ag_banishment`, `a5e-ag_blood-writ-bargain`, `a5e-ag_calculated-retribution`, `a5e-ag_ceremony`, `a5e-ag_create-food-and-water`, `a5e-ag_crushing-haymaker`, `a5e-ag_deadweight`, `a5e-ag_detect-evil-and-good`, `a5e-ag_detect-magic`, `a5e-ag_detect-poison-and-disease`, `a5e-ag_dispel-evil-and-good`, `a5e-ag_find-steed`, `a5e-ag_force-of-will`, `a5e-ag_geas`, `a5e-ag_magic-circle`, `a5e-ag_mental-grip`, `a5e-ag_purify-food-and-drink`, `a5e-ag_raise-dead`, `a5e-ag_remove-curse`, `a5e-ag_shield-of-faith`, `a5e-ag_wind-up`, `a5e-ag_zone-of-truth`

## Authors and source text

Authors as the cards show them: Open5e's, or `AUTHORS` (`common.py`) where the document's own notice
(`translation/licenses/<document>.md`) says otherwise:

- deepm: Dan Dillon, Chris Harris, and Jeff Lee
- toh: Kelly Pawlik, Ben McFarland, and Brian Suskind (`AUTHORS`)
- vom: Phillip Larwood, Jeff Lee, and Christopher Lockey
- tdcs: Matthew Mercer, James Haeck
- a5e-ag: EN Publishing
- a5e-ddg: EN Publishing
- a5e-gpg: EN Publishing
- spells-that-dont-suck: Omega Ankh and somanyrobots, with spells by KibblesTasty (`AUTHORS`)
- open5e: Ean Moody and Open Source Contributors from github.com/open5e-api (`AUTHORS`)
- deepmx: (none) (`AUTHORS`)
- wz: Wolfgang Baur and others (`AUTHORS`)
- kp: (none) (`AUTHORS`)

Source text is kept verbatim, its typos and stray characters included (e.g. «modifications:g» in
`spells-that-dont-suck_reanimation`): the translation leaves such slips out rather than translating them.
