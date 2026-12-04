# Open5e import: mapping report

Written by `uv run python -m tools.open5e.map` from the records `tools.open5e.fetch` took from
https://api.open5e.com/v2/; dnd-sheet names at dnd-sheet `30fd265ea6bf4767a529f1143b92b0e8a2f3a7c5` (`tools/open5e/dnd_names/`).
Do not edit: run the mapper again.

## Counts

| Document | Kind | Fetched | Mapped | Skipped (dnd-sheet) | Skipped (duplicate) | Unmappable | Held out |
|---|---|---:|---:|---:|---:|---:|---:|
| deepm | spell | 515 | 511 | 4 | 0 | 0 | 0 |
| toh | spell | 91 | 91 | 0 | 0 | 0 | 0 |
| a5e-ag | spell | 371 | 55 | 316 | 0 | 0 | 0 |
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
| toh | subclass | 76 | 70 | 0 | 0 | 3 | 3 |
| tdcs | subclass | 4 | 4 | 0 | 0 | 0 | 0 |
| a5e-ag | subclass | 3 | 0 | 0 | 0 | 3 | 0 |
| open5e | subclass | 17 | 0 | 17 | 0 | 0 | 0 |
| **all** | **spell** | **1297** | **975** | **322** | **0** | **0** | **0** |
| **all** | **item** | **1063** | **1063** | **0** | **0** | **0** | **0** |
| **all** | **feat** | **73** | **73** | **0** | **0** | **0** | **0** |
| **all** | **background** | **53** | **51** | **0** | **1** | **1** | **0** |
| **all** | **species** | **41** | **32** | **8** | **0** | **1** | **0** |
| **all** | **class** | **1** | **0** | **0** | **0** | **1** | **0** |
| **all** | **subclass** | **100** | **74** | **17** | **0** | **6** | **3** |

## Batches (76 files)

- `content/open5e/spell/`: 28
- `content/open5e/item/`: 27
- `content/open5e/feat/`: 4
- `content/open5e/background/`: 7
- `content/open5e/species/`: 2
- `content/open5e/class/`: 0
- `content/open5e/subclass/`: 8

## Skipped: dnd-sheet already has it (347)

### spell (322)

- `a5e-ag_acid-arrow` Acid Arrow: dnd-sheet has a spell named 'Melf’s Acid Arrow' (the SRD calls it 'Acid Arrow')
- `a5e-ag_acid-splash` Acid Splash: dnd-sheet has a spell named 'Acid Splash'
- `a5e-ag_aid` Aid: dnd-sheet has a spell named 'Aid'
- `a5e-ag_alarm` Alarm: dnd-sheet has a spell named 'Alarm'
- `a5e-ag_alter-self` Alter Self: dnd-sheet has a spell named 'Alter Self'
- `a5e-ag_animal-friendship` Animal Friendship: dnd-sheet has a spell named 'Animal Friendship'
- `a5e-ag_animal-messenger` Animal Messenger: dnd-sheet has a spell named 'Animal Messenger'
- `a5e-ag_animal-shapes` Animal Shapes: dnd-sheet has a spell named 'Animal Shapes'
- `a5e-ag_animate-dead` Animate Dead: dnd-sheet has a spell named 'Animate Dead'
- `a5e-ag_animate-objects` Animate Objects: dnd-sheet has a spell named 'Animate Objects'
- `a5e-ag_antilife-shell` Antilife Shell: dnd-sheet has a spell named 'Antilife Shell'
- `a5e-ag_antimagic-field` Antimagic Field: dnd-sheet has a spell named 'Antimagic Field'
- `a5e-ag_antipathysympathy` Antipathy/Sympathy: dnd-sheet has a spell named 'Antipathy/Sympathy'
- `a5e-ag_arcane-eye` Arcane Eye: dnd-sheet has a spell named 'Arcane Eye'
- `a5e-ag_arcane-hand` Arcane Hand: dnd-sheet has a spell named 'Bigby’s Hand' (the SRD calls it 'Arcane Hand')
- `a5e-ag_arcane-lock` Arcane Lock: dnd-sheet has a spell named 'Arcane Lock'
- `a5e-ag_arcane-sword` Arcane Sword: dnd-sheet has a spell named 'Mordenkainen’s Sword' (the SRD calls it 'Arcane Sword')
- `a5e-ag_arcanists-magic-aura` Arcanist's Magic Aura: dnd-sheet has a spell named 'Nystul’s Magic Aura' (the SRD calls it 'Arcanist's Magic Aura')
- `a5e-ag_astral-projection` Astral Projection: dnd-sheet has a spell named 'Astral Projection'
- `a5e-ag_augury` Augury: dnd-sheet has a spell named 'Augury'
- `a5e-ag_awaken` Awaken: dnd-sheet has a spell named 'Awaken'
- `a5e-ag_bane` Bane: dnd-sheet has a spell named 'Bane'
- `a5e-ag_banishment` Banishment: dnd-sheet has a spell named 'Banishment'
- `a5e-ag_barkskin` Barkskin: dnd-sheet has a spell named 'Barkskin'
- `a5e-ag_beacon-of-hope` Beacon of Hope: dnd-sheet has a spell named 'Beacon of Hope'
- `a5e-ag_bestow-curse` Bestow Curse: dnd-sheet has a spell named 'Bestow Curse'
- `a5e-ag_black-tentacles` Black Tentacles: dnd-sheet has a spell named 'Evard’s Black Tentacles' (the SRD calls it 'Black Tentacles')
- `a5e-ag_blade-barrier` Blade Barrier: dnd-sheet has a spell named 'Blade Barrier'
- `a5e-ag_bless` Bless: dnd-sheet has a spell named 'Bless'
- `a5e-ag_blight` Blight: dnd-sheet has a spell named 'Blight'
- `a5e-ag_blindnessdeafness` Blindness/Deafness: dnd-sheet has a spell named 'Blindness/Deafness'
- `a5e-ag_blink` Blink: dnd-sheet has a spell named 'Blink'
- `a5e-ag_blur` Blur: dnd-sheet has a spell named 'Blur'
- `a5e-ag_burning-hands` Burning Hands: dnd-sheet has a spell named 'Burning Hands'
- `a5e-ag_call-lightning` Call Lightning: dnd-sheet has a spell named 'Call Lightning'
- `a5e-ag_calm-emotions` Calm Emotions: dnd-sheet has a spell named 'Calm Emotions'
- `a5e-ag_ceremony` Ceremony: dnd-sheet has a spell named 'Ceremony'
- `a5e-ag_chain-lightning` Chain Lightning: dnd-sheet has a spell named 'Chain Lightning'
- `a5e-ag_charm-monster` Charm Monster: dnd-sheet has a spell named 'Charm Monster'
- `a5e-ag_charm-person` Charm Person: dnd-sheet has a spell named 'Charm Person'
- `a5e-ag_chill-touch` Chill Touch: dnd-sheet has a spell named 'Chill Touch'
- `a5e-ag_circle-of-death` Circle of Death: dnd-sheet has a spell named 'Circle of Death'
- `a5e-ag_clairvoyance` Clairvoyance: dnd-sheet has a spell named 'Clairvoyance'
- `a5e-ag_clone` Clone: dnd-sheet has a spell named 'Clone'
- `a5e-ag_cloudkill` Cloudkill: dnd-sheet has a spell named 'Cloudkill'
- `a5e-ag_color-spray` Color Spray: dnd-sheet has a spell named 'Color Spray'
- `a5e-ag_command` Command: dnd-sheet has a spell named 'Command'
- `a5e-ag_commune` Commune: dnd-sheet has a spell named 'Commune'
- `a5e-ag_commune-with-nature` Commune with Nature: dnd-sheet has a spell named 'Commune with Nature'
- `a5e-ag_comprehend-languages` Comprehend Languages: dnd-sheet has a spell named 'Comprehend Languages'
- `a5e-ag_cone-of-cold` Cone of Cold: dnd-sheet has a spell named 'Cone of Cold'
- `a5e-ag_confusion` Confusion: dnd-sheet has a spell named 'Confusion'
- `a5e-ag_conjure-animals` Conjure Animals: dnd-sheet has a spell named 'Conjure Animals'
- `a5e-ag_conjure-celestial` Conjure Celestial: dnd-sheet has a spell named 'Conjure Celestial'
- `a5e-ag_conjure-elemental` Conjure Elemental: dnd-sheet has a spell named 'Conjure Elemental'
- `a5e-ag_conjure-fey` Conjure Fey: dnd-sheet has a spell named 'Conjure Fey'
- `a5e-ag_conjure-minor-elementals` Conjure Minor Elementals: dnd-sheet has a spell named 'Conjure Minor Elementals'
- `a5e-ag_conjure-woodland-beings` Conjure Woodland Beings: dnd-sheet has a spell named 'Conjure Woodland Beings'
- `a5e-ag_contact-other-plane` Contact Other Plane: dnd-sheet has a spell named 'Contact Other Plane'
- `a5e-ag_contagion` Contagion: dnd-sheet has a spell named 'Contagion'
- `a5e-ag_contingency` Contingency: dnd-sheet has a spell named 'Contingency'
- `a5e-ag_continual-flame` Continual Flame: dnd-sheet has a spell named 'Continual Flame'
- `a5e-ag_control-water` Control Water: dnd-sheet has a spell named 'Control Water'
- `a5e-ag_control-weather` Control Weather: dnd-sheet has a spell named 'Control Weather'
- `a5e-ag_counterspell` Counterspell: dnd-sheet has a spell named 'Counterspell'
- `a5e-ag_create-food-and-water` Create Food and Water: dnd-sheet has a spell named 'Create Food and Water'
- `a5e-ag_create-or-destroy-water` Create or Destroy Water: dnd-sheet has a spell named 'Create or Destroy Water'
- `a5e-ag_create-undead` Create Undead: dnd-sheet has a spell named 'Create Undead'
- `a5e-ag_creation` Creation: dnd-sheet has a spell named 'Creation'
- `a5e-ag_cure-wounds` Cure Wounds: dnd-sheet has a spell named 'Cure Wounds'
- `a5e-ag_dancing-lights` Dancing Lights: dnd-sheet has a spell named 'Dancing Lights'
- `a5e-ag_darkness` Darkness: dnd-sheet has a spell named 'Darkness'
- `a5e-ag_darkvision` Darkvision: dnd-sheet has a spell named 'Darkvision'
- `a5e-ag_daylight` Daylight: dnd-sheet has a spell named 'Daylight'
- `a5e-ag_death-ward` Death Ward: dnd-sheet has a spell named 'Death Ward'
- `a5e-ag_delayed-blast-fireball` Delayed Blast Fireball: dnd-sheet has a spell named 'Delayed Blast Fireball'
- `a5e-ag_demiplane` Demiplane: dnd-sheet has a spell named 'Demiplane'
- `a5e-ag_detect-evil-and-good` Detect Evil and Good: dnd-sheet has a spell named 'Detect Evil and Good'
- `a5e-ag_detect-magic` Detect Magic: dnd-sheet has a spell named 'Detect Magic'
- `a5e-ag_detect-poison-and-disease` Detect Poison and Disease: dnd-sheet has a spell named 'Detect Poison and Disease'
- `a5e-ag_detect-thoughts` Detect Thoughts: dnd-sheet has a spell named 'Detect Thoughts'
- `a5e-ag_dimension-door` Dimension Door: dnd-sheet has a spell named 'Dimension Door'
- `a5e-ag_disguise-self` Disguise Self: dnd-sheet has a spell named 'Disguise Self'
- `a5e-ag_disintegrate` Disintegrate: dnd-sheet has a spell named 'Disintegrate'
- `a5e-ag_dispel-evil-and-good` Dispel Evil and Good: dnd-sheet has a spell named 'Dispel Evil and Good'
- `a5e-ag_dispel-magic` Dispel Magic: dnd-sheet has a spell named 'Dispel Magic'
- `a5e-ag_divination` Divination: dnd-sheet has a spell named 'Divination'
- `a5e-ag_divine-favor` Divine Favor: dnd-sheet has a spell named 'Divine Favor'
- `a5e-ag_divine-word` Divine Word: dnd-sheet has a spell named 'Divine Word'
- `a5e-ag_dominate-beast` Dominate Beast: dnd-sheet has a spell named 'Dominate Beast'
- `a5e-ag_dominate-monster` Dominate Monster: dnd-sheet has a spell named 'Dominate Monster'
- `a5e-ag_dominate-person` Dominate Person: dnd-sheet has a spell named 'Dominate Person'
- `a5e-ag_dream` Dream: dnd-sheet has a spell named 'Dream'
- `a5e-ag_druidcraft` Druidcraft: dnd-sheet has a spell named 'Druidcraft'
- `a5e-ag_earthquake` Earthquake: dnd-sheet has a spell named 'Earthquake'
- `a5e-ag_enhance-ability` Enhance Ability: dnd-sheet has a spell named 'Enhance Ability'
- `a5e-ag_enlargereduce` Enlarge/Reduce: dnd-sheet has a spell named 'Enlarge/Reduce'
- `a5e-ag_entangle` Entangle: dnd-sheet has a spell named 'Entangle'
- `a5e-ag_enthrall` Enthrall: dnd-sheet has a spell named 'Enthrall'
- `a5e-ag_etherealness` Etherealness: dnd-sheet has a spell named 'Etherealness'
- `a5e-ag_expeditious-retreat` Expeditious Retreat: dnd-sheet has a spell named 'Expeditious Retreat'
- `a5e-ag_eyebite` Eyebite: dnd-sheet has a spell named 'Eyebite'
- `a5e-ag_fabricate` Fabricate: dnd-sheet has a spell named 'Fabricate'
- `a5e-ag_faerie-fire` Faerie Fire: dnd-sheet has a spell named 'Faerie Fire'
- `a5e-ag_faithful-hound` Faithful Hound: dnd-sheet has a spell named 'Mordenkainen’s Faithful Hound' (the SRD calls it 'Faithful Hound')
- `a5e-ag_false-life` False Life: dnd-sheet has a spell named 'False Life'
- `a5e-ag_fear` Fear: dnd-sheet has a spell named 'Fear'
- `a5e-ag_feather-fall` Feather Fall: dnd-sheet has a spell named 'Feather Fall'
- `a5e-ag_feeblemind` Feeblemind: dnd-sheet has a spell named 'Feeblemind'
- `a5e-ag_find-familiar` Find Familiar: dnd-sheet has a spell named 'Find Familiar'
- `a5e-ag_find-steed` Find Steed: dnd-sheet has a spell named 'Find Steed'
- `a5e-ag_find-the-path` Find the Path: dnd-sheet has a spell named 'Find the Path'
- `a5e-ag_find-traps` Find Traps: dnd-sheet has a spell named 'Find Traps'
- `a5e-ag_finger-of-death` Finger of Death: dnd-sheet has a spell named 'Finger of Death'
- `a5e-ag_fire-bolt` Fire Bolt: dnd-sheet has a spell named 'Fire Bolt'
- `a5e-ag_fire-shield` Fire Shield: dnd-sheet has a spell named 'Fire Shield'
- `a5e-ag_fire-storm` Fire Storm: dnd-sheet has a spell named 'Fire Storm'
- `a5e-ag_fireball` Fireball: dnd-sheet has a spell named 'Fireball'
- `a5e-ag_flame-blade` Flame Blade: dnd-sheet has a spell named 'Flame Blade'
- `a5e-ag_flame-strike` Flame Strike: dnd-sheet has a spell named 'Flame Strike'
- `a5e-ag_flaming-sphere` Flaming Sphere: dnd-sheet has a spell named 'Flaming Sphere'
- `a5e-ag_flesh-to-stone` Flesh to Stone: dnd-sheet has a spell named 'Flesh to Stone'
- `a5e-ag_floating-disk` Floating Disk: dnd-sheet has a spell named 'Tenser’s Floating Disk' (the SRD calls it 'Floating Disk')
- `a5e-ag_fly` Fly: dnd-sheet has a spell named 'Fly'
- `a5e-ag_fog-cloud` Fog Cloud: dnd-sheet has a spell named 'Fog Cloud'
- `a5e-ag_forbiddance` Forbiddance: dnd-sheet has a spell named 'Forbiddance'
- `a5e-ag_forcecage` Forcecage: dnd-sheet has a spell named 'Forcecage'
- `a5e-ag_foresight` Foresight: dnd-sheet has a spell named 'Foresight'
- `a5e-ag_freedom-of-movement` Freedom of Movement: dnd-sheet has a spell named 'Freedom of Movement'
- `a5e-ag_freezing-sphere` Freezing Sphere: dnd-sheet has a spell named 'Otiluke’s Freezing Sphere' (the SRD calls it 'Freezing Sphere')
- `a5e-ag_friends` Friends: dnd-sheet has a spell named 'Friends'
- `a5e-ag_gaseous-form` Gaseous Form: dnd-sheet has a spell named 'Gaseous Form'
- `a5e-ag_gate` Gate: dnd-sheet has a spell named 'Gate'
- `a5e-ag_geas` Geas: dnd-sheet has a spell named 'Geas'
- `a5e-ag_gentle-repose` Gentle Repose: dnd-sheet has a spell named 'Gentle Repose'
- `a5e-ag_giant-insect` Giant Insect: dnd-sheet has a spell named 'Giant Insect'
- `a5e-ag_glibness` Glibness: dnd-sheet has a spell named 'Glibness'
- `a5e-ag_globe-of-invulnerability` Globe of Invulnerability: dnd-sheet has a spell named 'Globe of Invulnerability'
- `a5e-ag_glyph-of-warding` Glyph of Warding: dnd-sheet has a spell named 'Glyph of Warding'
- `a5e-ag_goodberry` Goodberry: dnd-sheet has a spell named 'Goodberry'
- `a5e-ag_grease` Grease: dnd-sheet has a spell named 'Grease'
- `a5e-ag_greater-invisibility` Greater Invisibility: dnd-sheet has a spell named 'Greater Invisibility'
- `a5e-ag_greater-restoration` Greater Restoration: dnd-sheet has a spell named 'Greater Restoration'
- `a5e-ag_guardian-of-faith` Guardian of Faith: dnd-sheet has a spell named 'Guardian of Faith'
- `a5e-ag_guards-and-wards` Guards and Wards: dnd-sheet has a spell named 'Guards and Wards'
- `a5e-ag_guidance` Guidance: dnd-sheet has a spell named 'Guidance'
- `a5e-ag_guiding-bolt` Guiding Bolt: dnd-sheet has a spell named 'Guiding Bolt'
- `a5e-ag_gust-of-wind` Gust of Wind: dnd-sheet has a spell named 'Gust of Wind'
- `a5e-ag_hallow` Hallow: dnd-sheet has a spell named 'Hallow'
- `a5e-ag_hallucinatory-terrain` Hallucinatory Terrain: dnd-sheet has a spell named 'Hallucinatory Terrain'
- `a5e-ag_harm` Harm: dnd-sheet has a spell named 'Harm'
- `a5e-ag_haste` Haste: dnd-sheet has a spell named 'Haste'
- `a5e-ag_heal` Heal: dnd-sheet has a spell named 'Heal'
- `a5e-ag_healing-word` Healing Word: dnd-sheet has a spell named 'Healing Word'
- `a5e-ag_heat-metal` Heat Metal: dnd-sheet has a spell named 'Heat Metal'
- `a5e-ag_heroes-feast` Heroes' Feast: dnd-sheet has a spell named 'Heroes’ Feast'
- `a5e-ag_heroism` Heroism: dnd-sheet has a spell named 'Heroism'
- `a5e-ag_hideous-laughter` Hideous Laughter: dnd-sheet has a spell named 'Tasha’s Hideous Laughter' (the SRD calls it 'Hideous Laughter')
- `a5e-ag_hold-monster` Hold Monster: dnd-sheet has a spell named 'Hold Monster'
- `a5e-ag_hold-person` Hold Person: dnd-sheet has a spell named 'Hold Person'
- `a5e-ag_holy-aura` Holy Aura: dnd-sheet has a spell named 'Holy Aura'
- `a5e-ag_hypnotic-pattern` Hypnotic Pattern: dnd-sheet has a spell named 'Hypnotic Pattern'
- `a5e-ag_ice-storm` Ice Storm: dnd-sheet has a spell named 'Ice Storm'
- `a5e-ag_identify` Identify: dnd-sheet has a spell named 'Identify'
- `a5e-ag_illusory-script` Illusory Script: dnd-sheet has a spell named 'Illusory Script'
- `a5e-ag_imprisonment` Imprisonment: dnd-sheet has a spell named 'Imprisonment'
- `a5e-ag_incendiary-cloud` Incendiary Cloud: dnd-sheet has a spell named 'Incendiary Cloud'
- `a5e-ag_inflict-wounds` Inflict Wounds: dnd-sheet has a spell named 'Inflict Wounds'
- `a5e-ag_insect-plague` Insect Plague: dnd-sheet has a spell named 'Insect Plague'
- `a5e-ag_instant-summons` Instant Summons: dnd-sheet has a spell named 'Drawmij’s Instant Summons' (the SRD calls it 'Instant Summons')
- `a5e-ag_invisibility` Invisibility: dnd-sheet has a spell named 'Invisibility'
- `a5e-ag_irresistible-dance` Irresistible Dance: dnd-sheet has a spell named 'Otto’s Irresistible Dance' (the SRD calls it 'Irresistible Dance')
- `a5e-ag_jump` Jump: dnd-sheet has a spell named 'Jump'
- `a5e-ag_knock` Knock: dnd-sheet has a spell named 'Knock'
- `a5e-ag_legend-lore` Legend Lore: dnd-sheet has a spell named 'Legend Lore'
- `a5e-ag_lesser-restoration` Lesser Restoration: dnd-sheet has a spell named 'Lesser Restoration'
- `a5e-ag_levitate` Levitate: dnd-sheet has a spell named 'Levitate'
- `a5e-ag_light` Light: dnd-sheet has a spell named 'Light'
- `a5e-ag_lightning-bolt` Lightning Bolt: dnd-sheet has a spell named 'Lightning Bolt'
- `a5e-ag_locate-animals-or-plants` Locate Animals or Plants: dnd-sheet has a spell named 'Locate Animals or Plants'
- `a5e-ag_locate-creature` Locate Creature: dnd-sheet has a spell named 'Locate Creature'
- `a5e-ag_locate-object` Locate Object: dnd-sheet has a spell named 'Locate Object'
- `a5e-ag_longstrider` Longstrider: dnd-sheet has a spell named 'Longstrider'
- `a5e-ag_mage-armor` Mage Armor: dnd-sheet has a spell named 'Mage Armor'
- `a5e-ag_mage-hand` Mage Hand: dnd-sheet has a spell named 'Mage Hand'
- `a5e-ag_magic-circle` Magic Circle: dnd-sheet has a spell named 'Magic Circle'
- `a5e-ag_magic-jar` Magic Jar: dnd-sheet has a spell named 'Magic Jar'
- `a5e-ag_magic-missile` Magic Missile: dnd-sheet has a spell named 'Magic Missile'
- `a5e-ag_magic-mouth` Magic Mouth: dnd-sheet has a spell named 'Magic Mouth'
- `a5e-ag_magic-weapon` Magic Weapon: dnd-sheet has a spell named 'Magic Weapon'
- `a5e-ag_magnificent-mansion` Magnificent Mansion: dnd-sheet has a spell named 'Mordenkainen’s Magnificent Mansion' (the SRD calls it 'Magnificent Mansion')
- `a5e-ag_major-image` Major Image: dnd-sheet has a spell named 'Major Image'
- `a5e-ag_mass-cure-wounds` Mass Cure Wounds: dnd-sheet has a spell named 'Mass Cure Wounds'
- `a5e-ag_mass-heal` Mass Heal: dnd-sheet has a spell named 'Mass Heal'
- `a5e-ag_mass-healing-word` Mass Healing Word: dnd-sheet has a spell named 'Mass Healing Word'
- `a5e-ag_mass-suggestion` Mass Suggestion: dnd-sheet has a spell named 'Mass Suggestion'
- `a5e-ag_maze` Maze: dnd-sheet has a spell named 'Maze'
- `a5e-ag_meld-into-stone` Meld Into Stone: dnd-sheet has a spell named 'Meld into Stone'
- `a5e-ag_mending` Mending: dnd-sheet has a spell named 'Mending'
- `a5e-ag_message` Message: dnd-sheet has a spell named 'Message'
- `a5e-ag_meteor-swarm` Meteor Swarm: dnd-sheet has a spell named 'Meteor Swarm'
- `a5e-ag_mind-blank` Mind Blank: dnd-sheet has a spell named 'Mind Blank'
- `a5e-ag_minor-illusion` Minor Illusion: dnd-sheet has a spell named 'Minor Illusion'
- `a5e-ag_mirage-arcane` Mirage Arcane: dnd-sheet has a spell named 'Mirage Arcane'
- `a5e-ag_mirror-image` Mirror Image: dnd-sheet has a spell named 'Mirror Image'
- `a5e-ag_mislead` Mislead: dnd-sheet has a spell named 'Mislead'
- `a5e-ag_misty-step` Misty Step: dnd-sheet has a spell named 'Misty Step'
- `a5e-ag_modify-memory` Modify Memory: dnd-sheet has a spell named 'Modify Memory'
- `a5e-ag_moonbeam` Moonbeam: dnd-sheet has a spell named 'Moonbeam'
- `a5e-ag_move-earth` Move Earth: dnd-sheet has a spell named 'Move Earth'
- `a5e-ag_nondetection` Nondetection: dnd-sheet has a spell named 'Nondetection'
- `a5e-ag_pass-without-trace` Pass Without Trace: dnd-sheet has a spell named 'Pass without Trace'
- `a5e-ag_passwall` Passwall: dnd-sheet has a spell named 'Passwall'
- `a5e-ag_phantasmal-killer` Phantasmal Killer: dnd-sheet has a spell named 'Phantasmal Killer'
- `a5e-ag_phantom-steed` Phantom Steed: dnd-sheet has a spell named 'Phantom Steed'
- `a5e-ag_planar-ally` Planar Ally: dnd-sheet has a spell named 'Planar Ally'
- `a5e-ag_planar-binding` Planar Binding: dnd-sheet has a spell named 'Planar Binding'
- `a5e-ag_plane-shift` Plane Shift: dnd-sheet has a spell named 'Plane Shift'
- `a5e-ag_plant-growth` Plant Growth: dnd-sheet has a spell named 'Plant Growth'
- `a5e-ag_polymorph` Polymorph: dnd-sheet has a spell named 'Polymorph'
- `a5e-ag_power-word-kill` Power Word Kill: dnd-sheet has a spell named 'Power Word Kill'
- `a5e-ag_power-word-stun` Power Word Stun: dnd-sheet has a spell named 'Power Word Stun'
- `a5e-ag_prayer-of-healing` Prayer of Healing: dnd-sheet has a spell named 'Prayer of Healing'
- `a5e-ag_prestidigitation` Prestidigitation: dnd-sheet has a spell named 'Prestidigitation'
- `a5e-ag_prismatic-spray` Prismatic Spray: dnd-sheet has a spell named 'Prismatic Spray'
- `a5e-ag_prismatic-wall` Prismatic Wall: dnd-sheet has a spell named 'Prismatic Wall'
- `a5e-ag_private-sanctum` Private Sanctum: dnd-sheet has a spell named 'Mordenkainen’s Private Sanctum' (the SRD calls it 'Private Sanctum')
- `a5e-ag_produce-flame` Produce Flame: dnd-sheet has a spell named 'Produce Flame'
- `a5e-ag_programmed-illusion` Programmed Illusion: dnd-sheet has a spell named 'Programmed Illusion'
- `a5e-ag_project-image` Project Image: dnd-sheet has a spell named 'Project Image'
- `a5e-ag_protection-from-energy` Protection from Energy: dnd-sheet has a spell named 'Protection from Energy'
- `a5e-ag_protection-from-evil-and-good` Protection from Evil and Good: dnd-sheet has a spell named 'Protection from Evil and Good'
- `a5e-ag_protection-from-poison` Protection from Poison: dnd-sheet has a spell named 'Protection from Poison'
- `a5e-ag_purify-food-and-drink` Purify Food and Drink: dnd-sheet has a spell named 'Purify Food and Drink'
- `a5e-ag_raise-dead` Raise Dead: dnd-sheet has a spell named 'Raise Dead'
- `a5e-ag_ray-of-enfeeblement` Ray of Enfeeblement: dnd-sheet has a spell named 'Ray of Enfeeblement'
- `a5e-ag_ray-of-frost` Ray of Frost: dnd-sheet has a spell named 'Ray of Frost'
- `a5e-ag_regenerate` Regenerate: dnd-sheet has a spell named 'Regenerate'
- `a5e-ag_reincarnate` Reincarnate: dnd-sheet has a spell named 'Reincarnate'
- `a5e-ag_remove-curse` Remove Curse: dnd-sheet has a spell named 'Remove Curse'
- `a5e-ag_resilient-sphere` Resilient Sphere: dnd-sheet has a spell named 'Otiluke’s Resilient Sphere' (the SRD calls it 'Resilient Sphere')
- `a5e-ag_resistance` Resistance: dnd-sheet has a spell named 'Resistance'
- `a5e-ag_resurrection` Resurrection: dnd-sheet has a spell named 'Resurrection'
- `a5e-ag_reverse-gravity` Reverse Gravity: dnd-sheet has a spell named 'Reverse Gravity'
- `a5e-ag_revivify` Revivify: dnd-sheet has a spell named 'Revivify'
- `a5e-ag_rope-trick` Rope Trick: dnd-sheet has a spell named 'Rope Trick'
- `a5e-ag_sacred-flame` Sacred Flame: dnd-sheet has a spell named 'Sacred Flame'
- `a5e-ag_sanctuary` Sanctuary: dnd-sheet has a spell named 'Sanctuary'
- `a5e-ag_scorching-ray` Scorching Ray: dnd-sheet has a spell named 'Scorching Ray'
- `a5e-ag_scrying` Scrying: dnd-sheet has a spell named 'Scrying'
- `a5e-ag_secret-chest` Secret Chest: dnd-sheet has a spell named 'Leomund’s Secret Chest' (the SRD calls it 'Secret Chest')
- `a5e-ag_see-invisibility` See Invisibility: dnd-sheet has a spell named 'See Invisibility'
- `a5e-ag_seeming` Seeming: dnd-sheet has a spell named 'Seeming'
- `a5e-ag_sending` Sending: dnd-sheet has a spell named 'Sending'
- `a5e-ag_sequester` Sequester: dnd-sheet has a spell named 'Sequester'
- `a5e-ag_shapechange` Shapechange: dnd-sheet has a spell named 'Shapechange'
- `a5e-ag_shatter` Shatter: dnd-sheet has a spell named 'Shatter'
- `a5e-ag_shield` Shield: dnd-sheet has a spell named 'Shield'
- `a5e-ag_shield-of-faith` Shield of Faith: dnd-sheet has a spell named 'Shield of Faith'
- `a5e-ag_shillelagh` Shillelagh: dnd-sheet has a spell named 'Shillelagh'
- `a5e-ag_shocking-grasp` Shocking Grasp: dnd-sheet has a spell named 'Shocking Grasp'
- `a5e-ag_silence` Silence: dnd-sheet has a spell named 'Silence'
- `a5e-ag_silent-image` Silent Image: dnd-sheet has a spell named 'Silent Image'
- `a5e-ag_simulacrum` Simulacrum: dnd-sheet has a spell named 'Simulacrum'
- `a5e-ag_sleep` Sleep: dnd-sheet has a spell named 'Sleep'
- `a5e-ag_sleet-storm` Sleet Storm: dnd-sheet has a spell named 'Sleet Storm'
- `a5e-ag_slow` Slow: dnd-sheet has a spell named 'Slow'
- `a5e-ag_spare-the-dying` Spare the Dying: dnd-sheet has a spell named 'Spare the Dying'
- `a5e-ag_speak-with-animals` Speak with Animals: dnd-sheet has a spell named 'Speak with Animals'
- `a5e-ag_speak-with-dead` Speak with Dead: dnd-sheet has a spell named 'Speak with Dead'
- `a5e-ag_speak-with-plants` Speak with Plants: dnd-sheet has a spell named 'Speak with Plants'
- `a5e-ag_spider-climb` Spider Climb: dnd-sheet has a spell named 'Spider Climb'
- `a5e-ag_spike-growth` Spike Growth: dnd-sheet has a spell named 'Spike Growth'
- `a5e-ag_spirit-guardians` Spirit Guardians: dnd-sheet has a spell named 'Spirit Guardians'
- `a5e-ag_spiritual-weapon` Spiritual Weapon: dnd-sheet has a spell named 'Spiritual Weapon'
- `a5e-ag_stinking-cloud` Stinking Cloud: dnd-sheet has a spell named 'Stinking Cloud'
- `a5e-ag_stone-shape` Stone Shape: dnd-sheet has a spell named 'Stone Shape'
- `a5e-ag_stoneskin` Stoneskin: dnd-sheet has a spell named 'Stoneskin'
- `a5e-ag_storm-of-vengeance` Storm of Vengeance: dnd-sheet has a spell named 'Storm of Vengeance'
- `a5e-ag_suggestion` Suggestion: dnd-sheet has a spell named 'Suggestion'
- `a5e-ag_sunbeam` Sunbeam: dnd-sheet has a spell named 'Sunbeam'
- `a5e-ag_sunburst` Sunburst: dnd-sheet has a spell named 'Sunburst'
- `a5e-ag_symbol` Symbol: dnd-sheet has a spell named 'Symbol'
- `a5e-ag_telekinesis` Telekinesis: dnd-sheet has a spell named 'Telekinesis'
- `a5e-ag_telepathic-bond` Telepathic Bond: dnd-sheet has a spell named 'Rary’s Telepathic Bond' (the SRD calls it 'Telepathic Bond')
- `a5e-ag_teleport` Teleport: dnd-sheet has a spell named 'Teleport'
- `a5e-ag_teleportation-circle` Teleportation Circle: dnd-sheet has a spell named 'Teleportation Circle'
- `a5e-ag_thaumaturgy` Thaumaturgy: dnd-sheet has a spell named 'Thaumaturgy'
- `a5e-ag_thunderwave` Thunderwave: dnd-sheet has a spell named 'Thunderwave'
- `a5e-ag_time-stop` Time Stop: dnd-sheet has a spell named 'Time Stop'
- `a5e-ag_tiny-hut` Tiny Hut: dnd-sheet has a spell named 'Leomund’s Tiny Hut' (the SRD calls it 'Tiny Hut')
- `a5e-ag_tongues` Tongues: dnd-sheet has a spell named 'Tongues'
- `a5e-ag_transport-via-plants` Transport via Plants: dnd-sheet has a spell named 'Transport via Plants'
- `a5e-ag_tree-stride` Tree Stride: dnd-sheet has a spell named 'Tree Stride'
- `a5e-ag_true-polymorph` True Polymorph: dnd-sheet has a spell named 'True Polymorph'
- `a5e-ag_true-resurrection` True Resurrection: dnd-sheet has a spell named 'True Resurrection'
- `a5e-ag_true-seeing` True Seeing: dnd-sheet has a spell named 'True Seeing'
- `a5e-ag_true-strike` True Strike: dnd-sheet has a spell named 'True Strike'
- `a5e-ag_unseen-servant` Unseen Servant: dnd-sheet has a spell named 'Unseen Servant'
- `a5e-ag_vampiric-touch` Vampiric Touch: dnd-sheet has a spell named 'Vampiric Touch'
- `a5e-ag_vicious-mockery` Vicious Mockery: dnd-sheet has a spell named 'Vicious Mockery'
- `a5e-ag_wall-of-fire` Wall of Fire: dnd-sheet has a spell named 'Wall of Fire'
- `a5e-ag_wall-of-force` Wall of Force: dnd-sheet has a spell named 'Wall of Force'
- `a5e-ag_wall-of-ice` Wall of Ice: dnd-sheet has a spell named 'Wall of Ice'
- `a5e-ag_wall-of-stone` Wall of Stone: dnd-sheet has a spell named 'Wall of Stone'
- `a5e-ag_wall-of-thorns` Wall of Thorns: dnd-sheet has a spell named 'Wall of Thorns'
- `a5e-ag_warding-bond` Warding Bond: dnd-sheet has a spell named 'Warding Bond'
- `a5e-ag_water-breathing` Water Breathing: dnd-sheet has a spell named 'Water Breathing'
- `a5e-ag_water-walk` Water Walk: dnd-sheet has a spell named 'Water Walk'
- `a5e-ag_web` Web: dnd-sheet has a spell named 'Web'
- `a5e-ag_weird` Weird: dnd-sheet has a spell named 'Weird'
- `a5e-ag_wind-walk` Wind Walk: dnd-sheet has a spell named 'Wind Walk'
- `a5e-ag_wind-wall` Wind Wall: dnd-sheet has a spell named 'Wind Wall'
- `a5e-ag_wish` Wish: dnd-sheet has a spell named 'Wish'
- `a5e-ag_word-of-recall` Word of Recall: dnd-sheet has a spell named 'Word of Recall'
- `a5e-ag_zone-of-truth` Zone of Truth: dnd-sheet has a spell named 'Zone of Truth'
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

## Held out until the owner decides (3)

### subclass (3)

- `toh_circle-of-bees` Circle of Bees: maps now that `wz_bombardment-of-stings` is taken, but would move the translated records of `subclass/toh-001`…`toh-007` (`.uk.json`) between batches: the owner decides
- `toh_mercy-domain` Mercy Domain: maps now that `wz_bardo` is taken, but would move the translated records of `subclass/toh-001`…`toh-007` (`.uk.json`) between batches: the owner decides
- `toh_portal-domain` Portal Domain: maps now that `wz_pierce-the-veil` is taken, but would move the translated records of `subclass/toh-001`…`toh-007` (`.uk.json`) between batches: the owner decides

## Imported although the name is shared (each keeps its own name) (23)

### spell (8)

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
| a5e-ag | 55 | 0 | 0 | 52 | 3 |
| spells-that-dont-suck | 180 | 180 | 0 | 0 | 0 |
| deepmx | 64 | 55 | 6 | 0 | 3 |
| wz | 43 | 0 | 0 | 43 | 0 |
| kp | 31 | 0 | 0 | 21 | 10 |

### Class words v1 names that are no dnd-sheet class (not taken: 2)

- Anti-Paladin: `deepmx_borrowing`, `deepmx_risen-road`, `deepmx_strength-of-the-underworld`, `kp_delay-passing`, `kp_feed-the-worms`, `kp_wield-soul`
- Herald: `a5e-ag_altered-strike`, `a5e-ag_arcane-muscles`, `a5e-ag_blood-writ-bargain`, `a5e-ag_calculated-retribution`, `a5e-ag_crushing-haymaker`, `a5e-ag_deadweight`, `a5e-ag_force-of-will`, `a5e-ag_mental-grip`, `a5e-ag_wind-up`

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
- deepmx: Not sure.
- wz: Woflgang Baur, others.
- kp: Various

Source text is kept verbatim, its typos and stray characters included (e.g. «modifications:g» in
`spells-that-dont-suck_reanimation`): the translation leaves such slips out rather than translating them.
