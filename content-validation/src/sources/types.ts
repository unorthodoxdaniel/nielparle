import type { Config } from "../config";
import type { Signal } from "../types";

export interface SourceContext {
  /** Report a non-fatal problem (e.g. one subreddit failed); shown in the digest. */
  warn(message: string): void;
}

export interface Source {
  name: string;
  /** Throw if the source is wholly unusable; the run continues and the digest lists it as failed. */
  fetchSignals(config: Config, ctx?: SourceContext): Promise<Signal[]>;
}

export const cutoffFor = (config: Config) => Date.now() - config.lookback_days * 86_400_000;
