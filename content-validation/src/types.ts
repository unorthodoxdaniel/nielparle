export interface Signal {
  source: string; // "reddit", "hn", "rss", ...
  url: string;
  title: string;
  text?: string; // body/excerpt, truncated
  engagement?: number; // upvotes, comments, etc. normalized where possible
  publishedAt?: string; // ISO 8601
}

export type IdeaStatus = "new" | "shortlisted" | "testing" | "won" | "parked";
export const IDEA_STATUSES: IdeaStatus[] = ["new", "shortlisted", "testing", "won", "parked"];

export interface SourceFailure {
  source: string;
  error: string;
}
