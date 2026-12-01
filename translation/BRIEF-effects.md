# Бриф ефектів: пропонувач і рецензент

Записи Open5e (магічні предмети, риси, вміння підкласів і видів) отримують **ефекти** — те, що запис сам кладе на лист
персонажа на dnd.voronin.app: бонуси, КЗ, чуття, опори, володіння, закляття із зарядами, дії, примітки. Модель
ефектів — `docs/superpowers/specs/2026-12-02-granted-effects-analysis.md` §3, контракт —
`contract/effects.schema.json`. Ефекти пропонує розбирач за правилами (`tools.effects.parse`), а доводять до ладу
два **різні** агенти (рішення власника 4):

- **пропонувач** (частина A) доповнює файл розбирача запис за записом;
- **рецензент** (частина B) — інший агент, що не бачив роботи пропонувача, — звіряє кожен запис з англійським текстом
  і пише вердикт. Сам він оверлей не править: виправлення повертаються пропонувачу через контролера.

Тексти, які показує лист (`note`, `action`, `feature`, `advantage.against`, `charges.on_empty`), — українською, за
правилами `translation/BRIEF.md` (глосарій `translation/glossary.uk.yml`, `translation/terms-homebrew.yml`, «ви»,
`’`, жодних русизмів).

## Спільне для обох

### Файли пакета

Усі три лежать поруч у `content/open5e/<kind>/` (`<kind>` — `item`, `feat`, `subclass`, `species`):

| Файл | Що в ньому | Хто змінює |
|---|---|---|
| `<doc>-NNN.en.json` | англійські записи; англійський текст — у `draft.text_uk` і `draft.features[].text_uk` (назва поля історична) | ніхто |
| `<doc>-NNN.uk.json` | ті самі записи українською (переклад хвиль 1–2) | ніхто |
| `<doc>-NNN.effects.json` | оверлей ефектів: спершу вихід розбирача, потім робота пропонувача | лише пропонувач |

Оверлей:

```json
{"notes": ["…"],
 "records": [
  {"source_key": "vom_staff-of-thorns",
   "item_base": {"kind": "weapon", "key": "quarterstaff"},
   "magic_bonus": 1,
   "effects": {"format": 1, "active": "attuned", "charges": {…}, "grants": […], "coverage": "partial"},
   "features": [{"name": "Serpent's Blood", "level": 6, "index": 4, "effects": {…}}],
   "coverage": "partial",
   "notes": ["…"]}]}
```

- `item_base`, `magic_bonus`, `effects` імпорт кладе в `data` чернетки; `features[].effects` — у вміння чернетки
  з номером `index` (позиція у `draft.features`, з 0) і рівнем `level`. `name` — **англійська** назва вміння (її
  звіряє перевірка). `index`, `level` і `name` не змінюйте ніколи.
- `coverage` і `notes` запису — для людей і агентів, імпорт їх не бере. `notes` — англійською, коротко: що лишилося
  текстом і чому. Верхні `notes` файлу (про `{"open5e": …}`) не чіпайте.
- Запис, якого в оверлеї немає, лишається лише текстом. Розбирач пише тільки записи, де щось знайшов.

### Рішення власника, які діють тут

| # | Рішення | Що це означає для ефектів |
|---|---|---|
| 2 | Закляття-баффи й тимчасове не моделюємо | «на 1 годину», «до кінця наступного ходу», зілля, сувої — ніколи не числовий ефект; лише текст (або `action` з текстом) |
| 3 | Частково виражене застосовуємо | Що вдалося виразити — ефектами, решта — текст, `coverage: partial` |
| 4 | Перевіряє окремий агент-рецензент | Кожен запис кожного пакета, без людської вибірки |
| 8 | Настроювання суворо | Предмет з `data.attunement: true` має `effects.active: "attuned"`; ефект не може розширити умову |
| 9 | Умовне — лише приміткою | Умова (крім стану предмета й рівня) → `note` на своєму місці листа або `advantage` з `against` |
| 10–12 | Світанок = тривалий відпочинок; кості відновлення кидає dnd; останній заряд — лише підказка | `recharge.on: "dawn"`, `amount` кістками як у тексті, `on_empty` — текст |
| 15 | Предмет, що змінюється сам, — текст | Тріщини, «−1 КЗ за кожен удар», руйнування — не ефекти |

### Види ефектів (коротко; повністю — специфікація §3.2 і контракт)

`ability`, `armor_class`, `speed`, `sense`, `proficiency`, `defense`, `bonus`, `advantage`, `spell`, `spell_list`,
`action`, `feature`, `note`. Ключі — лише з контракту: види шкоди (`acid … thunder`), стани (`blinded … unconscious`,
`exhaustion`), навички (`sleight_of_hand`), інструменти (`poisoner's kit`), мови, броня й зброя dnd. Переглянути
перелік:

```sh
uv run python -c "from tools.effects.common import proficiency_keys; print(proficiency_keys('tool'))"
uv run python -c "from tools.effects.common import enum; print(enum('damage'), enum('condition'))"
```

`note.place`: `armor_class`, `saving_throws`, `skills`, `speed`, `senses`, `defenses`, `attacks`, `spells`.

## Частина A. Пропонувач

### Вхід і вихід

- Вхід: один пакет — `<doc>-NNN.en.json`, `<doc>-NNN.uk.json` і `<doc>-NNN.effects.json` розбирача (з `notes`).
- Вихід: той самий `<doc>-NNN.effects.json`, доповнений. UTF-8, відступ 2 пробіли, кирилиця як є (не `д`),
  записи в порядку пакета, кінцевий перенос рядка.
- **Розбирач повторно не запускайте**: наявний оверлей він не переписує (пише `exists, not overwritten`), а з
  `--force` переписав би й зітер би вашу роботу.

### Порядок роботи

1. Пройдіть **усі** записи англійського пакета, а не лише ті, що є в оверлеї. Для кожного прочитайте англійський
   текст (і тексти вмінь), відповідний український і запис оверлею з його `notes`.
2. Перевірте кожен ефект розбирача проти англійського речення, з якого він узятий. Правильний — лишіть як є, з його
   `id`. Хибний (не те число, не та ціль, насправді умовний) — виправте або приберіть; `id` прибраного не
   використовуйте вдруге.
3. Додайте те, що правила пропустили (нижче), і запис для того, що розбирач пропустив цілком, якщо в ньому є механіка
   для листа.
4. Поставте `coverage` (блоку `effects`, кожного блоку вміння й запису) і приберіть із `notes` розв’язане.
5. Запустіть перевірку, доки вона не мовчить (розділ «Перевірка»).
6. Коротко звітуйте контролеру (розділ «Звіт»).

### Правила

1. **Кожне число — з англійського тексту запису** (його `text_uk` і тексти його вмінь): `value`, `range`, `dc`,
   `attack`, `max`, `amount`, `cost.charges`, `uses`, `level`, кості, а також кожне число в українських текстах
   ефектів. Своїх чисел не додавайте, не рахуйте («двічі по 1d6» не стає `2d6`). Кількості словами годяться
   («three charges» → 3, «twice» → 2), `uses: 1` слова не потребує («once», «can’t … again until the next dawn»).
   Від’ємне — лише коли в тексті є мінус або «penalty». Рівень ефекту вміння — рівень із тексту або рівень одного з
   вмінь запису. Кості — канонічно: `1d6+4` (не `1d6 + 4`).
2. **Безумовне — числом, умовне — приміткою** (рішення 9). Стан предмета («while wearing / holding / attuned to this
   …») — не умова, це `active`. Рівень («Starting at 6th level») — не умова, це `level`. Усе інше — умова: «against
   undead», «while raging», «in dim light», «when you hit», «if you are below half your hit points», «while flying»,
   вибір варіанта. Умовне стає `note` на місці листа, де гравець його шукатиме, або `advantage` з `against`:
   - «+2 bonus to AC against ranged attacks» → `note`, `place: "armor_class"`;
   - «advantage on saving throws against poison» → `advantage`, `on: "saving_throws"`, `against: "проти отрути"`;
   - «advantage on Wisdom (Perception) checks that rely on smell» → `advantage`, `on: "skill:perception"`,
     `against: "що покладаються на нюх"`;
   - «resistance to fire damage while raging» → `note`, `place: "defenses"`;
   - «when you hit, the target takes an extra 1d6 fire damage» → `note`, `place: "attacks"`.

   Безумовна перевага — `advantage` без `against`; завада — `"disadvantage": true`.
3. **Тимчасове й баффи заклять — не числа** (рішення 2): «for 1 minute», «until the end of your next turn», «for 1
   hour», «the next attack you make». Активоване тимчасове — `action` з текстом (активація, використання, КС), без
   `bonus` / `armor_class` / `advantage`. Зілля (`item_type: potion`) і сувої (`scroll`) — без запису взагалі.
4. **Тексти ефектів — українською, з українського перекладу цього самого запису.** Беріть речення з `.uk.json`
   (можна скоротити до потрібної частини, прибрати вступ «Починаючи з 6-го рівня», почати з назви властивості:
   «Шипастий удар: …»), не перекладайте наново й нічого не додавайте. Терміни — лише з глосарія й
   `terms-homebrew.yml` (урон, а не шкода; «урону холодом»; «рятівний кидок Статури»; «настроювання», а не
   «налаштування»); фути — як в українському тексті («30 футів»), не метри; апостроф `’`. Якщо український текст
   розходиться з глосарієм, у вашому ефекті пишіть за глосарієм і згадайте це у звіті. Межі: `note.text` і
   `on_empty` ≤ 500 знаків, `action.text` / `feature.text` ≤ 4000, `name` ≤ 120, `against` ≤ 200.
   `action.name` / `feature.name` — назва властивості з тексту («Thorned Strike» → «Шипастий удар», як у
   перекладі); якщо назви немає — 2–4 слова з українського тексту («Густий дим»).
5. **Закляття.** dnd — `{"name_en": "…"}` точно так, як dnd пише назву; закляття хвилі 1 (наші homebrew) —
   `{"open5e": "<source_key>"}`. Назва із зірочкою («frostbite*», позначка Deep Magic) — лише хвиля 1. Знайти:

   ```sh
   uv run python -c "from tools.effects.common import spell_index; print(spell_index().ref('freezing sphere'))"
   uv run python -c "from tools.effects.common import spell_index; print(spell_index().ref('frostbite', starred=True))"
   ```

   `None` — закляття немає ні в dnd, ні в хвилі 1: ефекту не робіть, лишіть у `notes`. Ціна: «(3 charges)» →
   `cost: {"charges": 3}`; «once per day / can’t be used again until the next dawn» → `uses: 1, per: "dawn"`;
   «at will» — без ціни. `cost` і `uses` разом — ніколи. КС і атака — **з речення цього закляття**: «using your
   spell save DC» → `"dc": "own"`; «(save DC 15)» → `"dc": 15`; «with an attack bonus of +7» → `"attack": 7`;
   текст мовчить — поля немає. «cast it as a 4th-level spell» → `cast_level: 4`. Кілька заклять на вибір, кожне зі
   своєю ціною, — окремий ефект `spell` на кожне; `choose` — лише коли гравець обирає одне раз і назавжди.
6. **Предмети.**
   - `item_base` — з `data.base_item` чи назви, лише ключі dnd (`armor`: `plate`, `chain mail`…; `shield`:
     `shield`; `weapon`: `longsword`, `quarterstaff`…; `ammunition`: `arrow`, `bolt`…). Бази dnd немає (галаді,
     катана) — `item_base` не ставте.
   - `magic_bonus` 1–3 — лише для бази зброї чи боєприпасу, коли бонус і до атаки, **і** до урону цією зброєю, та
     для броні чи щита, коли «+N bonus to AC» (тоді не `armor_class`). Бонус лише до атаки (не урону), «+1» у назві
     без такого речення, предмет без бази dnd — `magic_bonus` немає, `note` (`attacks` чи `armor_class`) і
     `partial`. «+1 to AC» у плаща чи персня — `armor_class` `mode: "bonus"`.
   - `active`: `data.attunement: true` → `"attuned"` (обов’язково, рішення 8); інакше поля немає (типово
     `equipped`), або `"carried"`, коли текст каже «while it is on your person / you carry it». Ефект свій `active`
     має лише щоб звузити умову, ніколи не розширити.
   - `charges`: `max` — «has N charges»; `recharge.on` — `dawn` (і «at midnight» — теж `dawn`), `dusk`, `short`,
     `long`, `special` (інакше, ніж щодня: «when you kill a creature»), `never` (витратне, без `amount`);
     `amount` — кістки, число або `all` («regains all expended charges»). `on_empty` — що стається з останнім
     зарядом, українською з перекладу («Киньте d20. Якщо випаде 1, …»).
   - Кілька версій в одному тексті («Spearbiter (Uncommon). … (Rare).») — ефектами лише спільне для всіх версій;
     що різниться — текст, `partial`, нотатка лишається.
7. **Вміння підкласів і видів** (`features[]`). Ефекти — у блоці вміння, з його `name` (англійською), `level`,
   `index`. Рівень ефекту не нижчий за рівень вміння; ріст на вищому рівні («increases to 2d8 at 14th level») —
   або окремий ефект з `level: 14`, або одна `note` з обома числами, якщо `level_max` довелося б вигадати.
   Картку вміння з текстом і `uses` лист уже показує, тому:
   - `feature` у блоці вміння не дублюйте; `action` — лише коли вміння дає листу що кинути (атака, КС, урон);
   - не повторюйте те, що вже є в чернетці: `data.subclass_spells` (закляття домену), `features[].uses`,
     `draft.mechanics` виду (розмір, швидкість, характеристики, навички, мови, темний зір, опори);
   - ефектів `active` і `charges` у вмінь немає (лише в предметів).
8. **Риси** — блок `effects` запису (`features` немає). «Increase your Strength or Dexterity score by 1, to a
   maximum of 20» → `{"type": "ability", "mode": "bonus", "value": 1, "cap": 20, "choose": {"count": 1, "from":
   ["str", "dex"]}}`; «You gain proficiency in …» → `proficiency`; використання до відпочинку — `feature` чи
   `action` з `uses` / `per`.
9. **Id.** `<type>-<n>` (`spell_list` → `spell-list-<n>`), унікальні в межах **усього запису** (блок запису й
   блоки всіх його вмінь). Наявні id не змінюються ніколи. Новий ефект отримує наступний вільний номер свого типу
   в записі: є `note-1` у першому вмінні — новий у п’ятому буде `note-2`.
10. **Покриття.** `coverage` має кожен блок `effects` і кожен запис оверлею.
    - `partial`, якщо в тексті лишилося хоч одне: (а) механіка, для якої модель має форму (бонус, КЗ, чуття,
      швидкість, володіння, опір, перевага, закляття, заряди, використання), а ефекту немає; (б) механіка, записана
      лише текстом, бо моделі бракує форми: володіння без ключа dnd, змінна ціна в зарядах («up to 3 charges»),
      кілька версій предмета, бонус лише до атаки, «+N» без бази dnd; (в) умовне без `note` / `against`.
    - `full` — інакше. Активовані властивості в `action` / `feature` з текстом, тимчасове в `action` (рішення 2),
      текст вміння на його картці — не причина для `partial`.
    - Запис `full` лише тоді, коли `full` кожен його блок і нічого з (а)–(в) не лишилося у вміннях без блоку.
    - Блок, де є `charges`, але жоден ефект не має `cost.charges`, — завжди `partial`.
    - `coverage` запису не імпортується: каталог показує «частково» лише за блоками. Тому запис `partial` мусить мати
      блок `partial`. Предмет, де розбирач дав лише `item_base` / `magic_bonus`, а решта лишилася текстом, — або
      блок `effects` з тим, що виражено, і `coverage: partial`, або без `item_base` / `magic_bonus` (лише текст);
      «порожній» ефект заради позначки не вигадуйте. Текст раси поза вміннями, що лишився текстом, — `partial` у
      блоці вміння. Перевірка відмовляє запису, який каталог показав би інакше, ніж каже його `coverage`.
11. **`notes` запису**: приберіть розв’язане; лишіть по рядку на кожне, що лишилося текстом (англійською, коротко,
    чому). У записі `full` нотаток зазвичай немає.

### Що робити з нотатками розбирача

| Нотатка | Що зробити |
|---|---|
| `advantage or disadvantage (left to the agents)` | `advantage` (з `against`, якщо умовна; `disadvantage: true` для завади); тимчасова — текст |
| `what happens when the last charge is spent` | `charges.on_empty` з українського тексту |
| `spell cast with a condition` | стан предмета чи дія — `spell`; справжня умова — `note`, `place: "spells"`, або текст |
| `spell cast without a cost or limit the parser could read` | прочитайте ціну чи ліміт (правило 5); закляття змінює вас на годину — текст |
| `a spell to choose among several` | окремий `spell` на кожне (правило 5) |
| `+N bonus with a condition`, `… with a condition` (опір, імунітет, володіння, швидкість, чуття) | умова — `note` у потрібному `place`; якщо «умова» — лише стан предмета, то звичайний ефект |
| `the name says +N, the text no unconditional bonus` | правило 6: `magic_bonus` лише за реченням про атаку **й** урон (чи КЗ); інакше `note`, `partial` |
| `+N magic bonus but no base item dnd knows` | `magic_bonus` немає; `note`, `partial` |
| `item_base … taken from the name` | звірте базу з назвою й текстом; правильна — нотатку приберіть |
| `charges without a count the parser could read` | число з тексту («3 charges») → `charges.max` |
| `regains charges otherwise than daily` / `at midnight` | `special` / `dawn` — звірте й приберіть нотатку |
| `a sense's range increased` | «if you already have darkvision, its range is extended by 60 feet» — `note`, `place: "senses"` |
| `the text describes several versions of the item` | правило 6, останній пункт |
| `proficiency dnd has no key for` | `note` (`attacks` для зброї, `skills` для інструментів), `partial` |

### Перевірка — обов’язково

З кореня репозиторію:

```sh
uv run python -m tools.effects.check content/open5e/<kind>/<doc>-NNN.effects.json
```

Перевірка зливає оверлей з англійським і українським записом так, як імпорт, і друкує рядок
`<source_key>: <причина>` на кожну проблему: форма контракту (`contract/effects.schema.json`), правила homebrew
(повідомлення українською: однакові id, «Предмет потребує налаштування…», вартість без зарядів, рівень нижчий за
рівень вміння), невідоме закляття, число, якого немає в англійському тексті, вміння не з тим `index` чи назвою.
**Виправляйте, доки код виходу не 0 і жодного рядка без `warning:`.** Кожне `warning:` (`full`, а число тексту
жодним ефектом не сказане) — або виправте, або в звіті поясніть, чому це число не механіка (ціна, вага, характеристики
істоти, назва книжки).

Перевірка не бачить, **чи на своєму місці** число: «КС 15» з іншого речення пройде. Це — робота рецензента й ваша.

### Чого не чіпати

- `.en.json` і `.uk.json` — ні символу (знайдена помилка перекладу — у звіт).
- Інші пакети, їхні оверлеї, `tools/`, `contract/`, `src/`.
- `index`, `level`, `name` вмінь; наявні id; верхні `notes` файлу.
- Не комітьте: коміт робить контролер.

### Звіт контролеру

П’ять–десять рядків: пакет; записів у пакеті / в оверлеї (`full` / `partial`) / лише текстом; скільки ефектів
додано, змінено, прибрано (з id); `warning:`, що лишились, з поясненням; помилки перекладу, які ви бачили; питання.

## Частина B. Рецензент

Ви — **не** той агент, що пропонував ефекти. Ваше завдання — довести, що кожен ефект відповідає англійському тексту,
або показати, де ні.

### Вхід

- `<doc>-NNN.en.json` (англійський текст — у `draft.text_uk` і `draft.features[].text_uk`);
- `<doc>-NNN.uk.json`;
- готовий `<doc>-NNN.effects.json` пропонувача (перевірка вже чиста).

Спершу запустіть `uv run python -m tools.effects.check …` — якщо вона не чиста, вердикт усім записам з
проблемою — `fix` з її рядком. Оверлей ви **не редагуєте** ніколи, навіть одну кому.

### Що перевірити в кожному записі

Пройдіть **кожен запис англійського пакета** (і ті, яких в оверлеї немає). Для кожного ефекту знайдіть англійське
речення, з якого він, і звірте:

1. **Той самий об’єкт**: характеристика (`str`…), вид урону, стан, навичка, мова, інструмент, рух, чуття.
2. **Безумовність**: числовий ефект справді без умови (крім стану предмета й рівня); «while raging», «against»,
   «when you hit», тимчасове («for 1 minute») — має бути `note` / `against` / текст, а не число.
3. **+N на правильну ціль**: `magic_bonus` — лише атака **й** урон цією зброєю (чи КЗ броні/щита); `bonus` —
   правильний `target` (усі рятівні кидки чи один; перевірки чи навичка); `armor_class` `bonus` чи `base`.
4. **Заряди**: `max`; відновлення — коли (`dawn`, `dusk`…) і скільки (`1d6+4`, `all`, число) саме так, як у тексті;
   `on_empty` відповідає реченню про останній заряд.
5. **Закляття**: те саме закляття (назва dnd чи ключ хвилі 1), ціна в зарядах кожного саме його, `uses`/`per`,
   КС і атака — **з речення цього закляття** («using your spell save DC» → `own`), `cast_level`.
6. **База й бонус**: `item_base` — та сама зброя чи броня, що в `data.base_item` і назві; `magic_bonus` — число з
   речення про бонус, а не лише з назви.
7. **Настроювання**: `data.attunement: true` → `active: "attuned"`.
8. **Рівні вмінь**: ефект у правильному вмінні (`index`), рівень не вигаданий.
9. **Українські тексти**: зміст той самий, що в англійському реченні (нічого не додано, не загублено), слова з
   українського перекладу, терміни глосарія, «ви», фути.
10. **Що пропущено**: механіка в тексті, для якої є форма, а ефекту немає (або запису немає взагалі).
11. **Чесне покриття**: `full` лише коли нічого з правила A10 (а)–(в) не лишилося; `partial` там, де справді
    лишилося.

### Вердикти

| Вердикт | Коли | Що далі |
|---|---|---|
| `accept` | Усі ефекти відповідають тексту, нічого не пропущено, покриття чесне. Запис без оверлею — справді лише текст | нічого |
| `fix` | Є конкретна помилка, яку можна виправити за текстом: не те число чи ціль, пропущений ефект, неточний український текст, умовне числом, не той `active` | пропонувач виправляє |
| `downgrade` | Ефект текстом не підкріплений або сумнівно безумовний — прибрати (чи замінити на `note`) і поставити `partial`; або `full` → `partial` | пропонувач прибирає й ставить `partial` |

Кожна причина `fix` / `downgrade` — один рядок: id чи шлях, що не так, що має бути, і англійська цитата, на якій
це стоїть. Нових чисел від себе не пропонуйте: лише числа з тексту. У `accept` причини можуть бути порожні.

### Файл вердикту

`.superpowers/sdd/2026-12-02-effects-migration/reviews/<kind>/<doc>-NNN.review.json` (робоча тека, у git не
потрапляє; другий раунд — `<doc>-NNN.review-2.json`). UTF-8, відступ 2 пробіли:

```json
{"batch": "content/open5e/item/vom-024.effects.json",
 "records": [
  {"source_key": "vom_staff-of-thorns", "verdict": "accept", "reasons": []},
  {"source_key": "<наступний запис пакета>", "verdict": "fix",
   "reasons": ["<id чи шлях>: <що не так, що має бути> — «<англійська цитата>»"]}
 ]}
```

`records` — кожен запис англійського пакета рівно раз, у його порядку. Контролер повертає `fix` і `downgrade`
пропонувачу, а другий раунд рецензії перевіряє лише змінені записи. Звіт контролеру: пакет, скільки `accept` /
`fix` / `downgrade`, найчастіша помилка.

## Приклади

Три записи з реальних пакетів: що дав розбирач, що зробив пропонувач, що сказав рецензент. Оверлеї пройшли
`tools.effects.check` без жодного рядка.

### 1. Посох із зарядами й закляттями (`vom_staff-of-thorns`, `content/open5e/item/vom-024`)

Англійською (`data.base_item: "Quarterstaff"`, `attunement: false`):

> This gnarled and twisted oak staff has numerous thorns growing from its surface. Green vines tightly wind their way
> up along the shaft. The staff can be wielded as a magic quarterstaff that grants a +1 bonus to attack and damage
> rolls made with it. The staff has 10 charges for the following properties. It regains 1d6 + 4 expended charges
> daily at dawn. If you expend the last charge, roll a d20. On a 1, the thorns immediately fall from the staff and it
> becomes a nonmagical quarterstaff. Spells. While holding the staff, you can use an action to expend 1 or more of its
> charges to cast one of the following spells from it, using your spell save DC: barkskin (2 charges), entangle
> (1 charge), speak with plants (3 charges), spike growth (2 charges), or wall of thorns (6 charges). Thorned Strike.
> When you hit with a melee attack using the staff, you can expend up to 3 of its charges. For each charge you expend,
> the target takes an extra 1d6 piercing damage.

Українською (уривок): «… Якщо ви витрачаєте останній заряд, киньте d20. Якщо випаде 1, шипи негайно опадають з
посоха, і він стає немагічною бойовою жердиною. … Шипастий удар. Коли ви влучаєте атакою ближнього бою посохом, ви
можете витратити до 3 його зарядів. За кожен витрачений заряд ціль отримує додатково 1d6 колотого урону.»

Розбирач:

```json
{"source_key": "vom_staff-of-thorns",
 "item_base": {"kind": "weapon", "key": "quarterstaff"}, "magic_bonus": 1,
 "effects": {"format": 1,
  "charges": {"max": 10, "recharge": {"on": "dawn", "amount": "1d6+4"}},
  "grants": [
   {"id": "spell-1", "type": "spell", "spell": {"name_en": "Barkskin"}, "cost": {"charges": 2}, "dc": "own"},
   {"id": "spell-2", "type": "spell", "spell": {"name_en": "Entangle"}, "cost": {"charges": 1}, "dc": "own"},
   {"id": "spell-3", "type": "spell", "spell": {"name_en": "Speak with Plants"}, "cost": {"charges": 3}, "dc": "own"},
   {"id": "spell-4", "type": "spell", "spell": {"name_en": "Spike Growth"}, "cost": {"charges": 2}, "dc": "own"},
   {"id": "spell-5", "type": "spell", "spell": {"name_en": "Wall of Thorns"}, "cost": {"charges": 6}, "dc": "own"}],
  "coverage": "partial"},
 "coverage": "partial",
 "notes": ["what happens when the last charge is spent: «If you expend the last charge, roll a d20.»"]}
```

Пропонувач: усі п’ять заклять, база, бонус і заряди відповідають тексту — лишаються з тими самими id. Додано
`on_empty` з перекладу. «Шипастий удар» спрацьовує, коли ви влучаєте (умова), і коштує змінну кількість зарядів («до
3») — `note` біля атак; лист цих зарядів сам не спише, тому `partial`, і нотатка пояснює чому.

```json
{"source_key": "vom_staff-of-thorns",
 "item_base": {"kind": "weapon", "key": "quarterstaff"}, "magic_bonus": 1,
 "effects": {"format": 1,
  "charges": {"max": 10, "recharge": {"on": "dawn", "amount": "1d6+4"},
   "on_empty": "Киньте d20. Якщо випаде 1, шипи негайно опадають з посоха, і він стає немагічною бойовою жердиною."},
  "grants": [
   {"id": "spell-1", "type": "spell", "spell": {"name_en": "Barkskin"}, "cost": {"charges": 2}, "dc": "own"},
   {"id": "spell-2", "type": "spell", "spell": {"name_en": "Entangle"}, "cost": {"charges": 1}, "dc": "own"},
   {"id": "spell-3", "type": "spell", "spell": {"name_en": "Speak with Plants"}, "cost": {"charges": 3}, "dc": "own"},
   {"id": "spell-4", "type": "spell", "spell": {"name_en": "Spike Growth"}, "cost": {"charges": 2}, "dc": "own"},
   {"id": "spell-5", "type": "spell", "spell": {"name_en": "Wall of Thorns"}, "cost": {"charges": 6}, "dc": "own"},
   {"id": "note-1", "type": "note", "place": "attacks",
    "text": "Шипастий удар: коли ви влучаєте атакою ближнього бою посохом, ви можете витратити до 3 його зарядів. За кожен витрачений заряд ціль отримує додатково 1d6 колотого урону."}],
  "coverage": "partial"},
 "coverage": "partial",
 "notes": ["Thorned Strike spends a variable number of charges (up to 3): a note, the sheet does not deduct them"]}
```

Рецензент:

```json
{"source_key": "vom_staff-of-thorns", "verdict": "accept",
 "reasons": ["magic_bonus 1: «a +1 bonus to attack and damage rolls made with it»; quarterstaff = data.base_item",
             "charges 10, dawn 1d6+4; on_empty = «If you expend the last charge, roll a d20. On a 1, …»",
             "spell-1…5: costs 2/1/3/2/6 as listed, dc own: «using your spell save DC»",
             "note-1: Thorned Strike is on a hit, variable cost: a note and partial are right"]}
```

### 2. Броня +N з опором (`vom_smoking-plate-of-heithmir`, `content/open5e/item/vom-022`)

Англійською (`data.base_item: "Plate"`, `attunement: false`):

> This armor is soot-colored plate with grim dwarf visages on the pauldrons. The pauldrons emit curling smoke and are
> warm to the touch. You gain a +3 bonus to AC and are resistant to cold damage while wearing this armor. In addition,
> when you are struck by an attack while wearing this armor, you can use a reaction to fill a 30-foot cone in front of
> you with dense smoke. The smoke spreads around corners, and its area is heavily obscured. Each creature in the smoke
> when it appears and each creature that ends its turn in the smoke must succeed on a DC 17 Constitution saving throw
> or be poisoned for 1 minute. A wind of at least 20 miles per hour disperses the smoke. Otherwise, the smoke lasts
> for 5 minutes. Once used, this property of the armor can't be used again until the next dawn.

Розбирач:

```json
{"source_key": "vom_smoking-plate-of-heithmir",
 "item_base": {"kind": "armor", "key": "plate"}, "magic_bonus": 3,
 "effects": {"format": 1,
  "grants": [{"id": "defense-1", "type": "defense", "mode": "resistance", "damage": ["cold"]}],
  "coverage": "partial"},
 "coverage": "partial", "notes": []}
```

Пропонувач: «+3 bonus to AC» броні — це `magic_bonus` (не `armor_class`); «while wearing this armor» — стан
предмета, тому опір безумовний; настроювання немає — `active` не ставимо. Дим — реакція раз до світанку з рятівним
кидком: `action` з `save`, `uses`, `per`, текст із перекладу. Отруєння на 1 хвилину лишається в тексті дії
(тимчасове, рішення 2). Більше механіки немає — `full`.

```json
{"source_key": "vom_smoking-plate-of-heithmir",
 "item_base": {"kind": "armor", "key": "plate"}, "magic_bonus": 3,
 "effects": {"format": 1,
  "grants": [
   {"id": "defense-1", "type": "defense", "mode": "resistance", "damage": ["cold"]},
   {"id": "action-1", "type": "action", "name": "Густий дим", "activation": "reaction", "uses": 1, "per": "dawn",
    "range": "конус 30 футів", "save": {"ability": "con", "dc": 17},
    "text": "Коли по вас влучає атака, поки ви носите цю броню, ви можете реакцією заповнити густим димом конус 30 футів перед собою. Дим поширюється за кути, а його зона сильно затемнена. Кожна істота в диму, коли він з’являється, і кожна істота, що закінчує свій хід у диму, мусить успішно пройти рятівний кидок Статури з КС 17, інакше буде отруєна на 1 хвилину. Вітер зі швидкістю щонайменше 20 миль на годину розвіює дим. Інакше дим тримається 5 хвилин."}],
  "coverage": "full"},
 "coverage": "full", "notes": []}
```

Рецензент:

```json
{"source_key": "vom_smoking-plate-of-heithmir", "verdict": "accept",
 "reasons": ["plate = data.base_item; magic_bonus 3: «You gain a +3 bonus to AC … while wearing this armor»",
             "defense-1 cold resistance, unconditional but for wearing (active)",
             "action-1: reaction «when you are struck by an attack», DC 17 Constitution, once per dawn: «can't be used again until the next dawn»; poisoned 1 minute stays text (temporary)",
             "nothing mechanical left: full is honest"]}
```

Якби пропонувач поставив `"dc": 15` (15 у тексті немає — перевірка відмовить) чи `"save": {"ability": "dex", …}`
(перевірка пропустить) — рецензент: `fix`, `"action-1: save ability dex, the text says «a DC 17 Constitution saving
throw»"`.

### 3. Вміння підкласу (`toh_serpent-domain`, `content/open5e/subclass/toh-005`)

Вміння англійською (`index`: назва, рівень):

- 0 Envenomed (1): «When you choose this domain at 1st level, you learn the *poison spray* cantrip. In addition, you
  gain proficiency in the Deception skill, with a poisoner's kit, and with martial weapons that have the Finesse
  property. You can apply poison to a melee weapon or three pieces of ammunition as a bonus action.»
- 1 Ophidian Tongue (1): телепатія зі зміями в межах 100 футів.
- 2 Serpent Domain Spells (1): таблиця заклять — уже в `data.subclass_spells`.
- 3 Channel Divinity: Serpent Stealth (2): «… You and each target have advantage on Dexterity (Stealth) checks for
  10 minutes.»
- 4 Serpent's Blood (6): «Starting at 6th level, you are immune to the poisoned condition and have resistance to
  poison damage.»
- 5 Divine Strike (8): «… Once on each of your turns when you hit a creature with a weapon attack, you can cause the
  attack to deal an extra 1d8 poison damage. When you reach 14th level, the extra damage increases to 2d8.»
- 6 Transformative Molt (17): нова подоба під час відпочинку, реакцією — хіти.

Розбирач:

```json
{"source_key": "toh_serpent-domain",
 "features": [
  {"name": "Envenomed", "level": 1, "index": 0, "effects": {"format": 1, "grants": [
    {"id": "proficiency-1", "type": "proficiency", "category": "skill", "keys": ["deception"]},
    {"id": "proficiency-2", "type": "proficiency", "category": "tool", "keys": ["poisoner's kit"]}],
   "coverage": "partial"}},
  {"name": "Serpent's Blood", "level": 6, "index": 4, "effects": {"format": 1, "grants": [
    {"id": "defense-1", "type": "defense", "mode": "immunity", "conditions": ["poisoned"]},
    {"id": "defense-2", "type": "defense", "mode": "resistance", "damage": ["poison"]}],
   "coverage": "full"}}],
 "coverage": "partial",
 "notes": ["Envenomed (1): proficiency dnd has no key for (with martial weapons that have the Finesse property): «In addition, you gain proficiency in the Deception skill, with a poisoner's kit, and with martial weapons that have the Finesse property.»"]}
```

Пропонувач:

- Envenomed: заговір — `spell` (у `subclass_spells` його немає); військової зброї зі «Спритна» ключем dnd не
  виразити — `note` біля атак, блок і запис `partial`. Отрута бонусною дією нічого не кидає — лишається на картці
  вміння.
- Ophidian Tongue, Serpent Stealth, Transformative Molt — картка вміння вже показує текст, а кидати листу нічого:
  без блоків. Перевага на Скритність на 10 хвилин — тимчасова (рішення 2), не `advantage`.
- Divine Strike — умова «when you hit»: `note` біля атак. Розбити на 1d8 до 13-го й 2d8 з 14-го не можна: `level_max:
  13` у тексті немає (перевірка відмовить), тому одна примітка з обома числами.
- Нові id — наступні вільні в записі: `spell-1`, `note-1` (Envenomed), `note-2` (Divine Strike).

```json
{"source_key": "toh_serpent-domain",
 "features": [
  {"name": "Envenomed", "level": 1, "index": 0, "effects": {"format": 1, "grants": [
    {"id": "proficiency-1", "type": "proficiency", "category": "skill", "keys": ["deception"]},
    {"id": "proficiency-2", "type": "proficiency", "category": "tool", "keys": ["poisoner's kit"]},
    {"id": "spell-1", "type": "spell", "spell": {"name_en": "Poison Spray"}},
    {"id": "note-1", "type": "note", "place": "attacks", "text": "Володіння військовою зброєю з властивістю «Спритна»."}],
   "coverage": "partial"}},
  {"name": "Serpent's Blood", "level": 6, "index": 4, "effects": {"format": 1, "grants": [
    {"id": "defense-1", "type": "defense", "mode": "immunity", "conditions": ["poisoned"]},
    {"id": "defense-2", "type": "defense", "mode": "resistance", "damage": ["poison"]}],
   "coverage": "full"}},
  {"name": "Divine Strike", "level": 8, "index": 5, "effects": {"format": 1, "grants": [
    {"id": "note-2", "type": "note", "place": "attacks",
     "text": "Божественний удар: раз на кожному вашому ході, коли ви влучаєте по істоті атакою зброєю, ви можете змусити атаку завдати додатково 1d8 отруйного урону. Коли ви досягаєте 14-го рівня, додатковий урон зростає до 2d8."}],
   "coverage": "full"}}],
 "coverage": "partial",
 "notes": ["Envenomed (1): proficiency dnd has no key for (martial weapons that have the Finesse property): a note"]}
```

Рецензент, перший раунд — на чернетці, де пропонувач ще мав у вміння 3 `{"id": "advantage-1", "type": "advantage",
"on": "skill:stealth"}`:

```json
{"source_key": "toh_serpent-domain", "verdict": "downgrade",
 "reasons": ["features 3 (Channel Divinity: Serpent Stealth), advantage-1: temporary and chosen targets, «have advantage on Dexterity (Stealth) checks for 10 minutes» — owner's decision 2: remove, leave the text"]}
```

Другий раунд, на оверлеї вище:

```json
{"source_key": "toh_serpent-domain", "verdict": "accept",
 "reasons": ["proficiency-1/-2: «proficiency in the Deception skill, with a poisoner's kit»; note-1: the Finesse weapons dnd has no key for, partial is honest",
             "spell-1: «you learn the poison spray cantrip»",
             "defense-1/-2 at 6: «immune to the poisoned condition and have resistance to poison damage»",
             "note-2 at 8: on a hit (condition), 1d8 and 2d8 at 14th as the text says"]}
```
