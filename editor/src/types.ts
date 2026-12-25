export type ClausewitzOp = '=' | '<' | '>' | '<=' | '>=';

export interface AstNode {
  type: 'root' | 'block' | 'prop' | 'value' | 'comment';
  key?: string | null;
  op?: ClausewitzOp | null;
  colorType?: 'rgb' | 'hsv';
  value?: string | number | boolean;
  quoted?: boolean;
  children?: AstNode[];
  diagnostics?: { line: number; col: number; message: string }[];
}

export interface StateInfo {
  id: number;
  key?: string;
  name: string;
  owner: string;
  controller?: string;
  manpower: number;
  category: string;
  impassable?: boolean;
  demilitarized?: boolean;
  localSupplies?: number;
  cores: string[];
  claims?: string[];
  resources?: Record<string, number>;
  buildings?: Record<string, number>;
  victoryPointsTotal?: number;
  provincesCount: number;
  provinces?: number[];
  file: string;
}

export interface StateDetails {
  id: number;
  file: string;
  nameKey: string;
  locName: string;
  state_category: string;
  manpower: number;
  local_supplies: number;
  buildings_max_level_factor: number;
  impassable: boolean;
  owner: string;
  controller: string;
  set_demilitarized_zone: boolean;
  cores: string[];
  claims: string[];
  provinces: number[];
  buildings: Record<string, number>;
  provinceBuildings: Record<string, Record<string, number>>;
  victory_points: { province: number; value: number }[];
  resources: Record<string, number>;
}

export interface ModIndex {
  modRoot: string;
  countries: { tag: string; file: string; name: string }[];
  states: StateInfo[];
  characters: { id: string; name: string; file: string }[];
  ideas: { id: string; category: string; picture?: string; name: string; file: string }[];
  sprites: { name: string; texturefile?: string; file: string }[];
  focuses: { id: string; name: string; treeId?: string }[];
  events: { id: string; type: string; name: string }[];
  localisationCount: number;
}

export interface CharacterData {
  id: string;
  nameKey: string;
  locName: string;
  locDesc: string;
  portraits: {
    civilianLarge: string;
    civilianSmall: string;
    armyLarge: string;
    armySmall: string;
  };
  country_leader: {
    enabled: boolean;
    ideology: string;
    desc: string;
    expire: string;
    traits: string[];
  };
  advisor: {
    enabled: boolean;
    slot: string;
    idea_token: string;
    cost: number;
    traits: string[];
  };
  commander: {
    enabled: boolean;
    rank: 'corps_commander' | 'field_marshal';
    skill: number;
    attack_skill: number;
    defense_skill: number;
    planning_skill: number;
    logistics_skill: number;
    traits: string[];
  };
}

export interface CharacterFile {
  file: string;
  tag: string;
  characters: CharacterData[];
}

export interface FocusNodeData {
  id: string;
  icon: string;
  x: number;
  y: number;
  relative_position_id: string;
  cost: number;
  prerequisites: string[][];
  mutually_exclusive: string[];
  search_filters?: string[];
  available_if_capitulated: boolean;
  cancel_if_invalid: boolean;
  continue_if_invalid: boolean;
  available: AstNode;
  bypass: AstNode;
  select_effect: AstNode;
  completion_reward: AstNode;
  ai_will_do: AstNode;
  extraChildren?: AstNode[];
  locName: string;
  locDesc: string;
}

export interface FocusTreeData {
  id: string;
  isShared?: boolean;
  shared_focuses?: string[];
  default: boolean;
  reset_on_civilwar: boolean;
  country: AstNode;
  continuous_focus_position: { x: number; y: number };
  focuses: FocusNodeData[];
}

export interface FocusFile {
  file: string;
  trees: FocusTreeData[];
}

export interface EventOptionData {
  name: string;
  locName: string;
  ai_chance: AstNode;
  effect: AstNode;
}

export interface EventData {
  type: string;
  id: string;
  title: string;
  desc: string;
  locTitle: string;
  locDesc: string;
  picture: string;
  is_triggered_only: boolean;
  hidden: boolean;
  fire_only_once: boolean;
  major: boolean;
  mean_time_to_happen: AstNode | null;
  trigger: AstNode;
  immediate: AstNode;
  options: EventOptionData[];
}

export interface EventFile {
  file: string;
  namespaces: string[];
  events: EventData[];
}

export interface DecisionCategoryData {
  id: string;
  icon: string;
  priority: number;
  allowed: AstNode;
  visible: AstNode;
  locName: string;
  locDesc: string;
}

export interface DecisionData {
  id: string;
  icon: string;
  cost: number;
  days_remove: number;
  days_re_enable: number;
  fire_only_once: boolean;
  is_good: boolean;
  days_mission_timeout: number | null;
  allowed: AstNode;
  available: AstNode;
  visible: AstNode;
  target_trigger?: AstNode;
  modifier?: AstNode;
  complete_effect: AstNode;
  remove_effect: AstNode;
  timeout_effect: AstNode;
  ai_will_do: AstNode;
  extraChildren?: AstNode[];
  locName: string;
  locDesc: string;
}

export interface DecisionsPayload {
  categories: { file: string; categories: DecisionCategoryData[] }[];
  decisionFiles: { file: string; groups: { category: string; decisions: DecisionData[] }[] }[];
}

export interface IdeaData {
  id: string;
  picture: string;
  removal_cost: number;
  allowed: AstNode;
  allowed_civil_war: AstNode;
  modifiers: { key: string; value: string | number }[];
  extraChildren?: AstNode[];
  locName: string;
  locDesc: string;
}

export interface IdeaFile {
  file: string;
  categories: { category: string; ideas: IdeaData[] }[];
}

export interface OnActionItem {
  hook: string;
  effect: AstNode;
  random_events: AstNode | null;
}

export interface OnActionFile {
  file: string;
  actions: OnActionItem[];
}

export interface ScriptedItem {
  id: string;
  body: AstNode;
}

export interface ScriptedFile {
  file: string;
  items: ScriptedItem[];
}

export interface ValidationIssue {
  severity: 'error' | 'warning';
  module: string;
  file: string;
  itemId?: string;
  quickFix?: { type: 'create_loc'; key: string; defaultValue: string };
  message: string;
}

export interface ValidationResult {
  summary: {
    errors: number;
    warnings: number;
    countries: number;
    states: number;
    focuses: number;
    events: number;
    ideas: number;
  };
  issues: ValidationIssue[];
}

export interface GitStatus {
  gitInstalled: boolean;
  isRepo: boolean;
  branch?: string;
  remoteUrl?: string;
  userName?: string;
  userEmail?: string;
  changedFiles: { status: string; file: string }[];
  ahead?: number;
  behind?: number;
  autoSyncEnabled: boolean;
  syncing: boolean;
  lastSyncAt: string | null;
  lastMessage: string | null;
  lastError: string | null;
}
