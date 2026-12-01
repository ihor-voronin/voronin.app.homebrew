# Бриф перекладача: відкриті матеріали Open5e українською

Ви перекладаєте один пакет англійських записів (закляття, магічні предмети чи риси з відкритих книжок Open5e)
українською для homebrew.voronin.app. Переклад іде на сайт як є, тому він має бути готовим текстом, а не чернеткою.
Пакет закінчено лише тоді, коли перевірка (`check.py`, наприкінці) не знаходить жодного зауваження.

## Що на вході й що на виході

- Вхід: `content/open5e/<kind>/<документ>-NNN.en.json` (`<kind>` — `spell`, `item` чи `feat`). Його не змінюйте.
- Вихід: `content/open5e/<kind>/<документ>-NNN.uk.json` — поруч, з тією самою назвою, лише `.uk.json` замість
  `.en.json`. UTF-8, валідний JSON, `{"records": [...]}`, відступ 2 пробіли, кирилиця як є (не `\u0434`).
- У виході — **ті самі записи, усі до одного**, кожен з тим самим `source_key`. Записи звіряються за `source_key`, не
  за порядком; нових не додавайте, жодного не пропускайте.
- Інших файлів не чіпайте.

### Що в записі перекладати, а що лишити

| Поле | Що робити |
|---|---|
| `source_key`, `kind`, `source` (книжка, автори, ліцензія, посилання) | лишити дослівно |
| `draft.name_en` | лишити дослівно (англійська назва) |
| `draft.name_uk` | українська назва (замість англійської, що там зараз) |
| `draft.text_uk` | український текст (замість англійського) |
| `draft.mechanics`, `draft.features` | лишити дослівно |
| `draft.data`: текстові поля (нижче) | перекласти |
| `draft.data`: решта (числа, `true`/`false`, ключі) | лишити дослівно |

Текстові поля `draft.data`:

- `spell`: `casting_time`, `range`, `components`, `duration`, `at_higher_levels` (рядок або список рядків — список
  лишається списком тієї ж довжини). Не чіпати: `level`, `school`, `ritual`, `concentration`, `classes`.
- `item`: `base_item`, `group`, `cost`, `weight`, `armor_class`, `damage`, `properties`, `stealth`, `strength`.
  Не чіпати: `item_type`, `rarity`, `magical`, `attunement`.
- `feat`: `prerequisite`.

Де в англійському `null`, у перекладі теж `null`.

## Правила

Правила — dnd-sheet (`translation/translation-rules.md`, глосарій `translation/glossary.uk.yml`) плюс кілька
homebrew.

1. **Усе українською.** У назвах і текстах не лишається жодного англійського слова. Скорочення теж українські:
   DC → КС, AC → КЗ, HP → хіти, CR → ПН, GM → майстер, Str 13 → Сила 13, V, S, M → В, С, М (у `components`
   латиниці не буває взагалі). Власні імена — українськими літерами: тверде G — «Ґ» («Ґоліат», «Мідґард»), м’яке —
   «Дж» («Genie» → «Джин»). Латиницею можна лише кістки (`2d6`, `d20`, `d%`), адреси посилань і римську цифру, яка
   є в англійському тексті того самого поля (`type II` → «тип II»).
2. **Звертайтеся до читача на «ви»**: «ви отримуєте», «киньте», «ваш хід».
3. **Перекладайте 1:1, без «покращень»**: нічого не додавайте, не викидайте, не переказуйте, не змінюйте правил. Явні
   помилки джерела (зайвий символ, «modifications:g») просто не переносьте.
4. **Числа, кістки, Markdown — без змін.**
   - Числа ті самі й стільки ж разів, одиниці ті самі: 30 feet → 30 футів (не метри), 3 lb. → 3 фнт., 50 gp → 50 зм
     (sp → ср, cp → мм, ep → ем, pp → пм), 1,000 → 1 000. Порядкові — цифрами: 5th level → 5-го рівня, 3rd → 3-го
     (перевірка порівнює їх за числом: «7-го» замість «3rd» — помилка). Своїх чисел не додавайте.
   - Кістки як є і стільки ж разів: `2d6`, а не «2к6»; `1d8 + 2` → `1d8 + 2`. Лише в заголовку таблиці кістку
     пишіть по-українському: `| D6 | Effect |` → `| К6 | Ефект |` (перевірка рахує `К6` як `d6`); не замінюйте
     її словом («Кидок»).
   - Markdown як є: ті самі абзаци, пункти списку (`- `), рядки таблиць (`| … |`), заголовки, `**жирне**`,
     `*курсив*`. У посиланні `[текст](адреса)` перекладіть текст, адресу лишіть: `[dispel magic](https://…)` →
     `[розвіювання магії](https://…)`. Нічого не додавайте й не прибирайте.
   - Речення: одне англійське — одне українське. Злити чи розбити одне-два можна, пропустити — ні (перевірка
     рахує речення й довжину кожного абзацу).
5. **Жодних дієприкметників на «-уючий/-аючий»**: «сліпуча кара», «чіпка лоза», «вогняна куля», або підрядне речення
   («істота, що летить»). Дієприслівники на «-ючи/-аючи» («починаючи», «використовуючи») — можна.
6. **Sentence case** у назвах: «Кипляча олія», «Ручна сокира лиходія», не «Кипляча Олія». Власні імена — з великої.
7. **Апостроф — типографський `’`** (U+2019): «з’являтися», «пам’ять», не `'` і не `ʼ`.
8. **Терміни — лише з глосарія** (`translation/glossary.uk.yml`, поле `uk`); написання з його `avoid` заборонені.
   **Обов’язкова й таблиця `translation/terms-homebrew.yml`**: канонічні терміни відкритих матеріалів (типи істот,
   розміри, навички, мови, стани, уміння класів, правила, плани, зброя й обладунки, предмети SRD, назви книжок,
   істоти) — поле `uk`, у потрібному відмінку; написання з `variants` заборонені. Там само `spells` — українська назва
   кожного закляття відкритих матеріалів (за `en`): текст, що згадує таке закляття, пише його назву саме так; і
   `dnd_spells` — закляття dnd-sheet, які згадують тексти. Наприклад: command word — «командне слово» (не
   «слово-команда»), fiend — «диявол», monstrosity — «чудовисько», immunity — «імунітет», spellcasting focus —
   «осередок чарування», critical hit — «критичний удар», Tome of Beasts — «Том звірів».
9. **Жодних русизмів**: заборонені написання з `translation/avoid-homebrew.yml` (у будь-якому регістрі): «ячейка»,
   «уровень», «заклинание», «существо», «если», «палочка» (Wand — «паличка»), «-ческий», «-ющий»… і літери ы, э,
   ъ, ё. «Заклинання» — українське слово (incantation), але spell — це «закляття».
10. **Назва, яку dnd-sheet уже має, пишеться як у dnd-sheet** — у `draft.name_uk` і коли текст згадує закляття,
    предмет, рису, клас чи вид:
    - закляття — `translation/names/spells.json` (поле `en` → `name_uk`): *misty step* → «туманний крок»,
      *thaumaturgy* → «чудотворство», *dispel magic* → «розвіювання магії»;
    - риси — `translation/names/feats.json`;
    - предмети — `translation/names/items/names-NN.json`, ключ `id` закінчується англійською назвою через дефіси
      (`…/item/bag-of-holding`): «Паличка зими», «Тисова паличка»; виправлення homebrew, якщо колись будуть, —
      `translation/names-override.yml`, вони важать більше за `names/`;
    - класи, види, підкласи — `translation/names/terms.json` (wizard → маг, cleric → жрець, ranger → слідопит);
    - зброя й обладунки — таблиця нижче.

    У тексті назва закляття — з малої, у потрібному відмінку («закляття туманний крок», «свого туманного кроку»,
    «палаючої сфери»): назва dnd-sheet у будь-якому відмінку не вважається забороненим написанням.
    Розмітку беріть з англійського (було посилання — лишається посилання). Виняток: записи, що лише мають ту саму
    англійську назву, а не є тим самим (`vom_feather-token`, `vom_spider-staff` і пари однойменних заклять з різних
    книжок у `content/open5e/report.md`), отримують власну назву.
11. **`name_uk` — лише українська назва, без дужок**: англійську сайт додає сам.

## Поля заклять і предметів

| Англійською | Українською |
|---|---|
| `1 action`, `1 bonus action` | `1 дія`, `1 бонусна дія` |
| `1 reaction, which you take when …` | `1 реакція, яку ви виконуєте, коли …` |
| `1 minute`, `10 minutes`, `1 hour`, `8 hours` | `1 хвилина`, `10 хвилин`, `1 година`, `8 годин` |
| `Self`, `Touch`, `Sight`, `Unlimited` | `На себе`, `Дотик`, `У полі зору`, `Без обмежень` |
| `60 feet`, `Self (15-foot cone)`, `1 mile` | `60 футів`, `На себе (конус 15 футів)`, `1 миля` |
| `V, S, M (a toy top)` | `В, С, М (дзиґа)` |
| `Instantaneous`, `Until dispelled`, `Special` | `Миттєва`, `Доки не розвіють`, `Особлива` |
| `Concentration, up to 1 minute` | `Концентрація, до 1 хвилини` |
| `simple weapon`, `martial weapon` | `Проста зброя`, `Військова зброя` |
| `light armor`, `medium armor`, `heavy armor` | `Легка броня`, `Середня броня`, `Важка броня` |
| `1d8 slashing` / `piercing` / `bludgeoning` | `1d8 рубаний` / `колотий` / `дробильний` |
| `Finesse, Light, Thrown (range 20/60)` | `Спритна, легка, метальна (дистанція 20/60)` |
| `Versatile (1d10)`, `Two-Handed`, `Heavy`, `Reach` | `Універсальна (1d10)`, `Дворучна`, `Важка`, `Досяжність` |
| `Ammunition`, `Loading`, `Special` | `Боєприпасна`, `Зарядна`, `Особлива` |
| `14 + Dex modifier (max 2)` | `14 + модифікатор Спритності (максимум 2)` |
| `Disadvantage` (stealth), `Str 15` | `Завада`, `Сила 15` |
| `3 lb.`, `50 gp` | `3 фнт.`, `50 зм` |

Зброя й обладунки (`base_item` і в тексті) — як у шарі назв предметів dnd-sheet (`translation/names/items`,
`basic-rules-2014/item/<назва>`; так само `terms-homebrew.yml`, група `weapons_armor`): Club — Палиця, Dagger —
Кинджал, Greatclub — Дворучна палиця, Handaxe — Ручна сокира, Javelin — Метальний спис, Light hammer — Легкий молот,
Mace — Булава, Quarterstaff — Бойова жердина, Sickle — Серп, Spear — Спис, Light crossbow — Арбалет, легкий, Dart —
Дротик, Shortbow — Короткий лук, Sling — Праща, Battleaxe — Бойова сокира, Flail — Ціп, Glaive — Глефа, Greataxe —
Дворучна сокира, Greatsword — Дворучний меч, Halberd — Алебарда, Lance — Спис-ланс, Longsword — Довгий меч, Maul —
Молот, Morningstar — Моргенштерн, Pike — Піка, Rapier — Рапіра, Scimitar — Шабля, Shortsword — Короткий меч,
Trident — Тризуб, War pick — Бойове кайло, Warhammer — Бойовий молот, Whip — Батіг, Blowgun — Духова трубка,
Hand crossbow — Арбалет, ручний, Heavy crossbow — Арбалет, важкий, Longbow — Довгий лук, Net — Сітка; Padded —
Стьобана броня, Leather — Шкіряна броня, Studded leather — Шкіряна броня з заклепками, Hide — Шкура, Chain shirt —
Кольчужна сорочка, Scale mail — Луската броня, Breastplate — Кіраса, Half plate — Напівпанцир, Ring mail — Кільчаста
броня, Chain mail — Кольчуга, Splint — Пластинчаста броня, Plate — Латна броня, Shield — Щит. У звичайному тексті
арбалети — «легкий арбалет», «ручний арбалет», «важкий арбалет».

## Часті пастки

| Англійською | Так (глосарій) | Не так |
|---|---|---|
| saving throw | рятівний кидок («рятівний кидок Мудрості») | кидок порятунку, спасбросок |
| concentration | концентрація («Концентрація, до 1 хвилини») | — |
| spell slot | комірка закляття («комірку 3-го рівня або вище») | слот, ячейка |
| ki; ki points | кі; очки кі («очко кі») — як у dnd | ці, ки |
| sorcery points | очки чарів («очко чарів») — як у dnd | очки чародійства |
| spell; cast a spell | закляття; чарувати закляття | заклинание; «заклинання» — не термін для spell |
| the ability to cast a spell | здатність чарувати закляття | вміння чарувати (уміння — це feature) |
| wand | паличка («чарівна паличка», «Паличка зими») | палочка |
| cantrip | заговір (мн. заговори) | фокус |
| advantage / disadvantage | перевага / завада («маєте заваду на кидки атаки») | помеха, перешкода |
| hit points; temporary hit points | хіти; тимчасові хіти | пункти здоров’я, очки здоров’я |
| Hit Dice | кістки хітів (одн. кість хітів) | хіт-дайси, кубики хітів |
| damage | урон, чоловічий рід («3d8 вогняного урону», «половину урону») | наносить урон → завдає урону |
| damage types | кислотний, дробильний, холодом, вогняний, силовий, блискавкою, некротичний, колотий, отруйний, психічний, променистий, рубаний, громовий («урону холодом», «урону блискавкою») | — |
| bonus action | бонусна дія («бонусною дією») | — |
| reaction | реакція («реакцією») | — |
| ritual | ритуал | — |
| attunement | настроювання («потребує настроювання», «настроєна на предмет істота») | налаштування |
| ability check; attack roll | перевірка характеристики; кидок атаки | перевірка здібності |
| spell attack; melee weapon attack | атака закляттям; атака зброєю ближнього бою | — |
| DC; AC | КС («КС 15»); КЗ, клас захисту | ОС |
| proficiency bonus; spellcasting ability | бонус майстерності; здібність чарування | здатність до чарування |
| short / long rest | короткий / тривалий відпочинок | довгий відпочинок |
| opportunity attack | атака нагоди | атака можливості |
| Challenge Rating | показник небезпеки (ПН) | рейтинг небезпеки, рівень небезпеки |
| creature; target; range | істота; ціль; дистанція («у межах дистанції») | существо |
| difficult terrain; Dash; Disengage; Dodge | складна місцевість; дія Ривок; Відхід; Ухилення | — |
| feat; feature; trait (of a race) | риса; уміння; особливість | — |
| level («5th-level character») | рівень («персонаж 5-го рівня») | уровень |
| charmed, frightened, stunned, prone | зачарований, переляканий, приголомшений, збитий з ніг | причарований, наляканий, оглушений |
| restrained, grappled, incapacitated, exhaustion | стриманий, схоплений, недієздатний, виснаження | — |
| blinded, deafened, invisible, paralyzed, petrified, poisoned, unconscious | засліплений, оглухлий, невидимий, паралізований, скам’янілий, отруєний, непритомний | — |
| Strength, Dexterity, Constitution, Intelligence, Wisdom, Charisma | Сила, Спритність, Статура, Інтелект, Мудрість, Харизма | Витривалість |
| benefits («you gain the following benefits») | вигоди («ви отримуєте такі вигоди») | переваги (це advantage) |
| Darkvision; Truesight; Blindsight | темний зір; істинний зір; сліпе чуття | темнозір |

## Приклади

Три записи з пакетів, переклад, який проходить перевірку. Поля `source_key`, `kind`, `source` і нетекстові поля
`data` тут скорочено (`…`), у файлі вони лишаються повністю.

### Закляття (`deepm_boiling-oil`, `content/open5e/spell/deepm-002.en.json`)

Англійською:

```json
"name_uk": "Boiling Oil",
"name_en": "Boiling Oil",
"text_uk": "You conjure a shallow, 15-foot-radius pool of boiling oil centered on a point within range. The pool is difficult terrain, and any creature that enters the pool or starts its turn there must make a Dexterity saving throw. On a failed save, the creature takes 3d8 fire damage and falls prone. On a successful save, a creature takes half as much damage and doesn’t fall prone.",
"data": {"level": 2, "school": "conjuration", "ritual": false, "concentration": true,
  "casting_time": "1 action", "range": "60 feet", "components": "V, S, M (a vial of oil)",
  "duration": "Concentration, up to 1 minute", "classes": ["sorcerer", "wizard"],
  "at_higher_levels": "When you cast this spell using a spell slot of 3rd level or higher, the damage increases by 1d8 for each slot level above 2nd."}
```

Українською:

```json
"name_uk": "Кипляча олія",
"name_en": "Boiling Oil",
"text_uk": "Ви викликаєте неглибоку калюжу киплячої олії радіусом 15 футів із центром у точці в межах дистанції. Калюжа є складною місцевістю, і кожна істота, яка входить у калюжу або починає в ній свій хід, мусить зробити рятівний кидок Спритності. У разі провалу істота отримує 3d8 вогняного урону й стає збитою з ніг. У разі успіху істота отримує половину урону й не стає збитою з ніг.",
"data": {"level": 2, "school": "conjuration", "ritual": false, "concentration": true,
  "casting_time": "1 дія", "range": "60 футів", "components": "В, С, М (флакон олії)",
  "duration": "Концентрація, до 1 хвилини", "classes": ["sorcerer", "wizard"],
  "at_higher_levels": "Якщо ви чаруєте це закляття, використовуючи комірку закляття 3-го рівня або вище, урон зростає на 1d8 за кожен рівень комірки вище 2-го."}
```

### Магічний предмет (`vom_blackguards-handaxe`, `content/open5e/item/vom-002.en.json`)

Англійською:

```json
"name_uk": "Blackguard's Handaxe",
"name_en": "Blackguard's Handaxe",
"text_uk": "You gain a +1 bonus to attack and damage rolls made with this magic weapon. When you draw this weapon, you can use a bonus action to cast the thaumaturgy spell from it. You can have only one of the spell's effects active at a time when you cast it in this way.",
"data": {"item_type": "weapon", "rarity": "uncommon", "magical": true, "attunement": true,
  "base_item": "Handaxe", "group": "simple weapon", "cost": null, "weight": null, "armor_class": null,
  "damage": "1d6 slashing", "properties": "Light", "stealth": null, "strength": null}
```

Українською (закляття — назвою dnd-sheet, з малої):

```json
"name_uk": "Ручна сокира лиходія",
"name_en": "Blackguard's Handaxe",
"text_uk": "Ви отримуєте бонус +1 до кидків атаки й урону, зроблених цією магічною зброєю. Коли ви виймаєте цю зброю, ви можете бонусною дією зачарувати з неї закляття чудотворство. Коли ви чаруєте закляття так, водночас може діяти лише один його ефект.",
"data": {"item_type": "weapon", "rarity": "uncommon", "magical": true, "attunement": true,
  "base_item": "Ручна сокира", "group": "Проста зброя", "cost": null, "weight": null, "armor_class": null,
  "damage": "1d6 рубаний", "properties": "Легка", "stealth": null, "strength": null}
```

### Риса (`toh_harrier`, `content/open5e/feat/toh-001.en.json`)

Англійською:

```json
"name_uk": "Harrier",
"name_en": "Harrier",
"text_uk": "You have learned to maximize the strategic impact of your misty step. You appear in a flash and, while your foe is disoriented, attack with deadly precision. You gain the following benefits:\n\n- Increase your Strength or Dexterity score by 1, to a maximum of 20.\n- When you use your Shadow Traveler trait or cast misty step, you have advantage on the next attack you make before the end of your turn.",
"data": {"prerequisite": "The Shadow Traveler shadow fey trait or the ability to cast the misty step spell"}
```

Українською (список лишається списком, «benefits» — «вигоди», «in a flash» — «миттю», «the ability to cast» —
«здатність чарувати»):

```json
"name_uk": "Переслідувач",
"name_en": "Harrier",
"text_uk": "Ви навчилися якнайкраще використовувати стратегічний вплив свого туманного кроку. Ви миттю з’являєтеся й, доки ворог дезорієнтований, атакуєте зі смертельною точністю. Ви отримуєте такі вигоди:\n\n- Збільште значення вашої Сили або Спритності на 1, до максимуму 20.\n- Коли ви використовуєте свою особливість «Тіньовий мандрівник» або чаруєте закляття туманний крок, ви маєте перевагу на наступну атаку, яку здійснюєте до кінця свого ходу.",
"data": {"prerequisite": "Особливість тіньових фей «Тіньовий мандрівник» або здатність чарувати закляття туманний крок"}
```

## Перевірка — обов’язково

З кореня репозиторію:

```sh
uv run python -m tools.open5e.check content/open5e/<kind>/<документ>-NNN.uk.json
```

Вона звіряє ваш файл з англійським поруч і друкує кожну проблему рядком `<source_key>: <причина>`: пропущений чи
зайвий запис або поле, змінене нетекстове поле чи `name_en`, порожній текст, загублене, змінене чи зайве число або
кістку (порядкові — за числом), загублене посилання, змінений Markdown (абзаци, списки, таблиці й комірки, `**`,
`*`), слово латиницею, заборонене написання (глосарій або `avoid-homebrew.yml`), не той апостроф, довжину абзацу
поза 60–180 % англійського, пропущені речення, дужки в `name_uk`, назву, що розходиться з dnd-sheet.

**Виправте кожен рядок і запустіть перевірку знову.** Пакет закінчено, лише коли вона пише
`<файл>: записів N, зауважень немає` (код виходу 0). Перевірка не бачить стилю: перечитайте текст як читач, який
грає за цими правилами.
