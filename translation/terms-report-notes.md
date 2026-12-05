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
