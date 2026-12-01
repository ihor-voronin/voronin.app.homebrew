# Бриф перекладача, хвиля 2: види й підкласи

Спершу прочитайте `translation/BRIEF.md`: усі його правила діють (вихід поруч як `<документ>-NNN.uk.json`, ті самі
записи за `source_key`, «ви», числа й кубики без змін, `terms-homebrew.yml` обов’язковий, `check.py` без зауважень).
Нижче — лише те, що додає хвиля 2.

## Що в записі перекладати, а що лишити

| Поле | Що робити |
|---|---|
| `source_key`, `kind`, `source`, `parent_key` | лишити дослівно |
| `draft.name_en` | лишити дослівно |
| `draft.name_uk` | українська назва |
| `draft.text_uk` | український текст (опис, абзаци рис `**Назва.** текст`, таблиці заклять — назви заклять українською) |
| `draft.features[].name` | українська назва вміння |
| `draft.features[].text_uk` | український текст вміння |
| `draft.features[].level`, `draft.features[].uses` | лишити дослівно |
| `draft.data` (`class`, `level`, `subclass_spells`, `size`, `speed`, `ability_increases`, `subrace_of`) | лишити дослівно |
| `draft.mechanics` (усі ключі й значення: `dex`, `["medium"]`, `stealth`, `common`, `spear` …) | лишити дослівно |

Заголовків «(N-й рівень)» до вмінь не додавайте: сайт додає їх сам.

## Назви підкласів

Як у dnd-sheet (повний список його назв: `src/homebrew/authoring/domain/dnd_reference.json`, `names.subclass`):

- Домен жерця — лише суть, без слова «домен»: Life Domain → «Життя», Tempest Domain → «Буря». Отже Serpent Domain →
  «Змій», Wind Domain → «Вітер», Blood Domain → «Кров».
- Oath of X → «Клятва X» (Oath of Devotion → «Клятва відданості»).
- College of X → «Колегія X»; Circle of X → «Коло X»; School of X → «Школа X»; Path of X (варвар) → «Шлях X»;
  Way of X (чернець) → «Шлях X».
- Покровителі чаклуна й решта — назва суті без артикля (The Fiend → «Диявол», Hunter → «Мисливець»).
- Назва не може збігатися з назвою dnd-sheet чи іншого підкласу (перевірка `name-clash`). Якщо два підкласи хвилі
  дають однакову назву (Path of the Dragon і Way of the Dragon → «Шлях дракона»), скажіть про це у звіті — контролер
  вирішить; самі нічого не вигадуйте.

## Назви видів

- Види — іменник однини, як у dnd-sheet: «Напіврослик», «Тіфлінґ», «Мінотавр». Нові народи Tome of Heroes —
  транслітерація за правилами `translation-rules.md` (Alseid → «Алсеїд», Erina → «Еріна», Satarre → «Сатарре»,
  Derro → «Дерро»), Catfolk → «Котолюд».
- Підвиди — як у книзі, з великої літери (Malkin → «Малкін», Pantheran → «Пантеран», Far-Touched → «Далекоторкнутий»,
  Uncorrupted → «Незіпсований», Mutated → «Мутант»).
- Мови в тексті — як у глосарії («загальна», «ельфійська», «дварфійська», «підземна»…).

## Перевірка

`uv run python -m tools.open5e.check content/open5e/<kind>/<документ>-NNN.uk.json` — до нуля зауважень. Числа
механіки мають бути в англійському тексті — перекладений текст лишає їх тими самими.
