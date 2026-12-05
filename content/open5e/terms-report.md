# Терміни: де пакети розходяться з translation/terms-homebrew.yml

Згенеровано `uv run python -m tools.open5e.terms_report` з пакетів `content/open5e/*/*.uk.json` і їхніх `*.en.json`.
Для кожного терміна — написання, які треба замінити, скільки разів вони трапляються і в яких пакетах. Рахуються лише
записи, чий англійський текст містить термін; форма — як у тексті (будь-який відмінок). «Канон» — скільки разів у тих
самих записах уже стоїть канонічне написання. Варіант усередині фрази, яку `context` терміна називає правильною,
не рахується до заміни («лишено за context»). Розділи після «Без розбіжностей» написано вручну
(`translation/terms-report-notes.md`) і описують стан на час написання; лічильники вище — поточні.

## Найбільші розбіжності

Розбіжностей немає: кожен термін стоїть у каноні.

## Без розбіжностей

Терміни таблиці, що в пакетах уже пишуться канонічно (або не трапляються):

aberration — «аберація», beast — «звір», celestial (creature) — «небожитель», construct — «конструкт», dragon — «дракон», elemental — «елементаль», fey — «фея», fiend — «диявол», giant (creature) — «велетень», giant (in beast names: giant spider, giant eagle…) — «гігантський», humanoid — «гуманоїд», monstrosity — «чудовисько», ooze — «слиз», plant (creature) — «рослина», undead — «нежить», devil — «диявол», demon — «демон», shapechanger — «перевертень», swarm — «рій», Tiny — «крихітний», Small — «малий», Medium — «середній», Large — «великий», Huge — «величезний», Gargantuan — «гігантський», Acrobatics — «Акробатика», Animal Handling — «Поводження з тваринами», Arcana — «Магія», Athletics — «Атлетика», Deception — «Обман», History — «Історія», Insight — «Проникливість», Intimidation — «Залякування», Investigation — «Розслідування», Medicine — «Медицина», Nature — «Природа», Perception — «Спостережливість», Performance — «Виступ», Persuasion — «Переконання», Religion — «Релігія», Sleight of Hand — «Спритність рук», Stealth — «Скритність», Survival — «Виживання», Culture — «Культура», Engineering — «Інженерія», Common (language) — «спільна мова», Elvish — «ельфійська», Dwarvish — «дворфська», Infernal — «пекельна», Celestial (language) — «небесна», Draconic — «драконяча», Abyssal — «мова безодні», Sylvan — «лісова», Primordial — «первісна», Giant (language) — «мова велетнів», Goblin (language) — «гоблінська», Orc (language) — «ороча», Undercommon — «підземна», Deep Speech — «глибока мова», Druidic — «друїдська мова», Void Speech — «мова порожнечі», Machine Speech — «машинна мова», Darakhul (language) — «даракхульська», Mushroomfolk (language) — «гриболюдська мова», Erina (language) — «мова еріна», Thieves' Cant — «злодійський жаргон», telepathy; telepathically — «телепатія; телепатично», blinded — «засліплений», charmed — «зачарований», deafened — «оглухлий», exhaustion — «виснаження», fatigue — «стомлення», frightened — «переляканий», grappled — «схоплений», incapacitated — «недієздатний», invisible — «невидимий», paralyzed — «паралізований», petrified — «скам’янілий», poisoned — «отруєний», prone — «збитий з ніг», restrained — «стриманий», stunned — «приголомшений», unconscious — «непритомний», Rage — «Лють», Wild Shape — «Дика форма», Channel Divinity — «Канал божественності», Divine Smite — «Божественна кара», Turn Undead — «Вигнання нежиті», Turning Defiance — «Непокора вигнанню», Rebuke Fey — «Відсіч феям», Retributive Strike — «Відплатний удар», Bardic Inspiration — «Бардівське натхнення», Metamagic — «Метамагія», Ki; ki point — «Кі; очко кі (мн. очки кі)», sorcery points — «очки чарів (одн. очко чарів)», Font of Magic — «Джерело магії», Unarmored Defense — «Оборона без броні», Flurry of Blows — «Шквал ударів», Extra Attack — «Додаткова атака», Lay on Hands — «Накладання рук», Aura of Courage — «Аура відваги», Aura of Protection — «Аура захисту», Divine Sense — «Божественне чуття», Second Wind — «Друге дихання», Action Surge — «Приплив сил», Sneak Attack — «Підступна атака», Favored Enemy — «Улюблений ворог», Fighting Style — «Бойовий стиль», Spellcasting (feature) — «Чарування», Song of Rest — «Пісня відпочинку», Countercharm — «Протичари», Eldritch Invocations — «Містичні виклики», Pact Boon — «Дар угоди», Great Old One (patron) — «Великий Стародавній», Multiattack — «Мультиатака», Bonus Proficiencies; Bonus Proficiency (subclass feature) — «Бонусні володіння; Бонусне володіння», Bonus Cantrip — «Бонусний заговір», <Name> Domain Spells; Circle Spells; Oath Spells; Expanded Spell List — «Закляття домену <Назви>; Закляття кола; Закляття клятви; Розширений список заклять», Divine Strike; Potent Spellcasting — «Божественний удар; Потужне чарування», Sacred Oath — «Священна клятва», Roguish Archetype — «Злодійський архетип», monk (class) — «монах», Martial Arts; Martial Arts die — «Бойові мистецтва; кістка бойових мистецтв», Patient Defense; Step of the Wind; Stunning Strike; Deflect Missiles; Ki-Empowered Strikes — «Терпляча оборона; Крок вітру; Приголомшливий удар; Відбивання снарядів; Удари, наділені кі», Bardic Inspiration die — «кість Бардівського натхнення», Cunning Action — «Хитра дія», Careful Spell; Distant Spell; Empowered Spell; Extended Spell; Heightened Spell; Quickened Spell; Subtle Spell; Twinned Spell; Seeking Spell; Transmuted Spell — «Обережне закляття; Далеке закляття; Посилене закляття; Подовжене закляття; Піднесене закляття; Пришвидшене закляття; Непомітне закляття; Подвоєне закляття; Самонавідне закляття; Перетворене закляття», Pact of the Blade; Pact of the Chain; Pact of the Tome; Pact of the Talisman; pact weapon — «Угода клинка; Угода ланцюга; Угода фоліанта; Угода талісмана; зброя угоди», eldritch (adj.) — «містичний», patron (warlock) — «покровитель», familiar; spellbook — «фамільяр; книга заклять», stat block — «блок характеристик», breath weapon — «зброя подиху», spell slots (gen. pl.) — «комірок заклять (мн. «комірки заклять»)», spells (gen. pl.) — «заклять», spellcasting focus — «осередок чарування», arcane focus — «арканний осередок», druidic focus — «друїдичний осередок», holy symbol — «священний символ», command word — «командне слово», Hit Die / Hit Dice — «кість хітів (мн. кістки хітів)», temporary hit points — «тимчасові хіти», spell save DC — «КС рятівного кидка від закляття», spell attack — «атака закляттям», spellcasting ability — «здібність чарування», spellcaster — «заклинач», cantrip — «заговір», Material Plane — «Матеріальний план», Ethereal Plane — «Ефірний план», Astral Plane — «Астральний план», Lower Planes — «Нижні плани», Plane of Shadow (Shadow Realm; Midgard's Shadowfell) — «План Тіней», ley line — «лей-лінія», willing (creature) — «згодний; незгодний», plane (of existence) — «план (існування)», demiplane — «напівплан», extradimensional space — «позавимірний простір», extraplanar — «позаплановий», Heritage Subrace (Darakhul) — «підвид спадщини», Race Chassis (Gearforged) — «корпус виду», soul gem — «самоцвіт душі», the Void (Midgard) — «Порожнеча», Abyss — «Безодня», abyssal (adj.: abyssal energy, abyssal bile) — «… безодні», heavily obscured — «сильно затемнений», lightly obscured — «слабко затемнений», dim light — «тьмяне світло», bright light — «яскраве світло», darkvision — «темний зір», blindsight — «сліпе чуття», truesight — «істинний зір», tremorsense — «чуття вібрацій», lair action — «дія лігва», legendary action — «легендарна дія», legendary resistance — «легендарна стійкість», short-term madness — «короткочасне божевілля», long-term madness — «довготривале божевілля», indefinite madness — «безстрокове божевілля», madness — «божевілля», unoccupied space — «вільний простір», line of sight — «лінія видимості», critical hit — «критичний удар», unarmed strike — «беззбройний удар», immunity; immune — «імунітет; має імунітет», resistance — «опір», Magic Resistance (trait) — «Опір магії», vulnerability — «вразливість», nonmagical — «немагічний», Challenge Rating — «показник небезпеки (ПН)», Game Master; GM; Dungeon Master; DM — «майстер», burrow speed — «швидкість риття», climb speed — «швидкість лазіння», fly speed — «швидкість польоту», swim speed — «швидкість плавання», walking speed — «швидкість ходьби», hover — «ширяння (може ширяти)», Dash action — «дія Ривок», Disengage action — «дія Відхід», Dodge action — «дія Ухилення», Help action — «дія Допомога», Hide action — «дія Сховатися», Search action — «дія Пошук», Ready action — «дія Підготовка», Use an Object action — «дія Використати предмет», Attack action — «дія Атака», shove (a creature) — «штовхнути; поштовх», opportunity attack — «атака нагоди», charges (of an item) — «заряди», dawn — «світанок («щодня на світанку»)», spell scroll — «сувій закляття», magic item — «магічний предмет», uncommon (rarity) — «незвичайний», very rare (rarity) — «дуже рідкісний», martial weapon — «військова зброя», simple weapon — «проста зброя», nonmagical weapon attacks / magic weapon — «магічна зброя», Club — «Палиця», Dagger — «Кинджал», Greatclub — «Дворучна палиця», Handaxe — «Ручна сокира», Javelin — «Метальний спис», Light hammer — «Легкий молот», Mace — «Булава», Quarterstaff — «Бойова жердина», Sickle — «Серп», Spear — «Спис», Light crossbow — «Арбалет, легкий», Dart — «Дротик», Shortbow — «Короткий лук», Sling — «Праща», Battleaxe — «Бойова сокира», Flail — «Ціп», Glaive — «Глефа», Greataxe — «Дворучна сокира», Greatsword — «Дворучний меч», Halberd — «Алебарда», Lance — «Спис-ланс», Longsword — «Довгий меч», Maul — «Молот», Morningstar — «Моргенштерн», Pike — «Піка», Rapier — «Рапіра», Scimitar — «Шабля», Shortsword — «Короткий меч», Trident — «Тризуб», War pick — «Бойове кайло», Warhammer — «Бойовий молот», Whip — «Батіг», Blowgun — «Духова трубка», Hand crossbow — «Арбалет, ручний», Heavy crossbow — «Арбалет, важкий», Longbow — «Довгий лук», Net — «Сітка», Padded armor — «Стьобана броня», Leather armor — «Шкіряна броня», Studded leather armor — «Шкіряна броня з заклепками», Hide armor — «Шкура», Chain shirt — «Кольчужна сорочка», Scale mail — «Луската броня», Breastplate — «Кіраса», Half plate — «Напівпанцир», Ring mail — «Кільчаста броня», Chain mail — «Кольчуга», Splint armor — «Пластинчаста броня», Plate armor — «Латна броня», Shield — «Щит», bag of holding — «Сумка зберігання», portable hole — «Портативна діра», potion of healing — «Зілля лікування», mace of disruption — «Булава руйнування», ring of free action — «Перстень вільних дій», ring of resistance — «Перстень опору», ring of djinni summoning — «Перстень виклику джина», ring of elemental command — «Перстень повеління стихіями», boots of the winterlands — «Чоботи зимових країв», chime of opening — «Дзвіночок відмикання», sovereign glue — «Суверенний клей», spell scroll — «Сувій закляття», ioun stone — «Камінь Іоун», healer's kit — «Набір цілителя», thieves' tools — «Злодійські інструменти», smith's tools — «Інструменти коваля», navigator's tools — «Інструменти навігатора», herbalism kit — «Набір травника», poisoner's kit — «Набір отруйника», grappling hook — «Гак-кішка», holy water — «Свята вода», alchemist's fire — «Алхімічний вогонь», antitoxin — «Антитоксин», crystal ball — «Кришталева куля», figurine of wondrous power — «фігурка дивовижної сили», wand of magic missiles — «Паличка магічних снарядів», sailing ship — «Вітрильний корабель», Tome of Beasts — ««Том звірів»», Tome of Beasts 2 — ««Том звірів 2»», Tome of Beasts 3 — ««Том звірів 3»», Creature Codex — ««Кодекс істот»», Deep Magic for 5th Edition — ««Глибока магія для 5-ї редакції»», Deep Magic: Mythos Magic (chapter) — «розділ «Магія міфу»», Midgard Worldbook — ««Світова книга Мідґарду»», Midgard Heroes Handbook — ««Довідник героїв Мідґарду»», Tome of Heroes — ««Том героїв»», Midgard — «Мідґард», Basic Rules — ««Базові правила»», System Reference Document 5.1 (SRD) — «Системний довідник правил 5.1», shabti — «шабті», zombie — «зомбі», skeleton — «скелет», ghost — «привид», specter — «примара», wight — «умертвіє», ghoul — «гуль», ghast — «ґаст», vampire — «вампір», vampire spawn — «породження вампіра», lich — «ліч», golem — «голем», stirge — «стрідж», worg — «варґ», doppelganger — «доппельґанґер», dretch — «дретч», lemure — «лемур», imp — «імп», quasit — «квазіт», mephit — «мефіт», hag — «карга», kobold — «кобольд», goblin — «гоблін», troll — «троль», ogre — «огр», dire wolf — «лютий вовк», winter wolf — «зимовий вовк», hell hound — «пекельний пес», death dog — «пес смерті», phase spider — «фазовий павук», mastiff — «мастиф», rust monster — «іржавий монстр», animated armor — «оживлений обладунок», wyrmling — «дракончик», nightmare (creature) — «кошмар», hydra — «гідра», djinni — «джин», minotaur — «мінотавр», centaur — «кентавр», griffon — «грифон», pegasus — «пегас», cockatrice — «кокатрикс», shadow fey — «тіньові феї», clockwork (adj.) — «механічний», werewolf; wererat; lycanthrope — «вовк-перевертень; щур-перевертень; перевертень», Suggested Characteristics — «Пропоновані характеристики», Suggested Equipment (A5E) — «Пропоноване спорядження», Personality Trait (table) — «Риса характеру», Ideal — «Ідеал», Bond — «Прив’язка», Flaw — «Вада», (Lawful); (Chaotic); (Good); (Evil); (Neutral); (Any) — in Ideal tables — «(Законний); (Хаотичний); (Добрий); (Злий); (Нейтральний); (Будь-який)», Skill Proficiencies — «Володіння навичками», Tool Proficiencies — «Володіння інструментами», Languages — «Мови», Equipment — «Спорядження», Ability Score Increase(s) (A5E) — «Збільшення характеристик», Adventures and Advancement (A5E) — «Пригоди й розвиток», Choice by the book — «Вибір за книгою», Connection and Memento (A5E) — «Зв’язок і пам’ятка», connection (A5E); Connections (table heading) — «зв’язок; Зв’язки <кого>», memento (A5E); Mementos (table heading) — «пам’ятка; Пам’ятки <кого>», d10 (d6, d8) in a table header — «К10 (К6, К8)», lifestyle (poor, moderate, rich, wealthy) — «рівень життя (бідний, помірний, багатий, заможний)», Supply (A5E) — «Припаси», Narrator (A5E) — «Оповідач», Prestige Center (A5E) — «Центр престижу», expertise die — «кість експертизи», NPC; non-player character — «неігровий персонаж», artisan's tools — «інструменти ремісника», leatherworker's tools — «інструменти кожум’яки», gaming set — «ігровий набір», vehicles (land); vehicles (water); land vehicles; water vehicles — «транспорт (наземний); транспорт (водний)», forgery kit — «набір для підробок», disguise kit — «набір для маскування», belt pouch; pouch (containing coins) — «поясний гаманець; гаманець», explorer's pack — «набір дослідника», traveler's clothes; common clothes; fine clothes — «одяг мандрівника; звичайний одяг; вишуканий одяг», Player's Handbook; PHB — ««Книга гравця»», strife (A5E) — «розлад («рівень розладу»)», maneuver DC (A5E) — «КС маневрів», bloodied (A5E) — «закривавлений», mental stress effect (A5E; short-term, long-term) — «ефект психічного стресу (короткочасний, довготривалий)», alignment trait (A5E; the Evil alignment trait) — «особливість світогляду («особливість світогляду «Злий»»)», the Dreaming (A5E plane) — «Сновидіння», the Bleak Gate (A5E plane) — «Похмура брама», Elemental Plane of Air / Fire … (A5E; also «Plane of Fire» — «План Вогню») — «Стихійний план Повітря / Вогню …», Crafting Components: / Crafting Component: (A5E); Unique (uncraftable) — «Компоненти для виготовлення: / Компонент для виготовлення:; Унікальний (не можна виготовити)», patron token (A5E warlock item; base_item) — «знак покровителя (`base_item` «Знак покровителя»)», herald (A5E class) — «герольд», combat maneuver; combat tradition; exertion (A5E) — «бойовий маневр; бойова традиція; напруження», dusk — «сутінки («щодня в сутінки», «до наступних сутінків»)», efreeti; efreet — «іфрит», marid — «марід», dragon turtle — «драконова черепаха», shambling mound — «ходяча купа», archfey — «архіфея», mimic — «мімік», goblinoid — «гобліноїд», A5E weapons: bastard sword; saber; dueling dagger; punching dagger — «півторучний меч; кавалерійська шабля; дуельний кинджал; кинджал-тичок», rattled (A5E) — «збентежений», confused (A5E) — «спантеличений», slowed (A5E) — «сповільнений», weakened (A5E) — «ослаблений», escape DC — «КС вивільнення», halves (A5E spell run-in «Saving Throw:») — «зменшує урон удвічі», Rare: <Name> (A5E rare spell version) — «Рідкісне закляття: <Назва>», Prestige Rating; Prestige bonus (A5E) — «рейтинг престижу; бонус престижу», Destiny (A5E); Destiny features — «Доля; вміння Долі», journey activity (A5E) — «заняття в подорожі», squad (A5E) — «загін», safe haven (A5E rest) — «безпечний притулок», Titanic (A5E swarm size) — «титанічний», Labyrinthine Recall (minotaur trait) — «Лабіринтова пам’ять», Stonecunning (dwarf trait) — «Кам’яна кмітливість», mithral; mithril — «міфрил», A5E weapon properties: vicious; flamboyant — «жорстока; показна», Trials & Treasures (A5E) — ««Випробування й скарби»», blink dog; satyr; sprite; redcap; ankheg; intellect devourer; azer — «мерехтливий пес; сатир; спрайт; червоний ковпак; анкхеґ; пожирач інтелекту; азер».

Варіант лишено за context (слово в іншому значенні): giant (in beast names: giant spider, giant eagle…) — 1×, Small — 3×, Insight — 5×, Perception — 2×, Performance — 6×, restrained — 1×, willing (creature) — 6×, plane (of existence) — 1×, abyssal (adj.: abyssal energy, abyssal bile) — 1×, dim light — 5×, immunity; immune — 1×, resistance — 9×, clockwork (adj.) — 1×, lifestyle (poor, moderate, rich, wealthy) — 2×, vehicles (land); vehicles (water); land vehicles; water vehicles — 2×, belt pouch; pouch (containing coins) — 10×, Spell Glyph (закляття) — 1×.

Закляття пакетів (`spells`) без розбіжностей: 1112 із 1112.

Закляття dnd-sheet (`dnd_spells`) без розбіжностей: 285 із 285.

## Виправлення BRIEF

Таблиця зброї й обладунків у `translation/BRIEF.md` бралася з `ITEM_SRD` (`frontend/src/features/character/uk.ts`),
а шар назв предметів dnd-sheet (`translation/names/items`, `basic-rules-2014/item/<slug>`; так само `uk-items.ts`
`ITEM_NAMES` і тексти предметів dnd-sheet) називає ці предмети інакше. Назви dnd-sheet важать більше, тож у BRIEF
виправлено 15 рядків:

| Англійською | Було в BRIEF | Тепер (dnd-sheet) |
|---|---|---|
| Greatclub | Дубина | Дворучна палиця |
| Javelin | Сулиця | Метальний спис |
| Quarterstaff | Бойовий посох | Бойова жердина |
| Flail | Бойовий ціп | Ціп |
| Lance | Кавалерійський спис | Спис-ланс |
| Maul | Вершляг | Молот |
| Scimitar | Скимитар | Шабля |
| War pick | Клевець | Бойове кайло |
| Padded | Гамбезон | Стьобана броня |
| Studded leather | Шипована шкіра | Шкіряна броня з заклепками |
| Breastplate | Нагрудник | Кіраса |
| Half plate | Напівлати | Напівпанцир |
| Ring mail | Байдана | Кільчаста броня |
| Splint | Бригантина | Пластинчаста броня |
| Plate | Лати | Латна броня |

Інші рядки таблиці збігаються з dnd-sheet. Решта BRIEF (поля, «Часті пастки») з dnd-sheet не розходиться; `martial
weapon` лишається «Військова зброя» (тексти класів dnd-sheet, 21×; «воєнна» — лише підпис у `labels.ts`).

## Перевірка: що змінилося в check.py

`tools/open5e/check.py` більше не скаржиться на число, приклеєне до одиниці в англійському (`100gp`, `10gp`,
`5ft.`), на кістку, приклеєну до слова (`take1d10`, `a5d8`), і на крапку українського скорочення («див.», «напр.»,
«т. д.», «т. ін.», «с.», «хв.», «год.»), яка не закінчує речення. Тож 13 зауважень у `spells-that-dont-suck-001`,
`spells-that-dont-suck-004`, `vom-001` і `deepm-005` зникли.

Кістка в заголовку таблиці (`| D6 |`) тепер рахується (як `d6`) і має відповідник в українській таблиці (`| К6 |`,
`| к20 |`). Два записи обходили стару перевірку словом «Кидок» замість кістки — тепер це зауваження, виправити в
пакетах:

- `spell/deepm-002` `deepm_booster-shot`: заголовок `| Кидок | ЕФЕКТ |` → `| К6 | ЕФЕКТ |`
- `spell/deepm-004` `deepm_curse-of-incompetence`: заголовок `| Кидок | РЕЗУЛЬТАТ |` → `| К4 | РЕЗУЛЬТАТ |`

## Прибирання після застосування таблиці

Після того як таблицю застосували до всіх 54 пакетів, лишки й прогалини таблиці прибрано окремим проходом. Лічильники
вище в цьому звіті показують стан до застосування.

Таблиця (`translation/terms-homebrew.yml`):

- Нове поле `context` (описане в шапці файла): де варіант справді помилка, а де те саме слово правильне в іншому
  значенні. Додано до 23 записів: `sizes.small`, `sizes.gargantuan`, `creature_types.giant-beast-names`,
  `rules.dim-light`, `skills.performance`, `skills.insight`, `skills.perception`, `rules.plane-of-shadow`,
  `rules.spellcaster`, `monsters.specter`, `monsters.ghost`, `creature_types.devil`, `creature_types.fiend`,
  `creature_types.humanoid`, `class_features.ki`, `conditions.frightened`, `conditions.exhaustion`, `conditions.prone`,
  `rules.resistance`, `rules.immunity`, закляття Slither і Spell Glyph, закляття dnd Grease.
- `class_features.ki`: варіант «ци» прибрано (надто коротке слово), «очко ци» лишилося.
- `conditions.prone`: нові варіанти «падає, збитий з ніг» і «збивається з ніг»; правило: falls prone — «падає й стає
  збитим з ніг», is knocked prone — «стає збитим з ніг».
- `rules.immunity`: прикметник immune — «має імунітет до X», не «невразливий до X» (invulnerable — «невразливий»).
- Нові терміни: `rules.legendary-resistance` (legendary resistance — «легендарна стійкість»), `rules.magic-resistance`
  (Magic Resistance — «Опір магії»), `conditions.fatigue` (fatigue — «стомлення»; стан exhaustion — «виснаження»,
  «втома» не вживати), `rules.abyssal-adj` (прикметник abyssal — «… безодні»: «енергія безодні», «жовч безодні»).
- Назви заклять (запис у пакеті й у таблиці; стара назва тепер у `variants`):

| Закляття | Було | Тепер |
|---|---|---|
| `spells-that-dont-suck_conjure-minor-fiends` | Виклик дрібних пекельників | Виклик дрібних дияволів |
| `deepm_comprehend-wild-shape` | Розуміння дикого образу | Розуміння дикої форми |
| `deepm_clockwork-bolt` | Заводний болт | Механічний болт |
| `a5e-ag_infernal-weapon` | Інфернальна зброя | Пекельна зброя |
| `deepm_life-drain` | Висмоктування життя | Викачування життя |
| `deepm_quicken` | Пришвидшення (як `deepm_accelerate`) | Пожвавлення |
| `spells-that-dont-suck_tempest` | Буревій (як `toh_gale`) | Буря |

`spells-that-dont-suck_life-drain` лишається «Висмоктування життя». Таблиця також підхопила три назви, які змінили
агенти: «Масове спутування скакунів», «Емпатія з чудовиськами», «Лик божевілля».

Пакети:

- Назви предметів: уся родина «… of Warding» тепер «… захисту +N», як «Гліф захисту» в dnd (було «оберегу» — хибний
  родовий відмінок від «оберіг» — і «охорони»). «Стяг божественності — глефа / алебарда / спис-ланс / піка» замість
  «Спис-ланс-стяг божественності» тощо (дужки в назві check.py не пропускає: англійську назву сайт додає сам). Також «Ручний /
  Важкий / Легкий арбалет альпініста», «Рапіра / Шабля з листовим клинком», «Сідло заклиначів-кавалеристів», «зілля
  крові троля», «Зілля форми варґа».
- «чаклування» → «чарування» (83: «чаклування», «чаклуванням», «чаклуванню»; «начаклувати / начаклували» →
  «зачарувати / зачарували», як «зачарувати закляття» в dnd).
- falls prone / is knocked prone → «падає й стає збитим з ніг» / «стає збитим з ніг» (38).
- Варіанти термінів, що лишилися після агентів (63), і кілька граматичних помилок («Принадами цієї броні» →
  «Прикрасами», «хіти оберегу» → «хіти оберега»).

## Залишено свідомо

Збіги з варіантами таблиці, які після прибирання лишилися в пакетах, бо там слово правильне (див. `context`):

- humanoid «людиноподібний» — humanoid-shaped: «людиноподібну масу рідкої плоті» (`spell/a5e-ag-001`
  `a5e-ag_lemure-transformation`).
- Small «невеликий» — звичайне small: «невеликий срібний ріг» (`spell/spells-that-dont-suck-001`
  `spells-that-dont-suck_conjure-herald`), «невеликого скупчення» (`item/vom-015` `vom_lifeblood-gear`), «невеликими
  гронами» (small clusters, `species/toh-001` `toh_erina`).
- belt pouch «мішечок» — мішечок з речами, не гаманець з монетами (small pouch), і предмет Pouch (у dnd-sheet
  «Мішечок»): «невеликий мішечок із пером» (`background/tdcs-001` `tdcs_lyceum-student`), «Мішечок землі»
  (`background/a5e-gpg-001` `a5e-gpg_haunted`), «маленький сірий мішечок», «всередину мішечка», «перевернути
  мішечок», «вміст мішечка», «мішечок не можна використати» (`item/vom-015` `vom_lodestone-caltrops`, предмет —
  мішечок із кульками), «маленькі мішечки й циліндри» (`item/vom-014` `vom_kobold-firework`), «до паска чи мішечка»
  (a belt or pouch, `item/vom-015` `vom_lucky-charm-of-the-monkey-king`).
- lifestyle «спосіб життя» — way of life: «ваш спосіб життя — обманювати» (`background/tdcs-001`
  `tdcs_crime-syndicate-member`), «зміни у способі життя» (`background/toh-001` `toh_parfumier`).
- vehicles «наземний / водний транспорт» — опис самого транспорту (ground, waterborne vehicle), не володіння
  (`spell/toh-001` `toh_instant-armored-vehicle`; володіння там же в прозі — «не володіє наземним, водним чи
  повітряним транспортом», канон «транспорт (наземний)» — для переліків володінь).
- Insight «прозріння» — не навичка: «Прозріння свічки» (`spell/deepm-003` `deepm_candles-insight`, назва й 3× у
  тексті), «Закладка містичного прозріння» (`item/vom-005`), «прозріння» (`item/vom-022` `vom_sheeshah-of-revelations`,
  `spell/deepm-008` `deepm_insightful-maneuver`, `spell/toh-001` `toh_battle-mind`).
- Perception «сприйняття» — не навичка: «Звірине сприйняття» (`spell/spells-that-dont-suck-001`), «сприйняття»
  (`spell/deepm-004` `deepm_curse-of-dust`, `spell/deepm-007` `deepm_going-in-circles`,
  `spell/spells-that-dont-suck-003` `spells-that-dont-suck_hallucination`).
- Performance «майстерність» — proficiency/expertise: «володієте майстерністю в навичці Виступ» (`item/vom-008`
  `vom_dancing-floret`), риси «Майстерність з арбалетом», «Майстерність у важкій броні» (`feat/a5e-ag-001`) тощо.
- frightened «налякати» — дієслово, як у dnd: `item/vom-014` `vom_kobold-firework`, `item/vom-019`
  `vom_ring-of-lights-comfort`, `item/vom-020` `vom_rod-of-swarming-skulls`, `vom_rowdys-club`.
- restrained «скута шарами льоду» — опис (locked down by sheets of ice), стан «стримана» стоїть поруч
  (`spell/spells-that-dont-suck-003` `spells-that-dont-suck_mass-freeze`).
- plane «площина» — геометрична: «сяючу площину сили у формі меча» (`spell/spells-that-dont-suck-001`
  `spells-that-dont-suck_arcanists-sword`).
- dim light «сутінки» — усі в пакетах означають dusk («до наступних сутінків», «щодня на сутінках»): `item/vom-004`,
  `vom-006`, `vom-007`, `vom-009`, `vom-011`, `vom-020`, `vom-023` та ін.
- resistance «стійкість» — «легендарну стійкість» (`spell/deepm-008` `deepm_legend-killer`, новий термін), «Внутрішня
  стійкість» (resilience, `feat/toh-001`), «Гнила стійкість», «Стійкість нежиті» (Undead Fortitude,
  `spell/spells-that-dont-suck-001` `spells-that-dont-suck_corpse-puppets`, `spell/spells-that-dont-suck-004`
  `spells-that-dont-suck_reanimation`, `spells-that-dont-suck_reanimation-greater`), «тимчасово змінити й знизити
  стійкість істоти» (fortitude, `subclass/tdcs-001` `tdcs_way-of-the-cerulean-spirit`), «не порушуючи їхньої стійкості» (without
  destabilizing it, `spell/spells-that-dont-suck-002` `spells-that-dont-suck_form-of-stone`).
- immunity «невразливий» — invulnerable: `spell/deepm-004` `deepm_daggerhawk`, `spell/spells-that-dont-suck-004`
  `spells-that-dont-suck_spectral-champion`.
- giant / Gargantuan «велетенський» — описи: «велетенської бойової сокири» (oversized, `item/vom-006`
  `vom_chieftains-axe`), «велетенськими тіньовими іклами» (`spell/deepm-004` `deepm_dark-maw`), «Велетенські лапи»
  (oversized, `spell/toh-002` `toh_oversized-paws`).
- spellcaster «чарівник» — wizard: `item/vom-013` `vom_honey-of-the-warped-wildflowers`, `item/vom-014`
  `vom_justicars-mask`, `item/vom-020` `vom_rod-of-the-disciplinarian`.
- specter «привид» — ghost чи ілюзорний привид (`spell/deepm-005` `deepm_emanation-of-yoth`,
  `spell/spells-that-dont-suck-003` `spells-that-dont-suck_hallucination` та ін.); «спектральний», «спектр» — spectral
  і кольори (`item/vom-005`, `vom-019`, `vom-023`).
- lightly obscured «затьмарюють» — дієслово про зір: «слабко затьмарюють зір пілота» (`item/vom-010`
  `vom_figurehead-of-prowess`).
- Slither «ковзання» — skating і glide: «Зілля ковзання», «Сандалі піщаного ковзання», «Кам’яне ковзання», «Зимове
  ковзання», «ковзани» (`item/vom-018`, `vom-021`, `vom-024`, `spell/deepm-006`, `spell/deepm-013`).
- Grease «жир» — прикметник «жирний» (`item/vom-002`, `vom-012`, `vom-017`, `vom-022`).
- Spell Glyph «чарівне накреслення» — загальне a spell glyph (`spell/spells-that-dont-suck-001`
  `spells-that-dont-suck_detect-hazards`).
- «Висмоктування життя» примари — вміння specter (Life Drain), не закляття (`spell/deepm-006` `deepm_gird-the-spirit`).
- «чакл…» — «розчаклування» (disenchantment, `spell/deepm-005` `deepm_doom-of-disenchantment`), «чаклун» (warlock,
  `feat/a5e-ag-001`, `feat/a5e-ag-002`).
- «збиває з ніг або валить будь-які предмети» — активне дієслово про істот і предмети (`item/vom-017` `vom_ogres-pot`).
- Назви на основі зброї й обладунків: «Спис-руйнівник» (Breaker Lance, основа «Спис-ланс»), «Спис-кровопивця»,
  «Спис-гризун» — природні назви без повної назви основи; «Шкіряна броня з заклепками ціни крові / могильного оберега /
  захисту +N» — назву основи не розриваємо, щоб термін лишався впізнаваним.
- clockwork «заводний» — Winding Key «Заводний ключ» (`spell/deepmx-002` `deepmx_winding-key`): winding, ключ, що
  заводить механізм, а не clockwork.

## Хвиля Kobold Press (deepmx, kp, wz) і toh-008

- Новий термін `rules.ley-line`: ley line — «лей-лінія» (у похідних і назвах — «лей-»), варіант «лінія сили»;
  `subclass/toh-005` `toh_rifthopper` виправлено («з лей-лініями», «лей-ліній»).
- Fortitude saving throw (`spell/wz-001` `wz_remove-insulation`) — помилка джерела (у 5e такого рятівного кидка немає):
  «рятівний кидок Статури», як Constitution saving throw у dnd.
- Таблиця `spells` доповнена 138 закляттями deepmx, kp і wz.

## Хвиля заклять A5E (a5e-ag-003…006, a5e-ddg-001, a5e-gpg-001)

- Одне формулювання рядків на початку заклять A5E (`rules.save-halves`, `context`): «**Рятівний кидок:** Спритність
  зменшує урон удвічі» (було ще «уполовинює», «зменшує вдвічі», «вдвічі зменшує урон»), «… зменшує урон удвічі й
  скасовує стан «засліплений»», «X скасовує», «Особливий»; області — «Сфера радіусом N футів» (і для «N-foot sphere»),
  «Куб зі стороною N футів», «Конус N футів», «Квадрат N футів», «Радіус N футів», «Циліндр радіусом … і заввишки …»,
  «Лінія завдовжки … і завширшки …», як тексти заклять dnd; «**Ціль:** На себе».
- Нові терміни: rattled «збентежений», confused (A5E) «спантеличений», slowed «сповільнений», weakened «ослаблений»,
  escape DC «КС вивільнення», Rare «Рідкісне закляття: …», Prestige «рейтинг / бонус престижу», Destiny «Доля»,
  journey activity «заняття в подорожі», squad «загін», safe haven «безпечний притулок», Titanic «титанічний»,
  Labyrinthine Recall «Лабіринтова пам’ять», Stonecunning «Кам’яна кмітливість» (dnd; було «Знання каменю»), mithral
  «міфрил» (dnd, варіант «мітрил»: `item/vom-011`, `vom-014`, `a5e-gpg-001` виправлено), властивості зброї A5E vicious /
  flamboyant «Жорстока» / «Показна», «Випробування й скарби», істоти заклять виклику (мерехтливий пес, сатир, спрайт,
  червоний ковпак, анкхеґ, пожирач інтелекту, азер).
- Блоки характеристик: заголовок таблиці `| СИЛ | СПР | СТА | ІНТ | МУД | ХАР |` (dnd `labels.ts`: МУД), також у
  `spell/spells-that-dont-suck-001`, `004` (було МДР).
- Таблиця `spells` доповнена 137 закляттями a5e-ag-003…006 і a5e-ddg-001; `dnd_spells` — 13 закляттями dnd, які
  називають лише записи «<Назва> (A5E)» (Blade Barrier, Power Word Kill…).
