import type { ReferenceKeys } from "../api/client";

/** `GET /reference/keys` as the server answers it (the pinned effects schema with dnd's labels), for the effects
 * editor's tests. */
export const REFERENCE_KEYS: ReferenceKeys = {
  "abilities": [
    {
      "key": "str",
      "label": "Сила"
    },
    {
      "key": "dex",
      "label": "Спритність"
    },
    {
      "key": "con",
      "label": "Статура"
    },
    {
      "key": "int",
      "label": "Інтелект"
    },
    {
      "key": "wis",
      "label": "Мудрість"
    },
    {
      "key": "cha",
      "label": "Харизма"
    }
  ],
  "skills": [
    {
      "key": "athletics",
      "label": "Атлетика"
    },
    {
      "key": "acrobatics",
      "label": "Акробатика"
    },
    {
      "key": "sleight_of_hand",
      "label": "Спритність рук"
    },
    {
      "key": "stealth",
      "label": "Скритність"
    },
    {
      "key": "arcana",
      "label": "Магія"
    },
    {
      "key": "history",
      "label": "Історія"
    },
    {
      "key": "investigation",
      "label": "Розслідування"
    },
    {
      "key": "nature",
      "label": "Природа"
    },
    {
      "key": "religion",
      "label": "Релігія"
    },
    {
      "key": "culture",
      "label": "Культура"
    },
    {
      "key": "engineering",
      "label": "Інженерія"
    },
    {
      "key": "animal_handling",
      "label": "Поводження з тваринами"
    },
    {
      "key": "insight",
      "label": "Проникливість"
    },
    {
      "key": "medicine",
      "label": "Медицина"
    },
    {
      "key": "perception",
      "label": "Спостережливість"
    },
    {
      "key": "survival",
      "label": "Виживання"
    },
    {
      "key": "deception",
      "label": "Обман"
    },
    {
      "key": "intimidation",
      "label": "Залякування"
    },
    {
      "key": "performance",
      "label": "Виступ"
    },
    {
      "key": "persuasion",
      "label": "Переконання"
    }
  ],
  "damage_types": [
    {
      "key": "acid",
      "label": "кислота"
    },
    {
      "key": "bludgeoning",
      "label": "дробильна"
    },
    {
      "key": "cold",
      "label": "холод"
    },
    {
      "key": "fire",
      "label": "вогонь"
    },
    {
      "key": "force",
      "label": "сила"
    },
    {
      "key": "lightning",
      "label": "блискавка"
    },
    {
      "key": "necrotic",
      "label": "некротична"
    },
    {
      "key": "piercing",
      "label": "колота"
    },
    {
      "key": "poison",
      "label": "отрута"
    },
    {
      "key": "psychic",
      "label": "психічна"
    },
    {
      "key": "radiant",
      "label": "промениста"
    },
    {
      "key": "slashing",
      "label": "рубана"
    },
    {
      "key": "thunder",
      "label": "грім"
    }
  ],
  "conditions": [
    {
      "key": "blinded",
      "label": "засліплений"
    },
    {
      "key": "charmed",
      "label": "зачарований"
    },
    {
      "key": "deafened",
      "label": "оглухлий"
    },
    {
      "key": "exhaustion",
      "label": "виснаження"
    },
    {
      "key": "frightened",
      "label": "переляканий"
    },
    {
      "key": "grappled",
      "label": "схоплений"
    },
    {
      "key": "incapacitated",
      "label": "недієздатний"
    },
    {
      "key": "invisible",
      "label": "невидимий"
    },
    {
      "key": "paralyzed",
      "label": "паралізований"
    },
    {
      "key": "petrified",
      "label": "скам’янілий"
    },
    {
      "key": "poisoned",
      "label": "отруєний"
    },
    {
      "key": "prone",
      "label": "збитий з ніг"
    },
    {
      "key": "restrained",
      "label": "стриманий"
    },
    {
      "key": "stunned",
      "label": "приголомшений"
    },
    {
      "key": "unconscious",
      "label": "непритомний"
    }
  ],
  "senses": [
    {
      "key": "darkvision",
      "label": "темний зір"
    },
    {
      "key": "blindsight",
      "label": "сліпе чуття"
    },
    {
      "key": "tremorsense",
      "label": "відчуття вібрацій"
    },
    {
      "key": "truesight",
      "label": "істинний зір"
    }
  ],
  "movements": [
    {
      "key": "walk",
      "label": "ходьба"
    },
    {
      "key": "fly",
      "label": "політ"
    },
    {
      "key": "swim",
      "label": "плавання"
    },
    {
      "key": "climb",
      "label": "лазіння"
    },
    {
      "key": "burrow",
      "label": "риття"
    }
  ],
  "armor": [
    {
      "key": "light",
      "label": "легка броня"
    },
    {
      "key": "medium",
      "label": "середня броня"
    },
    {
      "key": "heavy",
      "label": "важка броня"
    },
    {
      "key": "shield",
      "label": "щити"
    }
  ],
  "weapons": [
    {
      "key": "simple",
      "label": "проста зброя"
    },
    {
      "key": "martial",
      "label": "воєнна зброя"
    },
    {
      "key": "club",
      "label": "Палиця"
    },
    {
      "key": "dagger",
      "label": "Кинджал"
    },
    {
      "key": "greatclub",
      "label": "Дворучна палиця"
    },
    {
      "key": "handaxe",
      "label": "Ручна сокира"
    },
    {
      "key": "javelin",
      "label": "Метальний спис"
    },
    {
      "key": "light hammer",
      "label": "Легкий молот"
    },
    {
      "key": "mace",
      "label": "Булава"
    },
    {
      "key": "quarterstaff",
      "label": "Бойова жердина"
    },
    {
      "key": "sickle",
      "label": "Серп"
    },
    {
      "key": "spear",
      "label": "Спис"
    },
    {
      "key": "light crossbow",
      "label": "Арбалет, легкий"
    },
    {
      "key": "dart",
      "label": "Дротик"
    },
    {
      "key": "shortbow",
      "label": "Короткий лук"
    },
    {
      "key": "sling",
      "label": "Праща"
    },
    {
      "key": "battleaxe",
      "label": "Бойова сокира"
    },
    {
      "key": "flail",
      "label": "Ціп"
    },
    {
      "key": "glaive",
      "label": "Глефа"
    },
    {
      "key": "greataxe",
      "label": "Дворучна сокира"
    },
    {
      "key": "greatsword",
      "label": "Дворучний меч"
    },
    {
      "key": "halberd",
      "label": "Алебарда"
    },
    {
      "key": "lance",
      "label": "Спис-ланс"
    },
    {
      "key": "longsword",
      "label": "Довгий меч"
    },
    {
      "key": "maul",
      "label": "Молот"
    },
    {
      "key": "morningstar",
      "label": "Моргенштерн"
    },
    {
      "key": "pike",
      "label": "Піка"
    },
    {
      "key": "rapier",
      "label": "Рапіра"
    },
    {
      "key": "scimitar",
      "label": "Шабля"
    },
    {
      "key": "shortsword",
      "label": "Короткий меч"
    },
    {
      "key": "trident",
      "label": "Тризуб"
    },
    {
      "key": "war pick",
      "label": "Бойове кайло"
    },
    {
      "key": "warhammer",
      "label": "Бойовий молот"
    },
    {
      "key": "whip",
      "label": "Батіг"
    },
    {
      "key": "blowgun",
      "label": "Духова трубка"
    },
    {
      "key": "hand crossbow",
      "label": "Арбалет, ручний"
    },
    {
      "key": "heavy crossbow",
      "label": "Арбалет, важкий"
    },
    {
      "key": "longbow",
      "label": "Довгий лук"
    },
    {
      "key": "net",
      "label": "Сітка"
    }
  ],
  "tools": [
    {
      "key": "alchemist's supplies",
      "label": "приладдя алхіміка"
    },
    {
      "key": "brewer's supplies",
      "label": "приладдя пивовара"
    },
    {
      "key": "calligrapher's supplies",
      "label": "приладдя каліграфа"
    },
    {
      "key": "carpenter's tools",
      "label": "інструменти теслі"
    },
    {
      "key": "cartographer's tools",
      "label": "інструменти картографа"
    },
    {
      "key": "cobbler's tools",
      "label": "інструменти шевця"
    },
    {
      "key": "cook's utensils",
      "label": "кухонне приладдя"
    },
    {
      "key": "glassblower's tools",
      "label": "інструменти склодува"
    },
    {
      "key": "jeweler's tools",
      "label": "інструменти ювеліра"
    },
    {
      "key": "leatherworker's tools",
      "label": "інструменти кожумʼяки"
    },
    {
      "key": "mason's tools",
      "label": "інструменти муляра"
    },
    {
      "key": "painter's supplies",
      "label": "приладдя художника"
    },
    {
      "key": "potter's tools",
      "label": "інструменти гончара"
    },
    {
      "key": "smith's tools",
      "label": "інструменти коваля"
    },
    {
      "key": "tinker's tools",
      "label": "інструменти майстра"
    },
    {
      "key": "weaver's tools",
      "label": "інструменти ткача"
    },
    {
      "key": "woodcarver's tools",
      "label": "інструменти різьбяра"
    },
    {
      "key": "disguise kit",
      "label": "набір для маскування"
    },
    {
      "key": "forgery kit",
      "label": "набір для підробок"
    },
    {
      "key": "herbalism kit",
      "label": "набір травника"
    },
    {
      "key": "navigator's tools",
      "label": "інструменти навігатора"
    },
    {
      "key": "poisoner's kit",
      "label": "набір отруйника"
    },
    {
      "key": "thieves' tools",
      "label": "злодійські інструменти"
    },
    {
      "key": "vehicles (land)",
      "label": "транспорт (наземний)"
    },
    {
      "key": "vehicles (water)",
      "label": "транспорт (водний)"
    },
    {
      "key": "dice set",
      "label": "набір кісток"
    },
    {
      "key": "dragonchess set",
      "label": "набір драконячих шахів"
    },
    {
      "key": "playing card set",
      "label": "набір гральних карт"
    },
    {
      "key": "three-dragon ante set",
      "label": "набір «Три дракони»"
    },
    {
      "key": "bagpipes",
      "label": "волинка"
    },
    {
      "key": "drum",
      "label": "барабан"
    },
    {
      "key": "dulcimer",
      "label": "цимбали"
    },
    {
      "key": "flute",
      "label": "флейта"
    },
    {
      "key": "horn",
      "label": "ріг"
    },
    {
      "key": "lute",
      "label": "лютня"
    },
    {
      "key": "lyre",
      "label": "ліра"
    },
    {
      "key": "pan flute",
      "label": "сопілка Пана"
    },
    {
      "key": "shawm",
      "label": "шалмей"
    },
    {
      "key": "viol",
      "label": "віола"
    }
  ],
  "languages": [
    {
      "key": "common",
      "label": "спільна"
    },
    {
      "key": "dwarvish",
      "label": "дворфська"
    },
    {
      "key": "elvish",
      "label": "ельфійська"
    },
    {
      "key": "giant",
      "label": "велетнів"
    },
    {
      "key": "gnomish",
      "label": "гномівська"
    },
    {
      "key": "goblin",
      "label": "гоблінська"
    },
    {
      "key": "halfling",
      "label": "напівросликів"
    },
    {
      "key": "orc",
      "label": "ороча"
    },
    {
      "key": "abyssal",
      "label": "безодні"
    },
    {
      "key": "celestial",
      "label": "небесна"
    },
    {
      "key": "draconic",
      "label": "драконяча"
    },
    {
      "key": "deep speech",
      "label": "глибока мова"
    },
    {
      "key": "infernal",
      "label": "пекельна"
    },
    {
      "key": "primordial",
      "label": "первісна"
    },
    {
      "key": "sylvan",
      "label": "лісова"
    },
    {
      "key": "undercommon",
      "label": "підземна"
    },
    {
      "key": "thieves' cant",
      "label": "злодійський жаргон"
    }
  ],
  "note_places": [
    {
      "key": "armor_class",
      "label": "Клас броні"
    },
    {
      "key": "saving_throws",
      "label": "Рятівні кидки"
    },
    {
      "key": "skills",
      "label": "Навички"
    },
    {
      "key": "speed",
      "label": "Швидкість"
    },
    {
      "key": "senses",
      "label": "Чуття"
    },
    {
      "key": "defenses",
      "label": "Захист"
    },
    {
      "key": "attacks",
      "label": "Атаки"
    },
    {
      "key": "spells",
      "label": "Закляття"
    }
  ],
  "item_base": {
    "armor": [
      {
        "key": "padded",
        "label": "Стьобана броня"
      },
      {
        "key": "leather",
        "label": "Шкіряна броня"
      },
      {
        "key": "studded leather",
        "label": "Шкіряна броня з заклепками"
      },
      {
        "key": "hide",
        "label": "Шкура"
      },
      {
        "key": "chain shirt",
        "label": "Кольчужна сорочка"
      },
      {
        "key": "scale mail",
        "label": "Луската броня"
      },
      {
        "key": "breastplate",
        "label": "Кіраса"
      },
      {
        "key": "half plate",
        "label": "Напівпанцир"
      },
      {
        "key": "ring mail",
        "label": "Кільчаста броня"
      },
      {
        "key": "chain mail",
        "label": "Кольчуга"
      },
      {
        "key": "splint",
        "label": "Пластинчаста броня"
      },
      {
        "key": "plate",
        "label": "Латна броня"
      }
    ],
    "shield": [
      {
        "key": "shield",
        "label": "Щит"
      }
    ],
    "weapon": [
      {
        "key": "club",
        "label": "Палиця"
      },
      {
        "key": "dagger",
        "label": "Кинджал"
      },
      {
        "key": "greatclub",
        "label": "Дворучна палиця"
      },
      {
        "key": "handaxe",
        "label": "Ручна сокира"
      },
      {
        "key": "javelin",
        "label": "Метальний спис"
      },
      {
        "key": "light hammer",
        "label": "Легкий молот"
      },
      {
        "key": "mace",
        "label": "Булава"
      },
      {
        "key": "quarterstaff",
        "label": "Бойова жердина"
      },
      {
        "key": "sickle",
        "label": "Серп"
      },
      {
        "key": "spear",
        "label": "Спис"
      },
      {
        "key": "light crossbow",
        "label": "Арбалет, легкий"
      },
      {
        "key": "dart",
        "label": "Дротик"
      },
      {
        "key": "shortbow",
        "label": "Короткий лук"
      },
      {
        "key": "sling",
        "label": "Праща"
      },
      {
        "key": "battleaxe",
        "label": "Бойова сокира"
      },
      {
        "key": "flail",
        "label": "Ціп"
      },
      {
        "key": "glaive",
        "label": "Глефа"
      },
      {
        "key": "greataxe",
        "label": "Дворучна сокира"
      },
      {
        "key": "greatsword",
        "label": "Дворучний меч"
      },
      {
        "key": "halberd",
        "label": "Алебарда"
      },
      {
        "key": "lance",
        "label": "Спис-ланс"
      },
      {
        "key": "longsword",
        "label": "Довгий меч"
      },
      {
        "key": "maul",
        "label": "Молот"
      },
      {
        "key": "morningstar",
        "label": "Моргенштерн"
      },
      {
        "key": "pike",
        "label": "Піка"
      },
      {
        "key": "rapier",
        "label": "Рапіра"
      },
      {
        "key": "scimitar",
        "label": "Шабля"
      },
      {
        "key": "shortsword",
        "label": "Короткий меч"
      },
      {
        "key": "trident",
        "label": "Тризуб"
      },
      {
        "key": "war pick",
        "label": "Бойове кайло"
      },
      {
        "key": "warhammer",
        "label": "Бойовий молот"
      },
      {
        "key": "whip",
        "label": "Батіг"
      },
      {
        "key": "blowgun",
        "label": "Духова трубка"
      },
      {
        "key": "hand crossbow",
        "label": "Арбалет, ручний"
      },
      {
        "key": "heavy crossbow",
        "label": "Арбалет, важкий"
      },
      {
        "key": "longbow",
        "label": "Довгий лук"
      },
      {
        "key": "net",
        "label": "Сітка"
      }
    ],
    "ammunition": [
      {
        "key": "arrow",
        "label": "Стріли"
      },
      {
        "key": "bolt",
        "label": "Арбалетні болти"
      },
      {
        "key": "sling bullet",
        "label": "Камінці для пращі"
      },
      {
        "key": "blowgun needle",
        "label": "Голки для духової трубки"
      }
    ]
  },
  "bonus_targets": [
    {
      "key": "saving_throws",
      "label": "Рятівні кидки"
    },
    {
      "key": "saving_throws:str",
      "label": "Рятівні кидки: Сила"
    },
    {
      "key": "saving_throws:dex",
      "label": "Рятівні кидки: Спритність"
    },
    {
      "key": "saving_throws:con",
      "label": "Рятівні кидки: Статура"
    },
    {
      "key": "saving_throws:int",
      "label": "Рятівні кидки: Інтелект"
    },
    {
      "key": "saving_throws:wis",
      "label": "Рятівні кидки: Мудрість"
    },
    {
      "key": "saving_throws:cha",
      "label": "Рятівні кидки: Харизма"
    },
    {
      "key": "ability_checks",
      "label": "Перевірки характеристик"
    },
    {
      "key": "ability_checks:str",
      "label": "Перевірки характеристик: Сила"
    },
    {
      "key": "ability_checks:dex",
      "label": "Перевірки характеристик: Спритність"
    },
    {
      "key": "ability_checks:con",
      "label": "Перевірки характеристик: Статура"
    },
    {
      "key": "ability_checks:int",
      "label": "Перевірки характеристик: Інтелект"
    },
    {
      "key": "ability_checks:wis",
      "label": "Перевірки характеристик: Мудрість"
    },
    {
      "key": "ability_checks:cha",
      "label": "Перевірки характеристик: Харизма"
    },
    {
      "key": "skill:athletics",
      "label": "Навичка: Атлетика"
    },
    {
      "key": "skill:acrobatics",
      "label": "Навичка: Акробатика"
    },
    {
      "key": "skill:sleight_of_hand",
      "label": "Навичка: Спритність рук"
    },
    {
      "key": "skill:stealth",
      "label": "Навичка: Скритність"
    },
    {
      "key": "skill:arcana",
      "label": "Навичка: Магія"
    },
    {
      "key": "skill:history",
      "label": "Навичка: Історія"
    },
    {
      "key": "skill:investigation",
      "label": "Навичка: Розслідування"
    },
    {
      "key": "skill:nature",
      "label": "Навичка: Природа"
    },
    {
      "key": "skill:religion",
      "label": "Навичка: Релігія"
    },
    {
      "key": "skill:culture",
      "label": "Навичка: Культура"
    },
    {
      "key": "skill:engineering",
      "label": "Навичка: Інженерія"
    },
    {
      "key": "skill:animal_handling",
      "label": "Навичка: Поводження з тваринами"
    },
    {
      "key": "skill:insight",
      "label": "Навичка: Проникливість"
    },
    {
      "key": "skill:medicine",
      "label": "Навичка: Медицина"
    },
    {
      "key": "skill:perception",
      "label": "Навичка: Спостережливість"
    },
    {
      "key": "skill:survival",
      "label": "Навичка: Виживання"
    },
    {
      "key": "skill:deception",
      "label": "Навичка: Обман"
    },
    {
      "key": "skill:intimidation",
      "label": "Навичка: Залякування"
    },
    {
      "key": "skill:performance",
      "label": "Навичка: Виступ"
    },
    {
      "key": "skill:persuasion",
      "label": "Навичка: Переконання"
    },
    {
      "key": "initiative",
      "label": "Ініціатива"
    },
    {
      "key": "passive:athletics",
      "label": "Пасивна навичка: Атлетика"
    },
    {
      "key": "passive:acrobatics",
      "label": "Пасивна навичка: Акробатика"
    },
    {
      "key": "passive:sleight_of_hand",
      "label": "Пасивна навичка: Спритність рук"
    },
    {
      "key": "passive:stealth",
      "label": "Пасивна навичка: Скритність"
    },
    {
      "key": "passive:arcana",
      "label": "Пасивна навичка: Магія"
    },
    {
      "key": "passive:history",
      "label": "Пасивна навичка: Історія"
    },
    {
      "key": "passive:investigation",
      "label": "Пасивна навичка: Розслідування"
    },
    {
      "key": "passive:nature",
      "label": "Пасивна навичка: Природа"
    },
    {
      "key": "passive:religion",
      "label": "Пасивна навичка: Релігія"
    },
    {
      "key": "passive:culture",
      "label": "Пасивна навичка: Культура"
    },
    {
      "key": "passive:engineering",
      "label": "Пасивна навичка: Інженерія"
    },
    {
      "key": "passive:animal_handling",
      "label": "Пасивна навичка: Поводження з тваринами"
    },
    {
      "key": "passive:insight",
      "label": "Пасивна навичка: Проникливість"
    },
    {
      "key": "passive:medicine",
      "label": "Пасивна навичка: Медицина"
    },
    {
      "key": "passive:perception",
      "label": "Пасивна навичка: Спостережливість"
    },
    {
      "key": "passive:survival",
      "label": "Пасивна навичка: Виживання"
    },
    {
      "key": "passive:deception",
      "label": "Пасивна навичка: Обман"
    },
    {
      "key": "passive:intimidation",
      "label": "Пасивна навичка: Залякування"
    },
    {
      "key": "passive:performance",
      "label": "Пасивна навичка: Виступ"
    },
    {
      "key": "passive:persuasion",
      "label": "Пасивна навичка: Переконання"
    },
    {
      "key": "attack:weapon",
      "label": "Атака зброєю"
    },
    {
      "key": "attack:melee",
      "label": "Атака в ближньому бою"
    },
    {
      "key": "attack:ranged",
      "label": "Атака в дальньому бою"
    },
    {
      "key": "attack:spell",
      "label": "Атака закляттям"
    },
    {
      "key": "damage:weapon",
      "label": "Шкода зброєю"
    },
    {
      "key": "damage:melee",
      "label": "Шкода в ближньому бою"
    },
    {
      "key": "damage:ranged",
      "label": "Шкода в дальньому бою"
    },
    {
      "key": "damage:spell",
      "label": "Шкода закляттям"
    },
    {
      "key": "spell_dc",
      "label": "Складність рятівного кидка закляття"
    },
    {
      "key": "hp_max",
      "label": "Максимум здоров’я"
    },
    {
      "key": "hp_per_level",
      "label": "Здоров’я за рівень"
    }
  ],
  "advantage_targets": [
    {
      "key": "saving_throws",
      "label": "Рятівні кидки"
    },
    {
      "key": "saving_throws:str",
      "label": "Рятівні кидки: Сила"
    },
    {
      "key": "saving_throws:dex",
      "label": "Рятівні кидки: Спритність"
    },
    {
      "key": "saving_throws:con",
      "label": "Рятівні кидки: Статура"
    },
    {
      "key": "saving_throws:int",
      "label": "Рятівні кидки: Інтелект"
    },
    {
      "key": "saving_throws:wis",
      "label": "Рятівні кидки: Мудрість"
    },
    {
      "key": "saving_throws:cha",
      "label": "Рятівні кидки: Харизма"
    },
    {
      "key": "ability_checks",
      "label": "Перевірки характеристик"
    },
    {
      "key": "ability_checks:str",
      "label": "Перевірки характеристик: Сила"
    },
    {
      "key": "ability_checks:dex",
      "label": "Перевірки характеристик: Спритність"
    },
    {
      "key": "ability_checks:con",
      "label": "Перевірки характеристик: Статура"
    },
    {
      "key": "ability_checks:int",
      "label": "Перевірки характеристик: Інтелект"
    },
    {
      "key": "ability_checks:wis",
      "label": "Перевірки характеристик: Мудрість"
    },
    {
      "key": "ability_checks:cha",
      "label": "Перевірки характеристик: Харизма"
    },
    {
      "key": "skill:athletics",
      "label": "Навичка: Атлетика"
    },
    {
      "key": "skill:acrobatics",
      "label": "Навичка: Акробатика"
    },
    {
      "key": "skill:sleight_of_hand",
      "label": "Навичка: Спритність рук"
    },
    {
      "key": "skill:stealth",
      "label": "Навичка: Скритність"
    },
    {
      "key": "skill:arcana",
      "label": "Навичка: Магія"
    },
    {
      "key": "skill:history",
      "label": "Навичка: Історія"
    },
    {
      "key": "skill:investigation",
      "label": "Навичка: Розслідування"
    },
    {
      "key": "skill:nature",
      "label": "Навичка: Природа"
    },
    {
      "key": "skill:religion",
      "label": "Навичка: Релігія"
    },
    {
      "key": "skill:culture",
      "label": "Навичка: Культура"
    },
    {
      "key": "skill:engineering",
      "label": "Навичка: Інженерія"
    },
    {
      "key": "skill:animal_handling",
      "label": "Навичка: Поводження з тваринами"
    },
    {
      "key": "skill:insight",
      "label": "Навичка: Проникливість"
    },
    {
      "key": "skill:medicine",
      "label": "Навичка: Медицина"
    },
    {
      "key": "skill:perception",
      "label": "Навичка: Спостережливість"
    },
    {
      "key": "skill:survival",
      "label": "Навичка: Виживання"
    },
    {
      "key": "skill:deception",
      "label": "Навичка: Обман"
    },
    {
      "key": "skill:intimidation",
      "label": "Навичка: Залякування"
    },
    {
      "key": "skill:performance",
      "label": "Навичка: Виступ"
    },
    {
      "key": "skill:persuasion",
      "label": "Навичка: Переконання"
    },
    {
      "key": "initiative",
      "label": "Ініціатива"
    },
    {
      "key": "attack:weapon",
      "label": "Атака зброєю"
    },
    {
      "key": "attack:melee",
      "label": "Атака в ближньому бою"
    },
    {
      "key": "attack:ranged",
      "label": "Атака в дальньому бою"
    },
    {
      "key": "attack:spell",
      "label": "Атака закляттям"
    },
    {
      "key": "concentration",
      "label": "Концентрація"
    },
    {
      "key": "death_saves",
      "label": "Рятівні кидки від смерті"
    }
  ]
};
