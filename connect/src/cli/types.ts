// connect/src/cli/types.ts

export const EASTER_DIGITS = ["9", "8", "7", "6"] as const;
export type EasterDigit = typeof EASTER_DIGITS[number];

export const KNOWN_COMMANDS = [
  "help", "ls", "check", "kg", "fix", "status", "quote", "top",
  "9", "8", "7", "6",
] as const;
export type CommandName = typeof KNOWN_COMMANDS[number];

export const SYNC_COMMANDS = ["help", "ls", "status", "quote"] as const;
export type SyncCommandName = typeof SYNC_COMMANDS[number];

// NOTE: Keep in sync with wiki_preprocessor/cli_service.py (Task: easter digits).
// Cross-language duplication accepted for MVP — easter eggs rarely change.
export const PRAISE_TEXTS = [
  "Praise Tzeentch!",
  "礼赞万变之主！",
  "Praise the Changer of Ways!",
  "赞美万变之主！",
  "Praise the Lord of Change and Wisdom!",
  "司掌嬗变与真知之上主，荣光永驻！",
  "Glory to the Architect of Fate!",
  "命运织造者，宏图万古长存！",
  "Hail the Great Conspirator!",
  "至伟阴谋之主，万界皆入彀中！",
  "Blessed be the Crystal Labyrinth!",
  "水晶迷宫，圣域无疆，迷途即归途！",
  "Knowledge is power, and change is eternal!",
  "真知即权柄，嬗变乃永恒！",
];

export const BLOOD_TEXTS = [
  "Blood for the Blood God! Skulls for the Skull Throne!",
  "血祭血神，颅献颅座！",
  "Praise Khorne, the Brass King!",
  "礼赞黄铜之主，兵戈之极！",
  "Glory to the Lord of Battles!",
  "荣耀归于战争之王！",
  "Hail the Taker of Skulls!",
  "叩首夺颅之主，死神亦需俯首！",
  "Might is right, and rage is holy!",
  "Khorne cares not from whence the blood flows.",
  "血神不问血出何脉，但求赤潮淹没苍生。",
  "Let the rivers run red, and the earth choke on brass and bone.",
  "愿血河奔流不息，愿厚土窒于铜骨。",
  "In the clash of axes, His voice is heard; in the splitting of skulls, His will is done.",
];

export const NURGLE_TEXTS = [
  "Praise Father Nurgle, the Plague God!",
  "颂赞纳垢慈父，疫病之主，万物归朽之恩主！",
  "Glory to Grandfather Nurgle!",
  "礼赞纳垢祖父，赐福绵延，腐生不息！",
  "Hail the Lord of Decay and Rebirth!",
  "叩首衰朽与复苏之主，枯荣同归，生死一梦！",
  "Blessed be the Garden of Nurgle!",
  "福哉纳垢圣园，疫疠繁花，脓血为露！",
  "In His cauldron, all afflictions are brewed with love.",
  "圣釜熬煮万般苦，皆是慈父舐犊情。",
  "From decay comes life, and from despair comes hope.",
  "朽肉生华，疫骸孕灵；绝望之渊，乃见慈恩。",
  "Embrace the rot, for it is the embrace of the Father.",
  "His gifts are many, and His love is endless. We are but vessels for His blessings.",
  "The fly buzzes, the maggot feasts, and in their joy, we find salvation.",
];

export const SLAANESH_TEXTS = [
  "Praise Slaanesh, the Prince of Pleasure!",
  "礼赞欢愉王子色孽！",
  "Glory to the Lord of Excess!",
  "荣光归于过剩之主，穷极奢靡，欲壑成圣！",
  "Hail the Dark Prince of Pain and Ecstasy!",
  "叩首暗渊王储，痛楚为弦，狂喜为歌！",
  "Blessed be She Who Thirsts!",
  "In His six circles, perfection is forged through agony.",
  "Pain is but the chisel that sculpts perfection; pleasure is the masterpiece revealed.",
  "痛楚乃雕琢至美之凿，欢愉即神作不朽之瞬；肌理寸裂，方见圣颜。",
  "Deny nothing, experience all. To abstain is the only true sin.",
  "The scream of the dying is the sweetest symphony; let the galaxy sing for Him.",
  "Flesh is but clay, and desire is the fire. Let us burn, and be remade in His image.",
  "A single drop of His nectar is worth an ocean of mortal sorrow.",
];

export const EASTER_TEXTS: Record<EasterDigit, readonly string[]> = {
  "9": PRAISE_TEXTS,
  "8": BLOOD_TEXTS,
  "7": NURGLE_TEXTS,
  "6": SLAANESH_TEXTS,
};

export type ParsedCommand =
  | { type: "empty" }
  | { type: "unknown"; cmd: string }
  | { type: "easter"; digit: EasterDigit }
  | { type: "chain"; commands: CommandName[]; arg: string | null };

export interface UserSettings {
  quoteEnabled: boolean;
}

export interface NotifyPayload {
  userId: string;
  taskId: string;
  status: "completed" | "failed" | "timeout" | "queued" | "running";
  message: string;
  contextToken?: string;
}

export interface DispatchResponse {
  status: "completed" | "queued";
  task_id: string | null;
  result: string | null;
}
