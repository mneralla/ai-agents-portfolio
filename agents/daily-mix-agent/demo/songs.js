// Invented songs, artists and chart positions. Nothing here is a real track.
const song = (title, artist, key, bpm, tiktok, us, extra = {}) => ({
  title, artist, key, bpm, tiktok, us, tiktokLists: 1, keySources: [key, key], beat: "4/4", ...extra,
});

export const SONGS = [
  song("Jingle Static", "The Tinsel Unit", "8B", 118, 1, 2, { holiday: true }),
  song("oh no my toast (sound)", "kitchen clip", "3A", 100, 2, null, { sound: true }),
  song("Porch Light", "Mira Vale", "5A", 86, 3, 41, { tiktokLists: 2 }),
  song("Slow Carousel", "Oak & Ember", "9B", 62, 4, 18, { beat: "12/8" }),
  song("Neon Laundry", "Dot Matrix", "8A", 128, 5, 23, { tiktokLists: 2 }),
  song("Satellite Kid", "June Harbor", "2A", 104, 6, 77, { keySources: ["2A", "11B"] }),
  song("Kites at Dusk", "Kite Season", "5B", 88, 7, null, { tiktokLists: 2 }),
  song("Glass Elevator", "Nova Reyes", "11B", 97, 8, null),
  song("Good Trouble", "The Side Doors", "4A", 87, 9, 63),
  song("Velvet Alarm", "Lune", "8B", 124, 14, 52),
  song("Two Left Feet", "Pocket Disco", "8A", 133, 19, 30),
  song("Rewind Me", "Mira Vale", "5A", 172, 22, 35),
  song("Cherry Cola Motel", "Sunday Drivers", "4A", 91, null, 12),
  song("Backseat Radio", "Oak & Ember", "5B", 94, null, 27),
  song("Hometown Echo", "Ada Quill", "5A", 90, null, 45, { keySources: ["5A", "10B"] }),
  song("Halfway Home", "June Harbor", "6A", 84, null, 16),
  song("Midnight Bodega", "Nova Reyes", "8B", 139, null, 9),
  song("Static Heart", "Dot Matrix", "9A", 126, null, 21),
  song("Low Tide", "Lune", "7A", 122, null, 58, { keySources: ["7A"] }),
  song("Window Seat", "Kite Season", "4A", 80, null, 44, { keySources: ["4A"], beat: null }),
  song("Dizzy", "Pocket Disco", "8A", 146, null, 5),
  song("Tangerine", "The Side Doors", "1A", 112, null, 14),
  song("Soft Launch", "Sunday Drivers", "12A", 110, null, 33),
  song("Overcast", "Juniper Row", "1B", 115, null, 48),
  song("Good Morning, Stranger", "Juniper Row", "3B", 101, null, 37),
  song("Last Train Out", "Harlow Finch", "10B", 120, null, 26),
  song("Skyline Blues", "Harlow Finch", "6B", 92, null, 61),
  song("Borrowed Time", "Ada Quill", "12B", 107, null, 39),
  song("Fever Dream Diner", "Ada Quill", "2B", 98, null, 55),
  song("Old Photographs", "Harlow Finch", "5A", 89, null, null),
];

// A pair the user has already made, so it must never come back.
export const MADE = [["Neon Laundry", "Velvet Alarm"]];
