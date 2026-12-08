import { readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

/**
 * User-facing Arabic is Modern Standard Arabic, not Egyptian colloquial (CLAUDE.md "Code
 * rules"). Same word list and prefixes as the backend's tests/test_arabic_copy.py: every
 * string in ar.json, and every Arabic string literal in src (outside comments and tests).
 */
const SRC = fileURLToPath(new URL("..", import.meta.url));

const DIACRITICS = /[ً-ْـ]/g;
const WORD = /[ء-ي]+/g;
const COLLOQUIAL = new Set([
  "ده", "دي", "دا", "مش", "عشان", "علشان", "بتاع", "بتاعة", "بتاعت", "بتوع", "لسه", "لسا",
  "إزاي", "ازاي", "دلوقتي", "دلوقت", "مفيش", "مافيش", "كده", "كدا", "تاني", "تانية", "بس",
  "عايز", "عاوز", "حاجة", "ليك", "ليكي", "ليها", "ليه", "إيه", "ايه", "فين", "امتى", "إمتى",
  "زرار", "اللينك", "لينك", "شغال", "شغالة", "مستني", "مستنية", "محتاج", "محتاجة", "خلاص",
  "برضه", "بقى", "أكتر", "اكتر", "شوية", "مينفعش", "ماينفعش", "ملوش", "مالهاش", "مالوش",
  "لحد", "لازم", "اللي", "إللي", "غلط", "فاضي", "خلي", "خليه",
]);
/** Colloquial verb prefixes: "اتـ" (passive past), "هيـ" (future), "بيتـ"/"بتتـ" (present). */
const PREFIXES = /^(ات|هيت|هيب|هيق|بيت|بتت|ماا)/;
const STANDARD_WORDS = new Set([
  "اتصال", "اتصالات", "اتصل", "اتجاه", "اتجاهات", "اتفاق", "اتفاقية", "اتفاقيات", "اتخاذ",
  "اتحاد", "اتباع", "اتساع", "اتهام", "اتضح", "اتسق", "اتكال", "بيت",
]);

function colloquialWords(text: string): string[] {
  const words = text.replace(DIACRITICS, "").match(WORD) ?? [];
  return words.filter((word) => {
    const bare = "وف".includes(word[0]) && word.length > 3 ? word.slice(1) : word;
    if (COLLOQUIAL.has(word) || COLLOQUIAL.has(bare)) return true;
    return PREFIXES.test(bare) && !STANDARD_WORDS.has(bare);
  });
}

function messages(node: unknown, key = ""): [string, string][] {
  if (typeof node === "string") return [[key, node]];
  return Object.entries(node as Record<string, unknown>).flatMap(([k, v]) => messages(v, key ? `${key}.${k}` : k));
}

function sourceFiles(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) return entry.name === "i18n" ? [] : sourceFiles(path);
    return /\.tsx?$/.test(entry.name) && !/\.test\.tsx?$/.test(entry.name) && !entry.name.endsWith(".d.ts") ? [path] : [];
  });
}

const LITERAL = /(["'`])((?:(?!\1).)*[ء-ي](?:(?!\1).)*)\1/g;

function codeLiterals(): [string, string][] {
  return sourceFiles(SRC).flatMap((file) =>
    readFileSync(file, "utf-8")
      .split("\n")
      .flatMap((line, index): [string, string][] => {
        if (/^\s*(\/\/|\*|\/\*)/.test(line)) return [];
        const where = `${relative(SRC, file)}:${index + 1}`;
        return [...line.matchAll(LITERAL)].map((match): [string, string] => [where, match[2]]);
      }),
  );
}

function offenders(entries: [string, string][]): string[] {
  return entries.flatMap(([where, text]) => {
    const hits = colloquialWords(text);
    return hits.length ? [`${where}: ${hits.join("، ")}`] : [];
  });
}

describe("Arabic copy is Modern Standard Arabic", () => {
  it("ar.json has no colloquial words", () => {
    const ar = JSON.parse(readFileSync(join(SRC, "i18n", "ar.json"), "utf-8")) as unknown;
    expect(offenders(messages(ar))).toEqual([]);
  });

  it("Arabic strings in the code have no colloquial words", () => {
    const literals = codeLiterals();
    expect(literals.length).toBeGreaterThan(0);
    expect(offenders(literals)).toEqual([]);
  });

  it.each([
    "المهمة دي مش متعيّنة ليك", "اتعيّنت لك مهمة جديدة", "اللينك ده مش صحيح", "عشان تتعدّل",
    "التحقق هيتعاد", "الاعتمادات بتتاخد من الزرار", "لسه", "إزاي", "حدّث الروبوت بتاع الحساب",
    "حاول تاني", "اتقفلت الصفحة", "لازم تحدد",
  ])("catches colloquial: %s", (text) => {
    expect(colloquialWords(text)).not.toEqual([]);
  });

  it.each([
    "هذه المهمة غير مسندة إليك", "أُسندت إليك مهمة جديدة", "الرابط غير صالح",
    "لا يوجد اتصال بالخدمة", "الملاحظة أطول من الحد المسموح", "يجب اتخاذ القرار",
  ])("allows standard: %s", (text) => {
    expect(colloquialWords(text)).toEqual([]);
  });
});
