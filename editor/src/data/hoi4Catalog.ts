export type ParamKind =
  | 'number'
  | 'percent'
  | 'boolean'
  | 'string'
  | 'country'
  | 'state'
  | 'idea'
  | 'event'
  | 'focus'
  | 'character'
  | 'ideology'
  | 'building';

export interface ScriptTemplate {
  key: string;
  label: string;
  category: string;
  description: string;
  kind: 'prop' | 'block';
  valueKind?: ParamKind;
  defaultValue?: string;
  supportsComparison?: boolean;
  fields?: {
    key: string;
    label: string;
    valueKind: ParamKind;
    defaultValue?: string;
    required?: boolean;
  }[];
}

export const LOGIC_BLOCKS: { key: string; label: string; description: string; color: string }[] = [
  { key: 'AND', label: 'УСІ умови (AND)', description: 'Істина, якщо виконуються всі вкладені умови', color: 'border-sky-500/40 bg-sky-500/5' },
  { key: 'OR', label: 'ХОЧА Б ОДНА (OR)', description: 'Істина, якщо виконується хоча б одна умова', color: 'border-amber-500/40 bg-amber-500/5' },
  { key: 'NOT', label: 'ЗАПЕРЕЧЕННЯ (NOT)', description: 'Істина, якщо вкладені умови НЕ виконуються', color: 'border-rose-500/40 bg-rose-500/5' },
  { key: 'if', label: 'ЯКЩО (if)', description: 'Виконати ефект, якщо виконується limit', color: 'border-violet-500/40 bg-violet-500/5' },
  { key: 'else_if', label: 'ІНАКШЕ ЯКЩО (else_if)', description: 'Альтернативна гілка після if', color: 'border-violet-500/40 bg-violet-500/5' },
  { key: 'else', label: 'ІНАКШЕ (else)', description: 'Виконується, якщо попередні if не спрацювали', color: 'border-violet-500/40 bg-violet-500/5' },
  { key: 'limit', label: 'Умова вибору (limit)', description: 'Обмеження всередині if / scope', color: 'border-cyan-500/40 bg-cyan-500/5' },
  { key: 'hidden_effect', label: 'Прихований ефект', description: 'Виконується без показу в підказці гравцю', color: 'border-slate-500/40 bg-slate-500/10' },
  { key: 'custom_effect_tooltip', label: 'Власна підказка', description: 'Ключ локалізації для підказки', color: 'border-emerald-500/40 bg-emerald-500/5' },
];

export const SCOPE_BLOCKS: { key: string; label: string; description: string }[] = [
  { key: 'ROOT', label: 'Початкова країна (ROOT)', description: 'Країна, яка запустила фокус/подію/рішення' },
  { key: 'FROM', label: 'Ціль / Джерело (FROM)', description: 'Попередній контекст або цільова країна' },
  { key: 'PREV', label: 'Попередній контекст (PREV)', description: 'Крок назад у вкладених скоупах' },
  { key: 'every_owned_state', label: 'Усі власні стейти', description: 'Застосувати до кожного власного стейту' },
  { key: 'random_owned_controlled_state', label: 'Випадковий свій стейт', description: 'Обрати випадковий контрольований стейт' },
  { key: 'every_other_country', label: 'Усі інші країни', description: 'Застосувати до кожної іншої країни' },
  { key: 'every_neighbor_country', label: 'Сусідні країни', description: 'Застосувати до кожного сусіда' },
];

export const TRIGGER_TEMPLATES: ScriptTemplate[] = [
  { key: 'tag', label: 'Тег країни', category: 'Країна', description: 'Перевіряє, чи країна має вказаний тег', kind: 'prop', valueKind: 'country', defaultValue: 'HLS' },
  { key: 'exists', label: 'Країна існує', category: 'Країна', description: 'Чи існує поточна країна на мапі', kind: 'prop', valueKind: 'boolean', defaultValue: 'yes' },
  { key: 'has_war', label: 'У стані війни', category: 'Війна та дипломатія', description: 'Чи перебуває країна у війні', kind: 'prop', valueKind: 'boolean', defaultValue: 'yes' },
  { key: 'has_war_with', label: 'Війна з країною', category: 'Війна та дипломатія', description: 'Чи воює з конкретною країною', kind: 'prop', valueKind: 'country', defaultValue: 'HLS' },
  { key: 'is_subject', label: 'Є маріонеткою', category: 'Війна та дипломатія', description: 'Чи є країна суб’єктом іншої', kind: 'prop', valueKind: 'boolean', defaultValue: 'no' },
  { key: 'is_in_faction', label: 'У фракції', category: 'Війна та дипломатія', description: 'Чи входить країна до альянсу', kind: 'prop', valueKind: 'boolean', defaultValue: 'yes' },
  { key: 'has_government', label: 'Правляча ідеологія', category: 'Політика', description: 'Перевірка поточної ідеології', kind: 'prop', valueKind: 'ideology', defaultValue: 'democratic' },
  { key: 'has_political_power', label: 'Політична влада', category: 'Політика', description: 'Мінімальний запас PP', kind: 'prop', valueKind: 'number', defaultValue: '50', supportsComparison: true },
  { key: 'has_stability', label: 'Стабільність (0..1)', category: 'Політика', description: 'Рівень стабільності від 0.0 до 1.0', kind: 'prop', valueKind: 'percent', defaultValue: '0.5', supportsComparison: true },
  { key: 'has_war_support', label: 'Підтримка війни (0..1)', category: 'Політика', description: 'Рівень підтримки війни від 0.0 до 1.0', kind: 'prop', valueKind: 'percent', defaultValue: '0.5', supportsComparison: true },
  { key: 'has_idea', label: 'Має нац. дух (ідею)', category: 'Політика', description: 'Чи активна вказана ідея', kind: 'prop', valueKind: 'idea', defaultValue: '' },
  { key: 'has_completed_focus', label: 'Завершено фокус', category: 'Фокуси', description: 'Чи виконаний вказаний фокус', kind: 'prop', valueKind: 'focus', defaultValue: '' },
  { key: 'has_country_flag', label: 'Має прапор (flag)', category: 'Прапори', description: 'Чи встановлений прапор країни', kind: 'prop', valueKind: 'string', defaultValue: 'my_flag' },
  { key: 'owns_state', label: 'Володіє стейтом', category: 'Територія', description: 'Чи належить стейт країні', kind: 'prop', valueKind: 'state', defaultValue: '1' },
  { key: 'controls_state', label: 'Контролює стейт', category: 'Територія', description: 'Чи контролює країна стейт', kind: 'prop', valueKind: 'state', defaultValue: '1' },
  { key: 'num_of_factories', label: 'Кількість фабрик', category: 'Економіка', description: 'Загальна кількість заводів і фабрик', kind: 'prop', valueKind: 'number', defaultValue: '10', supportsComparison: true },
  { key: 'date', label: 'Дата гри', category: 'Час', description: 'Наприклад: date > 1937.1.1', kind: 'prop', valueKind: 'string', defaultValue: '1937.1.1', supportsComparison: true },
  { key: 'always', label: 'Завжди (yes/no)', category: 'Службове', description: 'Примусове так або ні', kind: 'prop', valueKind: 'boolean', defaultValue: 'yes' },
  {
    key: 'check_variable',
    label: 'Перевірити змінну (check_variable)',
    category: 'Змінні',
    description: 'Порівнює значення власної змінної (напр. var > 5)',
    kind: 'block',
    fields: [
      { key: 'var', label: 'Назва змінної', valueKind: 'string', defaultValue: 'my_var', required: true },
      { key: 'value', label: 'Значення', valueKind: 'number', defaultValue: '1', required: true },
      { key: 'compare', label: 'Оператор (equals/greater_than/less_than)', valueKind: 'string', defaultValue: 'greater_than_or_equals' },
    ],
  },
  { key: 'has_variable', label: 'Існує змінна (has_variable)', category: 'Змінні', description: 'Чи визначена змінна у поточному скоупі', kind: 'prop', valueKind: 'string', defaultValue: 'my_var' },
  {
    key: 'check_variable',
    label: 'Шоколад Roshen >= X',
    category: 'Шоколадна економіка',
    description: 'Перевіряє достатній баланс roshen_chocolates (безпечно для HOI4)',
    kind: 'block',
    fields: [
      { key: 'var', label: 'Змінна', valueKind: 'string', defaultValue: 'roshen_chocolates', required: true },
      { key: 'value', label: 'Мінімум шоколаду', valueKind: 'number', defaultValue: '50', required: true },
      { key: 'compare', label: 'Порівняння', valueKind: 'string', defaultValue: 'greater_than_or_equals', required: true },
    ],
  },
  { key: 'is_neighbor_of', label: 'Сусід країни (is_neighbor_of)', category: 'Війна та дипломатія', description: 'Чи межує з вказаною країною', kind: 'prop', valueKind: 'country', defaultValue: 'HLS' },
  { key: 'country_exists', label: 'Країна існує на мапі', category: 'Війна та дипломатія', description: 'Перевіряє, чи існує вказана країна', kind: 'prop', valueKind: 'country', defaultValue: 'HLS' },
  { key: 'is_faction_leader', label: 'Лідер фракції', category: 'Війна та дипломатія', description: 'Чи очолює країна альянс', kind: 'prop', valueKind: 'boolean', defaultValue: 'yes' },
  { key: 'is_in_faction_with', label: 'В одному альянсі з', category: 'Війна та дипломатія', description: 'Чи є союзником вказаної країни', kind: 'prop', valueKind: 'country', defaultValue: 'HLS' },
  { key: 'is_historical_focus_on', label: 'Історичний режим ШІ', category: 'Службове', description: 'Чи увімкнено історичний фокус', kind: 'prop', valueKind: 'boolean', defaultValue: 'yes' },
  {
    key: 'has_opinion',
    label: 'Відносини з країною',
    category: 'Війна та дипломатія',
    description: 'Перевіряє рівень відносин із цільовою країною',
    kind: 'block',
    fields: [
      { key: 'target', label: 'Країна', valueKind: 'country', defaultValue: 'HLS', required: true },
      { key: 'value', label: 'Мінімум відносин', valueKind: 'number', defaultValue: '25', required: true },
    ],
  },
  {
    key: 'custom_trigger_tooltip',
    label: 'Підказка умови (custom_trigger_tooltip)',
    category: 'Інтерфейс',
    description: 'Додає читабельну підказку (напр. ціну в шоколаді)',
    kind: 'block',
    fields: [
      { key: 'tooltip', label: 'Ключ локалізації', valueKind: 'string', defaultValue: 'roshen_cost_50_tt', required: true },
    ],
  },
];

export const EFFECT_TEMPLATES: ScriptTemplate[] = [
  { key: 'add_political_power', label: 'Додати політичну владу', category: 'Політика', description: 'Змінює PP на вказане число', kind: 'prop', valueKind: 'number', defaultValue: '50' },
  { key: 'add_stability', label: 'Змінити стабільність', category: 'Політика', description: 'Наприклад 0.05 = +5%', kind: 'prop', valueKind: 'percent', defaultValue: '0.05' },
  { key: 'add_war_support', label: 'Змінити підтримку війни', category: 'Політика', description: 'Наприклад 0.05 = +5%', kind: 'prop', valueKind: 'percent', defaultValue: '0.05' },
  { key: 'add_manpower', label: 'Додати людські ресурси', category: 'Армія', description: 'Додає рекрутів', kind: 'prop', valueKind: 'number', defaultValue: '10000' },
  { key: 'army_experience', label: 'Досвід армії', category: 'Армія', description: 'Додає або віднімає досвід армії', kind: 'prop', valueKind: 'number', defaultValue: '15' },
  { key: 'add_ideas', label: 'Додати нац. дух (ідею)', category: 'Нац. духи', description: 'Активує ідею для країни', kind: 'prop', valueKind: 'idea', defaultValue: '' },
  { key: 'remove_ideas', label: 'Прибрати нац. дух (ідею)', category: 'Нац. духи', description: 'Видаляє ідею у країни', kind: 'prop', valueKind: 'idea', defaultValue: '' },
  { key: 'set_country_flag', label: 'Встановити прапор країни', category: 'Прапори', description: 'Записує текстовий маркер у країну', kind: 'prop', valueKind: 'string', defaultValue: 'my_flag' },
  { key: 'clr_country_flag', label: 'Прибрати прапор країни', category: 'Прапори', description: 'Видаляє текстовий маркер', kind: 'prop', valueKind: 'string', defaultValue: 'my_flag' },
  {
    key: 'country_event',
    label: 'Запустити подію країни',
    category: 'Події',
    description: 'Викликає подію (можна з затримкою у днях)',
    kind: 'block',
    fields: [
      { key: 'id', label: 'ID події', valueKind: 'event', defaultValue: '', required: true },
      { key: 'days', label: 'Через (днів)', valueKind: 'number', defaultValue: '0' },
    ],
  },
  {
    key: 'news_event',
    label: 'Запустити новинну подію',
    category: 'Події',
    description: 'Викликає глобальну газетну подію',
    kind: 'block',
    fields: [
      { key: 'id', label: 'ID події', valueKind: 'event', defaultValue: '', required: true },
      { key: 'days', label: 'Через (днів)', valueKind: 'number', defaultValue: '0' },
    ],
  },
  {
    key: 'add_building_construction',
    label: 'Побудувати будівлю',
    category: 'Економіка',
    description: 'Додає фабрики, заводи чи інфраструктуру у стейті',
    kind: 'block',
    fields: [
      { key: 'type', label: 'Тип будівлі', valueKind: 'building', defaultValue: 'industrial_complex', required: true },
      { key: 'level', label: 'Рівень / Кількість', valueKind: 'number', defaultValue: '1', required: true },
      { key: 'instant_build', label: 'Миттєво', valueKind: 'boolean', defaultValue: 'yes', required: true },
    ],
  },
  {
    key: 'add_popularity',
    label: 'Змінити популярність партії',
    category: 'Політика',
    description: 'Додає популярність ідеології',
    kind: 'block',
    fields: [
      { key: 'ideology', label: 'Ідеологія', valueKind: 'ideology', defaultValue: 'democratic', required: true },
      { key: 'popularity', label: 'Зміна (0..1)', valueKind: 'percent', defaultValue: '0.10', required: true },
    ],
  },
  {
    key: 'set_politics',
    label: 'Змінити правлячу партію',
    category: 'Політика',
    description: 'Встановлює нову правлячу ідеологію',
    kind: 'block',
    fields: [
      { key: 'ruling_party', label: 'Ідеологія', valueKind: 'ideology', defaultValue: 'democratic', required: true },
      { key: 'elections_allowed', label: 'Вибори дозволені', valueKind: 'boolean', defaultValue: 'yes' },
    ],
  },
  {
    key: 'declare_war_on',
    label: 'Оголосити війну',
    category: 'Війна та дипломатія',
    description: 'Почати війну з іншою країною',
    kind: 'block',
    fields: [
      { key: 'target', label: 'Ціль (тег)', valueKind: 'country', defaultValue: 'HLS', required: true },
      { key: 'type', label: 'Тип', valueKind: 'string', defaultValue: 'annex_everything', required: true },
    ],
  },
  { key: 'transfer_state', label: 'Передати стейт', category: 'Територія', description: 'Передає право власності на стейт', kind: 'prop', valueKind: 'state', defaultValue: '1' },
  { key: 'add_state_core', label: 'Додати національний стейт (Core)', category: 'Територія', description: 'Робить стейт національним', kind: 'prop', valueKind: 'state', defaultValue: '1' },
  {
    key: 'set_variable',
    label: 'Встановити змінну (set_variable)',
    category: 'Змінні',
    description: 'Записує числове значення у змінну',
    kind: 'block',
    fields: [
      { key: 'var', label: 'Назва змінної', valueKind: 'string', defaultValue: 'my_var', required: true },
      { key: 'value', label: 'Значення', valueKind: 'number', defaultValue: '1', required: true },
    ],
  },
  {
    key: 'add_to_variable',
    label: 'Додати до змінної (add_to_variable)',
    category: 'Змінні',
    description: 'Збільшує або зменшує змінну',
    kind: 'block',
    fields: [
      { key: 'var', label: 'Назва змінної', valueKind: 'string', defaultValue: 'my_var', required: true },
      { key: 'value', label: 'Дельта (+ / -)', valueKind: 'number', defaultValue: '1', required: true },
    ],
  },
  {
    key: 'add_dynamic_modifier',
    label: 'Додати динамічний модифікатор',
    category: 'Змінні',
    description: 'Підключає dynamic_modifier зі змінними',
    kind: 'block',
    fields: [
      { key: 'modifier', label: 'ID динамічного модифікатора', valueKind: 'string', defaultValue: 'my_dynamic_modifier', required: true },
    ],
  },
  {
    key: 'add_timed_idea',
    label: 'Додати тимчасовий нац. дух',
    category: 'Нац. духи',
    description: 'Активує ідею на вказану кількість днів',
    kind: 'block',
    fields: [
      { key: 'idea', label: 'Національний дух', valueKind: 'idea', defaultValue: '', required: true },
      { key: 'days', label: 'Тривалість (днів)', valueKind: 'number', defaultValue: '180', required: true },
    ],
  },
  {
    key: 'swap_ideas',
    label: 'Замінити нац. дух (swap_ideas)',
    category: 'Нац. духи',
    description: 'Замінює один національний дух на інший',
    kind: 'block',
    fields: [
      { key: 'remove_idea', label: 'Прибрати дух', valueKind: 'idea', defaultValue: '', required: true },
      { key: 'add_idea', label: 'Додати дух', valueKind: 'idea', defaultValue: '', required: true },
    ],
  },
  {
    key: 'subtract_from_variable',
    label: 'Відняти шоколад / змінну',
    category: 'Шоколадна економіка',
    description: 'Зменшує змінну (напр. roshen_chocolates)',
    kind: 'block',
    fields: [
      { key: 'var', label: 'Змінна', valueKind: 'string', defaultValue: 'roshen_chocolates', required: true },
      { key: 'value', label: 'Скільки відняти', valueKind: 'number', defaultValue: '50', required: true },
    ],
  },
  { key: 'roshen_recalculate_economy', label: 'Перерахувати економіку Roshen', category: 'Шоколадна економіка', description: 'Оновлює доходи, податки та дефіцит у верхній панелі', kind: 'prop', valueKind: 'boolean', defaultValue: 'yes' },
  { key: 'custom_effect_tooltip', label: 'Власна підказка ефекту', category: 'Інтерфейс', description: 'Ключ локалізації, що показується в нагородах', kind: 'prop', valueKind: 'string', defaultValue: 'roshen_gain_40_tt' },
  { key: 'add_extra_state_shared_building_slots', label: 'Додати слоти будівництва (у стейті)', category: 'Економіка', description: 'Використовуйте всередині стейт-скоупу', kind: 'prop', valueKind: 'number', defaultValue: '2' },
  { key: 'add_research_slot', label: 'Додати слот досліджень', category: 'Економіка', description: 'Додає +1 дослідницький слот', kind: 'prop', valueKind: 'number', defaultValue: '1' },
  {
    key: 'add_resource',
    label: 'Додати ресурс у стейт (add_resource)',
    category: 'Економіка',
    description: 'Додає сталь, нафту, алюміній тощо в обраний стейт',
    kind: 'block',
    fields: [
      { key: 'type', label: 'Ресурс (steel/oil/aluminium/rubber/tungsten/chromium)', valueKind: 'string', defaultValue: 'steel', required: true },
      { key: 'amount', label: 'Кількість', valueKind: 'number', defaultValue: '4', required: true },
      { key: 'state', label: 'Стейт', valueKind: 'state', defaultValue: '1', required: true },
    ],
  },
  {
    key: 'add_tech_bonus',
    label: 'Бонус до досліджень (add_tech_bonus)',
    category: 'Економіка',
    description: 'Дає прискорення технологій вказаної категорії',
    kind: 'block',
    fields: [
      { key: 'name', label: 'Ключ назви', valueKind: 'string', defaultValue: 'industrial_bonus', required: true },
      { key: 'bonus', label: 'Бонус (1.0 = +100%)', valueKind: 'percent', defaultValue: '1.0', required: true },
      { key: 'uses', label: 'Кількість використань', valueKind: 'number', defaultValue: '1', required: true },
      { key: 'category', label: 'Категорія (industry/infantry_weapons/electronics)', valueKind: 'string', defaultValue: 'industry', required: true },
    ],
  },
  {
    key: 'add_equipment_to_stockpile',
    label: 'Додати / передати спорядження',
    category: 'Армія',
    description: 'Додає або віднімає спорядження на складі (можна з producer = FROM)',
    kind: 'block',
    fields: [
      { key: 'type', label: 'Тип (infantry_equipment/artillery_equipment)', valueKind: 'string', defaultValue: 'infantry_equipment', required: true },
      { key: 'amount', label: 'Кількість (+ / -)', valueKind: 'number', defaultValue: '500', required: true },
      { key: 'producer', label: 'Виробник (тег або ROOT/FROM)', valueKind: 'country', defaultValue: 'ROOT' },
    ],
  },
  {
    key: 'create_wargoal',
    label: 'Створити ціль війни (create_wargoal)',
    category: 'Війна та дипломатія',
    description: 'Дає привід для війни проти країни',
    kind: 'block',
    fields: [
      { key: 'type', label: 'Тип (annex_everything/puppet_wargoal_focus)', valueKind: 'string', defaultValue: 'annex_everything', required: true },
      { key: 'target', label: 'Цільова країна', valueKind: 'country', defaultValue: 'HLS', required: true },
    ],
  },
  { key: 'create_faction', label: 'Створити альянс (create_faction)', category: 'Війна та дипломатія', description: 'Назва нового альянсу', kind: 'prop', valueKind: 'string', defaultValue: 'OTN_alliance' },
  { key: 'add_to_faction', label: 'Запросити в альянс (add_to_faction)', category: 'Війна та дипломатія', description: 'Додає країну у ваш альянс', kind: 'prop', valueKind: 'country', defaultValue: 'STR' },
  { key: 'puppet', label: 'Зробити маріонеткою (puppet)', category: 'Війна та дипломатія', description: 'Підпорядковує країну як суб’єкт', kind: 'prop', valueKind: 'country', defaultValue: 'MLD' },
  { key: 'give_guarantee', label: 'Гарантувати незалежність', category: 'Війна та дипломатія', description: 'Видає гарантію іншій країні', kind: 'prop', valueKind: 'country', defaultValue: 'STR' },
  {
    key: 'annex_country',
    label: 'Анексувати країну (annex_country)',
    category: 'Війна та дипломатія',
    description: 'Повна анексія цільової країни',
    kind: 'block',
    fields: [
      { key: 'target', label: 'Цільова країна', valueKind: 'country', defaultValue: 'MLD', required: true },
      { key: 'transfer_troops', label: 'Передати війська', valueKind: 'boolean', defaultValue: 'yes', required: true },
    ],
  },
];

export const COMMON_MODIFIERS: { key: string; label: string; step: number }[] = [
  { key: 'political_power_factor', label: 'Приріст політ. влади (%)', step: 0.05 },
  { key: 'political_power_gain', label: 'Щоденна політ. влада', step: 0.1 },
  { key: 'stability_factor', label: 'Стабільність', step: 0.05 },
  { key: 'war_support_factor', label: 'Підтримка війни', step: 0.05 },
  { key: 'consumer_goods_factor', label: 'Товари народного споживання', step: 0.05 },
  { key: 'industrial_capacity_factory', label: 'Виробництво військових заводів', step: 0.05 },
  { key: 'production_speed_buildings_factor', label: 'Швидкість будівництва', step: 0.05 },
  { key: 'research_speed_factor', label: 'Швидкість досліджень', step: 0.05 },
  { key: 'conscription_factor', label: 'Мобілізаційний ресурс (фактор)', step: 0.05 },
  { key: 'army_org_factor', label: 'Організація армії', step: 0.05 },
  { key: 'army_attack_factor', label: 'Атака армії', step: 0.05 },
  { key: 'army_defence_factor', label: 'Захист армії', step: 0.05 },
  { key: 'attrition', label: 'Виснаження (Attrition)', step: 0.02 },
  { key: 'democratic_drift', label: 'Щоденна підтримка демократії', step: 0.01 },
  { key: 'communism_drift', label: 'Щоденна підтримка комунізму', step: 0.01 },
  { key: 'fascism_drift', label: 'Щоденна підтримка фашизму', step: 0.01 },
  { key: 'neutrality_drift', label: 'Щоденна підтримка нейтралітету', step: 0.01 },
];

export const IDEOLOGIES = [
  { value: 'democratic', label: 'Демократія (democratic)' },
  { value: 'communism', label: 'Комунізм (communism)' },
  { value: 'fascism', label: 'Фашизм (fascism)' },
  { value: 'neutrality', label: 'Нейтралітет / Авторитаризм (neutrality)' },
];

export const BUILDINGS = [
  { value: 'industrial_complex', label: 'Цивільна фабрика (industrial_complex)' },
  { value: 'arms_factory', label: 'Військовий завод (arms_factory)' },
  { value: 'infrastructure', label: 'Інфраструктура (infrastructure)' },
  { value: 'dockyard', label: 'Верф (dockyard)' },
  { value: 'air_base', label: 'Авіабаза (air_base)' },
  { value: 'anti_air_building', label: 'ППО (anti_air_building)' },
  { value: 'radar_station', label: 'Радар (radar_station)' },
  { value: 'supply_node', label: 'Вузол постачання (supply_node)' },
];

export const ON_ACTION_HOOKS = [
  { value: 'on_startup', label: 'on_startup — При старті нової гри' },
  { value: 'on_daily', label: 'on_daily — Щодня (для кожної країни)' },
  { value: 'on_weekly', label: 'on_weekly — Щотижня' },
  { value: 'on_monthly', label: 'on_monthly — Щомісяця' },
  { value: 'on_declare_war', label: 'on_declare_war — При оголошенні війни' },
  { value: 'on_capitulation', label: 'on_capitulation — При капітуляції країни' },
  { value: 'on_annex', label: 'on_annex — При анексії' },
  { value: 'on_government_change', label: 'on_government_change — При зміні ідеології' },
  { value: 'on_civil_war_end', label: 'on_civil_war_end — Після громадянської війни' },
];

export const COMMON_ICONS = [
  'GFX_goal_generic_construct_civ_factory',
  'GFX_goal_generic_construct_mil_factory',
  'GFX_goal_generic_construct_infrastructure',
  'GFX_goal_generic_allies_build_infantry',
  'GFX_goal_generic_army_doctrines',
  'GFX_goal_generic_demand_territory',
  'GFX_goal_generic_political_pressure',
  'GFX_goal_generic_propaganda',
  'GFX_goal_generic_alliance',
  'GFX_goal_support_democracy',
  'GFX_goal_support_communism',
  'GFX_goal_support_fascism',
  'GFX_focus_generic_industry_1',
  'GFX_focus_generic_industry_2',
  'GFX_focus_generic_military_academy',
  'GFX_report_event_generic_read_write',
  'GFX_report_event_generic_sign_treaty1',
  'GFX_report_event_generic_rally',
  'GFX_report_event_soldiers_marching',
];
