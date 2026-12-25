const MAX_SENTENCE_LENGTH = 300;

/** Short pieces start sooner and can be prepared while the previous one plays. */
export function splitSentences(text: string, language: string): string[] {
  const segmenter = new Intl.Segmenter(language, { granularity: "sentence" });
  const sentences: string[] = [];
  for (const { segment } of segmenter.segment(text)) {
    let rest = segment.trim();
    while (rest.length > MAX_SENTENCE_LENGTH) {
      const space = rest.lastIndexOf(" ", MAX_SENTENCE_LENGTH);
      const end = space > 0 ? space : MAX_SENTENCE_LENGTH;
      sentences.push(rest.slice(0, end));
      rest = rest.slice(end).trim();
    }
    // Something like "..." has nothing to say.
    if (/[\p{L}\p{N}]/u.test(rest)) sentences.push(rest);
  }
  return sentences;
}

function words(text: string): string[] {
  return text.toLowerCase().match(/[\p{L}\p{N}']+/gu) ?? [];
}

/** Whether the microphone probably picked up an agent's voice from the speakers. */
export function isEcho(heard: string, spoken: string): boolean {
  const heardWords = words(heard);
  if (heardWords.length === 0) return true;
  const spokenWords = new Set(words(spoken));
  const known = heardWords.filter((word) => spokenWords.has(word)).length;
  return known / heardWords.length >= 0.7;
}

const NAME_VARIANTS: Record<string, string[]> = {
  Maya: ["maia", "mya", "maja"],
  Jonas: ["jonah's", "jonahs", "yonas"],
  Amara: ["amarah", "omara"],
  Leo: ["lio", "leoh"],
  Ines: ["inez", "inés", "innes", "enes"],
  Kenji: ["kenjie", "kenjy", "kenchi"],
};
const NAMES = new Map(
  Object.entries(NAME_VARIANTS).flatMap(([name, variants]) =>
    [name.toLowerCase(), ...variants].map((variant) => [variant, name]),
  ),
);

/** Speech recognition misspells names, but agents answer to the exact ones. */
export function fixNames(text: string): string {
  return text.replace(
    /[\p{L}']+/gu,
    (word) => NAMES.get(word.toLowerCase()) ?? word,
  );
}
