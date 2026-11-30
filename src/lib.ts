import type {
  CategoryId,
  ComparisonStatus,
  CorpusEntry,
  Language,
  OrientationId,
  RegionId,
  UrlState,
} from "./types";
import { Converter } from "opencc-js/t2cn";

export const CATEGORY_ORDER: CategoryId[] = [
  "borrowing",
  "calque_literal",
  "semantic_equivalent",
  "explicitation",
  "hybrid",
];

export const REGION_ORDER: RegionId[] = ["HK", "CN", "TW"];

export const CATEGORY_META: Record<
  CategoryId,
  {
    en: string;
    zh: string;
    shortEn: string;
    shortZh: string;
    color: string;
    soft: string;
    orientation: OrientationId;
  }
> = {
  borrowing: {
    en: "Borrowing / transliteration",
    zh: "借譯／音譯",
    shortEn: "Borrowing",
    shortZh: "借譯",
    color: "#6f5b42",
    soft: "#e9dfcf",
    orientation: "source",
  },
  calque_literal: {
    en: "Calque / literal translation",
    zh: "仿譯／直譯",
    shortEn: "Calque / literal",
    shortZh: "仿譯／直譯",
    color: "#a25538",
    soft: "#f0d9ce",
    orientation: "source",
  },
  semantic_equivalent: {
    en: "Semantic equivalent / modulation",
    zh: "語意對等／轉換",
    shortEn: "Semantic equivalent",
    shortZh: "語意對等",
    color: "#45645c",
    soft: "#dce9e2",
    orientation: "target",
  },
  explicitation: {
    en: "Explicitation",
    zh: "顯化",
    shortEn: "Explicitation",
    shortZh: "顯化",
    color: "#3f6380",
    soft: "#dce8ef",
    orientation: "target",
  },
  hybrid: {
    en: "Hybrid rendering",
    zh: "混合譯法",
    shortEn: "Hybrid",
    shortZh: "混合",
    color: "#8a6a9c",
    soft: "#e9e0ee",
    orientation: "mixed",
  },
};

export const ORIENTATION_META: Record<
  OrientationId,
  { en: string; zh: string; color: string }
> = {
  source: { en: "Source-oriented", zh: "源語導向", color: "#a25538" },
  target: { en: "Target-oriented", zh: "目標語導向", color: "#45645c" },
  mixed: { en: "Mixed", zh: "混合", color: "#8a6a9c" },
};

export const REGION_META: Record<
  RegionId,
  { en: string; zh: string; shortEn: string; shortZh: string; color: string }
> = {
  HK: {
    en: "Hong Kong",
    zh: "香港",
    shortEn: "HK",
    shortZh: "港",
    color: "#6b3fa0",
  },
  TW: {
    en: "Taiwan",
    zh: "臺灣",
    shortEn: "TW",
    shortZh: "臺",
    color: "#1f5fa8",
  },
  CN: {
    en: "Mainland China",
    zh: "中國大陸",
    shortEn: "CN",
    shortZh: "陸",
    color: "#d4512a",
  },
};

export const COMPARISON_META: Record<
  ComparisonStatus,
  { en: string; zh: string; shortEn: string; shortZh: string; color: string }
> = {
  same: {
    en: "Same wording",
    zh: "用詞相同",
    shortEn: "Same",
    shortZh: "相同",
    color: "#3f6f61",
  },
  script_only: {
    en: "Character variant only",
    zh: "僅字形差異",
    shortEn: "Script only",
    shortZh: "字形",
    color: "#809a54",
  },
  partial: {
    en: "Partial overlap",
    zh: "部分重疊",
    shortEn: "Partial",
    shortZh: "部分",
    color: "#b47b37",
  },
  different: {
    en: "Different terminology",
    zh: "用詞不同",
    shortEn: "Different",
    shortZh: "不同",
    color: "#9a3941",
  },
  unpaired: {
    en: "No regional pair",
    zh: "無跨地配對",
    shortEn: "Unpaired",
    shortZh: "未配對",
    color: "#938b80",
  },
};

const twToCn = Converter({ from: "tw", to: "cn" });

const cleanHanText = (value: string): string =>
  value
    .normalize("NFKC")
    .replace(/[（(][^）)]*[）)]/g, "")
    .replace(/[\s，,、；;。·\-—_/]/g, "")
    .trim();

const termVariants = (value: string): string[] => {
  const variants = [value];
  const withoutQualifiers = value.replace(/[（(][^）)]*[）)]/g, "").trim();
  if (withoutQualifiers && withoutQualifiers !== value) {
    variants.push(withoutQualifiers);
  }
  for (const match of value.matchAll(/[（(]([^）)]*)[）)]/g)) {
    variants.push(...match[1].split(/[；;、]/));
  }
  return variants.filter(Boolean);
};

const comparableTerms = (entry: CorpusEntry): string[] =>
  [
    ...entry.target_alternatives,
    ...termVariants(entry.target_text),
  ]
    .map((term) => cleanHanText(twToCn(term)))
    .filter(Boolean);

const rawTerms = (entry: CorpusEntry): string[] =>
  [...entry.target_alternatives, ...termVariants(entry.target_text)]
    .map((term) => cleanHanText(term))
    .filter(Boolean);

const compareTermGroups = (
  leftEntries: CorpusEntry[],
  rightEntries: CorpusEntry[],
): ComparisonStatus => {
  const rawLeft = leftEntries.flatMap(rawTerms);
  const rawRight = rightEntries.flatMap(rawTerms);
  if (rawLeft.some((term) => rawRight.includes(term))) return "same";
  const left = leftEntries.flatMap(comparableTerms);
  const right = rightEntries.flatMap(comparableTerms);
  if (left.some((term) => right.includes(term))) return "script_only";
  if (
    left.some((leftTerm) =>
      right.some(
        (rightTerm) =>
          leftTerm.includes(rightTerm) || rightTerm.includes(leftTerm),
      ),
    )
  ) {
    return "partial";
  }
  return "different";
};

export const annotateRegionalComparisons = (
  entries: CorpusEntry[],
): CorpusEntry[] => {
  const groups = new Map<string, CorpusEntry[]>();
  for (const entry of entries) {
    const key = entry.english_key || entry.source_text.trim().toLowerCase();
    const group = groups.get(key) ?? [];
    group.push(entry);
    groups.set(key, group);
  }

  const statusByKey = new Map<string, ComparisonStatus>();
  const partnersByKey = new Map<string, string[]>();
  const matchedRegionsByKey = new Map<string, RegionId[]>();
  const pairStatusesByKey = new Map<
    string,
    Array<{ regions: [RegionId, RegionId]; status: ComparisonStatus }>
  >();
  for (const [key, group] of groups) {
    const regions = REGION_ORDER.filter((region) =>
      group.some((entry) => entry.region === region),
    );
    if (regions.length < 2) continue;
    const pairStatuses: Array<{
      regions: [RegionId, RegionId];
      status: ComparisonStatus;
    }> = [];
    for (let leftIndex = 0; leftIndex < regions.length; leftIndex += 1) {
      for (
        let rightIndex = leftIndex + 1;
        rightIndex < regions.length;
        rightIndex += 1
      ) {
        const left = regions[leftIndex];
        const right = regions[rightIndex];
        pairStatuses.push({
          regions: [left, right],
          status: compareTermGroups(
            group.filter((entry) => entry.region === left),
            group.filter((entry) => entry.region === right),
          ),
        });
      }
    }
    const pairValues = pairStatuses.map((pair) => pair.status);
    const status: ComparisonStatus =
      pairValues.every((value) => value === "same")
        ? "same"
        : pairValues.every(
              (value) => value === "same" || value === "script_only",
            )
          ? "script_only"
          : pairValues.every((value) => value === "different")
            ? "different"
            : "partial";
    statusByKey.set(key, status);
    matchedRegionsByKey.set(key, regions);
    pairStatusesByKey.set(key, pairStatuses);
    partnersByKey.set(
      key,
      regions.flatMap((region) =>
        group
          .filter((entry) => entry.region === region)
          .map(
            (entry) =>
              `${REGION_META[region].zh}：${entry.target_text}`,
          ),
      ),
    );
  }

  return entries.map((entry) => {
    const key = entry.english_key || entry.source_text.trim().toLowerCase();
    return {
      ...entry,
      comparison_status: statusByKey.get(key) ?? "unpaired",
      comparison_partners: partnersByKey.get(key) ?? [],
      comparison_matched_regions: matchedRegionsByKey.get(key) ?? [],
      comparison_pair_statuses: pairStatusesByKey.get(key) ?? [],
    };
  });
};

export const comparisonSummary = (
  entries: CorpusEntry[],
): { counts: Record<ComparisonStatus, number>; total: number } => {
  const groups = new Map<string, ComparisonStatus>();
  for (const entry of entries) {
    if (!entry.english_key || !entry.comparison_status) continue;
    if (entry.comparison_status === "unpaired") continue;
    groups.set(entry.english_key, entry.comparison_status);
  }
  const counts: Record<ComparisonStatus, number> = {
    same: 0,
    script_only: 0,
    partial: 0,
    different: 0,
    unpaired: 0,
  };
  for (const status of groups.values()) counts[status] += 1;
  return { counts, total: groups.size };
};

export const comparisonCoverageSummary = (
  entries: CorpusEntry[],
): { twoRegions: number; threeRegions: number; total: number } => {
  const coverage = new Map<string, number>();
  for (const entry of entries) {
    if (!entry.english_key || !entry.comparison_matched_regions?.length) continue;
    coverage.set(
      entry.english_key,
      Math.max(
        coverage.get(entry.english_key) ?? 0,
        entry.comparison_matched_regions.length,
      ),
    );
  }
  const values = [...coverage.values()];
  return {
    twoRegions: values.filter((value) => value === 2).length,
    threeRegions: values.filter((value) => value === 3).length,
    total: values.length,
  };
};

export const categoryLabel = (
  category: CategoryId,
  language: Language,
): string => CATEGORY_META[category][language === "en" ? "en" : "zh"];

export const categoryShortLabel = (
  category: CategoryId,
  language: Language,
): string =>
  CATEGORY_META[category][language === "en" ? "shortEn" : "shortZh"];

export const orientationLabel = (
  orientation: OrientationId,
  language: Language,
): string => ORIENTATION_META[orientation][language];

export const formatNumber = (value: number): string =>
  new Intl.NumberFormat("en-US").format(value);

export const percentage = (part: number, total: number): string =>
  total ? `${((part / total) * 100).toFixed(1)}%` : "0.0%";

export const hanLength = (value: string): number =>
  (value.match(/[\u3400-\u9fff]/g) ?? []).length;

export const sourceLength = (value: string): number =>
  Array.from(value.trim()).length;

export const slug = (value: string): string =>
  value
    .normalize("NFKD")
    .replace(/[^\p{L}\p{N}]+/gu, "-")
    .replace(/^-|-$/g, "")
    .toLowerCase();

export const parseRoute = (hash: string): UrlState => {
  const raw = hash.replace(/^#/, "") || "/explorer";
  const [path, search = ""] = raw.split("?");
  const route = path.replace(/^\/|\/$/g, "");
  const knownRoutes = ["explorer", "report", "codebook", "ai-use"] as const;
  return {
    route: (knownRoutes.includes(route as (typeof knownRoutes)[number])
      ? route
      : "explorer") as UrlState["route"],
    params: new URLSearchParams(search),
  };
};

export const buildHash = (
  route: UrlState["route"],
  params: URLSearchParams,
): string => {
  const search = params.toString();
  return `#/${route}${search ? `?${search}` : ""}`;
};

export const makeCsv = (entries: CorpusEntry[]): string => {
  const columns = [
    "id",
    "region",
    "region_label",
    "source_text",
    "target_text",
    "source",
    "category",
    "human_checked",
    "unit",
    "key_term",
    "multi_equivalent",
    "target_primary",
    "orientation",
    "category_confidence",
    "category_evidence",
    "year",
    "update_date",
    "source_url",
    "english_key",
    "comparison_status",
    "comparison_matched_regions",
    "comparison_pair_statuses",
    "review_status",
    "review_note",
    "reviewed_at",
  ];
  const escape = (value: unknown): string => {
    const text = String(value ?? "");
    return /[",\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
  };
  return [
    columns.join(","),
    ...entries.map((entry) =>
      columns
        .map((column) => {
          const value = entry[column as keyof CorpusEntry];
          return escape(
            typeof value === "object" && value !== null
              ? JSON.stringify(value)
              : value,
          );
        })
        .join(","),
    ),
  ].join("\n");
};

export const downloadText = (
  filename: string,
  text: string,
  type = "text/plain;charset=utf-8",
): void => {
  const blob = new Blob(["\uFEFF", text], { type });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
};

export const asset = (path: string): string =>
  `${import.meta.env.BASE_URL}${path.replace(/^\//, "")}`;
