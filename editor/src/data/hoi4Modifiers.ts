export interface ModifierDef {
  key: string;
  label: string;
  category:
    | 'Політика'
    | 'Економіка'
    | 'Будівництво'
    | 'Армія'
    | 'Мобілізація та постачання'
    | 'Авіація'
    | 'Флот'
    | 'Наука та шпигунство'
    | 'Дипломатія та опір'
    | 'Ідеології'
    | 'Змінні (Variables)';
  step: number;
  unit: '%' | 'число' | 'дні';
  defaultValue: string;
}

export const MODIFIER_CATEGORIES: ModifierDef['category'][] = [
  'Політика',
  'Економіка',
  'Будівництво',
  'Армія',
  'Мобілізація та постачання',
  'Авіація',
  'Флот',
  'Наука та шпигунство',
  'Дипломатія та опір',
  'Ідеології',
  'Змінні (Variables)',
];

export const ALL_HOI4_MODIFIERS: ModifierDef[] = [
  // Політика
  { key: 'political_power_gain', label: 'Щоденна політ. влада', category: 'Політика', step: 0.1, unit: 'число', defaultValue: '0.25' },
  { key: 'political_power_factor', label: 'Приріст політ. влади (%)', category: 'Політика', step: 0.05, unit: '%', defaultValue: '0.15' },
  { key: 'political_power_cost', label: 'Щоденна витрата політ. влади', category: 'Політика', step: 0.1, unit: 'число', defaultValue: '0.15' },
  { key: 'stability_factor', label: 'Стабільність', category: 'Політика', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'stability_weekly', label: 'Щотижнева стабільність', category: 'Політика', step: 0.005, unit: '%', defaultValue: '0.005' },
  { key: 'war_support_factor', label: 'Підтримка війни', category: 'Політика', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'war_support_weekly', label: 'Щотижнева підтримка війни', category: 'Політика', step: 0.005, unit: '%', defaultValue: '0.005' },
  { key: 'war_stability_factor', label: 'Штраф стабільності під час війни', category: 'Політика', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'party_popularity_stability_factor', label: 'Стабільність від популярності партії', category: 'Політика', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'political_advisor_cost_factor', label: 'Вартість політичних радників', category: 'Політика', step: 0.05, unit: '%', defaultValue: '-0.15' },
  { key: 'trade_laws_cost_factor', label: 'Вартість законів торгівлі', category: 'Політика', step: 0.05, unit: '%', defaultValue: '-0.25' },
  { key: 'mobilization_laws_cost_factor', label: 'Вартість законів мобілізації', category: 'Політика', step: 0.05, unit: '%', defaultValue: '-0.25' },
  { key: 'economy_cost_factor', label: 'Вартість законів економіки', category: 'Політика', step: 0.05, unit: '%', defaultValue: '-0.25' },
  { key: 'high_command_cost_factor', label: 'Вартість вищого командування', category: 'Політика', step: 0.05, unit: '%', defaultValue: '-0.15' },
  { key: 'command_power_gain', label: 'Щоденний приріст командної влади', category: 'Політика', step: 0.1, unit: 'число', defaultValue: '0.2' },
  { key: 'command_power_gain_mult', label: 'Множник командної влади', category: 'Політика', step: 0.05, unit: '%', defaultValue: '0.15' },
  { key: 'max_command_power', label: 'Максимум командної влади', category: 'Політика', step: 10, unit: 'число', defaultValue: '25' },
  { key: 'surrender_limit', label: 'Ліміт капітуляції', category: 'Політика', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'drift_defence_factor', label: 'Захист від зміни ідеології', category: 'Політика', step: 0.05, unit: '%', defaultValue: '0.25' },

  // Економіка
  { key: 'consumer_goods_factor', label: 'Товари народного споживання (фактор)', category: 'Економіка', step: 0.05, unit: '%', defaultValue: '-0.05' },
  { key: 'consumer_goods_expected_value', label: 'Базові товари народного споживання', category: 'Економіка', step: 0.01, unit: '%', defaultValue: '-0.05' },
  { key: 'industrial_capacity_factory', label: 'Виробництво військових заводів', category: 'Економіка', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'industrial_capacity_dockyard', label: 'Виробництво верфей', category: 'Економіка', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'production_factory_max_efficiency_factor', label: 'Макс. ефективність виробництва', category: 'Економіка', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'production_factory_efficiency_gain_factor', label: 'Ріст ефективності виробництва', category: 'Економіка', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'production_factory_start_efficiency_factor', label: 'Базова ефективність виробництва', category: 'Економіка', step: 0.05, unit: '%', defaultValue: '0.05' },
  { key: 'line_change_production_efficiency_factor', label: 'Збереження ефективності при зміні лінії', category: 'Економіка', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'production_lack_of_resource_penalty_factor', label: 'Штраф за нестачу ресурсів', category: 'Економіка', step: 0.05, unit: '%', defaultValue: '-0.15' },
  { key: 'local_resources_factor', label: 'Видобуток ресурсів', category: 'Економіка', step: 0.05, unit: '%', defaultValue: '0.15' },
  { key: 'fuel_gain_factor', label: 'Виробництво пального', category: 'Економіка', step: 0.05, unit: '%', defaultValue: '0.15' },
  { key: 'max_fuel_factor', label: 'Місткість сховищ пального', category: 'Економіка', step: 0.1, unit: '%', defaultValue: '0.25' },
  { key: 'trade_opinion_factor', label: 'Торговий вплив', category: 'Економіка', step: 0.05, unit: '%', defaultValue: '0.20' },
  { key: 'min_export', label: 'Ресурси на експорт', category: 'Економіка', step: 0.05, unit: '%', defaultValue: '-0.10' },
  { key: 'global_building_slots_factor', label: 'Макс. слотів будівництва у стейті', category: 'Економіка', step: 0.05, unit: '%', defaultValue: '0.15' },

  // Будівництво
  { key: 'production_speed_buildings_factor', label: 'Загальна швидкість будівництва', category: 'Будівництво', step: 0.05, unit: '%', defaultValue: '0.15' },
  { key: 'production_speed_industrial_complex_factor', label: 'Швидкість будівництва цив. фабрик', category: 'Будівництво', step: 0.05, unit: '%', defaultValue: '0.15' },
  { key: 'production_speed_arms_factory_factor', label: 'Швидкість будівництва військ. заводів', category: 'Будівництво', step: 0.05, unit: '%', defaultValue: '0.15' },
  { key: 'production_speed_infrastructure_factor', label: 'Швидкість будівництва інфраструктури', category: 'Будівництво', step: 0.05, unit: '%', defaultValue: '0.20' },
  { key: 'production_speed_rail_way_factor', label: 'Швидкість будівництва залізниць', category: 'Будівництво', step: 0.05, unit: '%', defaultValue: '0.20' },
  { key: 'production_speed_supply_node_factor', label: 'Швидкість будівництва вузлів постачання', category: 'Будівництво', step: 0.05, unit: '%', defaultValue: '0.20' },
  { key: 'production_speed_bunker_factor', label: 'Швидкість будівництва укріплень', category: 'Будівництво', step: 0.05, unit: '%', defaultValue: '0.20' },
  { key: 'production_speed_dockyard_factor', label: 'Швидкість будівництва верфей', category: 'Будівництво', step: 0.05, unit: '%', defaultValue: '0.15' },
  { key: 'industry_repair_factor', label: 'Швидкість ремонту фабрик', category: 'Будівництво', step: 0.05, unit: '%', defaultValue: '0.25' },
  { key: 'conversion_cost_civ_to_mil_factor', label: 'Вартість конверсії цив. → військ.', category: 'Будівництво', step: 0.05, unit: '%', defaultValue: '-0.20' },

  // Армія
  { key: 'army_attack_factor', label: 'Атака дивізій', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'army_defence_factor', label: 'Захист дивізій', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'army_core_attack_factor', label: 'Атака на національній території', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.15' },
  { key: 'army_core_defence_factor', label: 'Захист на національній території', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.15' },
  { key: 'army_org_factor', label: 'Організація дивізій (%)', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'army_org_regain', label: 'Швидкість відновлення організації', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'army_morale_factor', label: 'Бойовий дух / відновлення', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'army_speed_factor', label: 'Швидкість руху дивізій', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'breakthrough_factor', label: 'Прорив (Breakthrough)', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'army_infantry_attack_factor', label: 'Атака піхоти', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'army_infantry_defence_factor', label: 'Захист піхоти', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'army_artillery_attack_factor', label: 'Атака артилерії', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'army_armor_attack_factor', label: 'Атака бронетехніки', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'army_armor_defence_factor', label: 'Захист бронетехніки', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'cavalry_attack_factor', label: 'Атака кавалерії', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'motorized_attack_factor', label: 'Атака моторизованих', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'special_forces_cap', label: 'Ліміт спецпризначенців', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.05' },
  { key: 'max_planning', label: 'Максимум планування', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'planning_speed', label: 'Швидкість планування', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.15' },
  { key: 'max_dig_in', label: 'Максимум окопування', category: 'Армія', step: 1, unit: 'число', defaultValue: '2' },
  { key: 'dig_in_speed_factor', label: 'Швидкість окопування', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.15' },
  { key: 'recon_factor', label: 'Розвідка дивізій', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'experience_gain_army', label: 'Щоденний досвід армії', category: 'Армія', step: 0.05, unit: 'число', defaultValue: '0.05' },
  { key: 'experience_gain_army_factor', label: 'Приріст досвіду армії (%)', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.15' },
  { key: 'land_doctrine_cost_factor', label: 'Вартість сухопутної доктрини', category: 'Армія', step: 0.05, unit: '%', defaultValue: '-0.10' },
  { key: 'training_time_factor', label: 'Час навчання дивізій', category: 'Армія', step: 0.05, unit: '%', defaultValue: '-0.10' },
  { key: 'equipment_capture_factor', label: 'Захоплення ворожого спорядження', category: 'Армія', step: 0.05, unit: '%', defaultValue: '0.10' },

  // Мобілізація та постачання
  { key: 'conscription', label: 'Військовозобов’язане населення (+%)', category: 'Мобілізація та постачання', step: 0.005, unit: '%', defaultValue: '0.02' },
  { key: 'conscription_factor', label: 'Множник мобілізації', category: 'Мобілізація та постачання', step: 0.05, unit: '%', defaultValue: '0.15' },
  { key: 'weekly_manpower', label: 'Щотижневий приріст рекрутів', category: 'Мобілізація та постачання', step: 100, unit: 'число', defaultValue: '500' },
  { key: 'mobilization_speed', label: 'Швидкість мобілізації', category: 'Мобілізація та постачання', step: 0.05, unit: '%', defaultValue: '0.15' },
  { key: 'attrition', label: 'Виснаження (Attrition)', category: 'Мобілізація та постачання', step: 0.02, unit: '%', defaultValue: '-0.08' },
  { key: 'supply_consumption_factor', label: 'Споживання припасів', category: 'Мобілізація та постачання', step: 0.05, unit: '%', defaultValue: '-0.10' },
  { key: 'out_of_supply_factor', label: 'Штраф без постачання', category: 'Мобілізація та постачання', step: 0.05, unit: '%', defaultValue: '-0.15' },
  { key: 'supply_node_range', label: 'Радіус вузлів постачання', category: 'Мобілізація та постачання', step: 0.05, unit: '%', defaultValue: '0.15' },
  { key: 'winter_attrition_factor', label: 'Зимове виснаження', category: 'Мобілізація та постачання', step: 0.05, unit: '%', defaultValue: '-0.25' },
  { key: 'army_fuel_consumption_factor', label: 'Споживання пального армією', category: 'Мобілізація та постачання', step: 0.05, unit: '%', defaultValue: '-0.10' },
  { key: 'monthly_population', label: 'Місячний приріст населення', category: 'Мобілізація та постачання', step: 0.05, unit: '%', defaultValue: '0.15' },

  // Авіація
  { key: 'air_attack_factor', label: 'Повітряна атака', category: 'Авіація', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'air_defence_factor', label: 'Повітряний захист', category: 'Авіація', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'air_superiority_efficiency', label: 'Ефективність переваги в повітрі', category: 'Авіація', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'air_cas_present_factor', label: 'Ефективність штурмовиків (CAS)', category: 'Авіація', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'air_ace_generation_chance_factor', label: 'Шанс появи асів', category: 'Авіація', step: 0.05, unit: '%', defaultValue: '0.20' },
  { key: 'experience_gain_air', label: 'Щоденний досвід авіації', category: 'Авіація', step: 0.05, unit: 'число', defaultValue: '0.05' },
  { key: 'air_doctrine_cost_factor', label: 'Вартість повітряної доктрини', category: 'Авіація', step: 0.05, unit: '%', defaultValue: '-0.10' },

  // Флот
  { key: 'naval_damage_factor', label: 'Шкода флоту', category: 'Флот', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'naval_defense_factor', label: 'Захист флоту', category: 'Флот', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'naval_speed_factor', label: 'Швидкість кораблів', category: 'Флот', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'convoy_escort_efficiency', label: 'Ефективність супроводу конвоїв', category: 'Флот', step: 0.05, unit: '%', defaultValue: '0.15' },
  { key: 'convoy_raiding_efficiency_factor', label: 'Ефективність рейдів на конвої', category: 'Флот', step: 0.05, unit: '%', defaultValue: '0.15' },
  { key: 'experience_gain_navy', label: 'Щоденний досвід флоту', category: 'Флот', step: 0.05, unit: 'число', defaultValue: '0.05' },
  { key: 'naval_doctrine_cost_factor', label: 'Вартість морської доктрини', category: 'Флот', step: 0.05, unit: '%', defaultValue: '-0.10' },

  // Наука та шпигунство
  { key: 'research_speed_factor', label: 'Швидкість досліджень', category: 'Наука та шпигунство', step: 0.05, unit: '%', defaultValue: '0.10' },
  { key: 'operative_slot', label: 'Додаткові слоти агентів', category: 'Наука та шпигунство', step: 1, unit: 'число', defaultValue: '1' },
  { key: 'intel_network_gain_factor', label: 'Ріст розвідмережі', category: 'Наука та шпигунство', step: 0.05, unit: '%', defaultValue: '0.15' },
  { key: 'agency_upgrade_time', label: 'Час покращення спецслужб', category: 'Наука та шпигунство', step: 0.05, unit: '%', defaultValue: '-0.15' },
  { key: 'decryption_factor', label: 'Дешифрування', category: 'Наука та шпигунство', step: 0.05, unit: '%', defaultValue: '0.15' },
  { key: 'encryption_factor', label: 'Шифрування', category: 'Наука та шпигунство', step: 0.05, unit: '%', defaultValue: '0.15' },

  // Дипломатія та опір
  { key: 'justify_war_goal_time', label: 'Час обґрунтування війни', category: 'Дипломатія та опір', step: 0.05, unit: '%', defaultValue: '-0.25' },
  { key: 'generate_wargoal_tension', label: 'Напруга для обґрунтування війни', category: 'Дипломатія та опір', step: 0.05, unit: '%', defaultValue: '-0.25' },
  { key: 'join_faction_tension', label: 'Напруга для вступу в альянс', category: 'Дипломатія та опір', step: 0.05, unit: '%', defaultValue: '-0.25' },
  { key: 'opinion_gain_monthly_factor', label: 'Швидкість покращення відносин', category: 'Дипломатія та опір', step: 0.05, unit: '%', defaultValue: '0.25' },
  { key: 'resistance_growth', label: 'Ріст опору на окупованих землях', category: 'Дипломатія та опір', step: 0.05, unit: '%', defaultValue: '-0.15' },
  { key: 'compliance_growth', label: 'Ріст підкорення (Compliance)', category: 'Дипломатія та опір', step: 0.05, unit: '%', defaultValue: '0.15' },
  { key: 'required_garrison_factor', label: 'Потреба в гарнізонах', category: 'Дипломатія та опір', step: 0.05, unit: '%', defaultValue: '-0.15' },
  { key: 'non_core_manpower', label: 'Рекрути з ненаціональних земель', category: 'Дипломатія та опір', step: 0.01, unit: '%', defaultValue: '0.02' },
  { key: 'autonomy_gain', label: 'Щоденна зміна автономії', category: 'Дипломатія та опір', step: 0.1, unit: 'число', defaultValue: '0.5' },

  // Ідеології
  { key: 'democratic_drift', label: 'Щоденна підтримка демократії', category: 'Ідеології', step: 0.01, unit: 'число', defaultValue: '0.05' },
  { key: 'communism_drift', label: 'Щоденна підтримка комунізму', category: 'Ідеології', step: 0.01, unit: 'число', defaultValue: '0.05' },
  { key: 'fascism_drift', label: 'Щоденна підтримка фашизму', category: 'Ідеології', step: 0.01, unit: 'число', defaultValue: '0.05' },
  { key: 'neutrality_drift', label: 'Щоденна підтримка нейтралітету', category: 'Ідеології', step: 0.01, unit: 'число', defaultValue: '0.05' },
  { key: 'democratic_acceptance', label: 'Прийняття демократією', category: 'Ідеології', step: 5, unit: 'число', defaultValue: '25' },
  { key: 'communism_acceptance', label: 'Прийняття комунізмом', category: 'Ідеології', step: 5, unit: 'число', defaultValue: '25' },
  { key: 'fascism_acceptance', label: 'Прийняття фашизмом', category: 'Ідеології', step: 5, unit: 'число', defaultValue: '25' },
  { key: 'neutrality_acceptance', label: 'Прийняття нейтралітетом', category: 'Ідеології', step: 5, unit: 'число', defaultValue: '25' },
];
