import type { Config } from "../config";
import { autocomplete } from "./autocomplete";
import { hackernews } from "./hackernews";
import { reddit } from "./reddit";
import { rss } from "./rss";
import type { Source } from "./types";
import { youtube } from "./youtube";

/** Register new sources here (see README: "Adding a source"). */
const REGISTRY: { key: keyof Config["sources"]; source: Source }[] = [
  { key: "reddit", source: reddit },
  { key: "hackernews", source: hackernews },
  { key: "rss", source: rss },
  { key: "autocomplete", source: autocomplete },
  { key: "youtube", source: youtube },
];

export const enabledSources = (config: Config): Source[] => REGISTRY.filter((r) => config.sources[r.key].enabled).map((r) => r.source);
export type { Source } from "./types";
