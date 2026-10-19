import Anthropic from "@anthropic-ai/sdk";
import type { z } from "zod";

export interface LlmClient {
  complete(args: { system: string; user: string; maxTokens: number }): Promise<{ text: string; inputTokens: number; outputTokens: number }>;
}

let client: LlmClient | undefined;
const usage = { input: 0, output: 0 };

/** Swap the model client (used by tests). */
export function setLlmClient(c: LlmClient | undefined) {
  client = c;
}

export const resetUsage = () => {
  usage.input = 0;
  usage.output = 0;
};
export const getUsage = () => ({ ...usage });

export function estimateCostUsd(inputPerMtok: number, outputPerMtok: number): number {
  return (usage.input * inputPerMtok + usage.output * outputPerMtok) / 1_000_000;
}

function anthropicClient(): LlmClient {
  const apiKey = process.env.ANTHROPIC_API_KEY;
  const model = process.env.ANTHROPIC_MODEL;
  if (!apiKey) throw new Error("ANTHROPIC_API_KEY is not set");
  if (!model) throw new Error("ANTHROPIC_MODEL is not set (put the model id in your env, it is intentionally not hardcoded)");
  const sdk = new Anthropic({ apiKey });
  return {
    async complete({ system, user, maxTokens }) {
      const res = await sdk.messages.create({ model, max_tokens: maxTokens, system, messages: [{ role: "user", content: user }] });
      const text = res.content.map((b) => (b.type === "text" ? b.text : "")).join("");
      return { text, inputTokens: res.usage.input_tokens, outputTokens: res.usage.output_tokens };
    },
  };
}

function extractJson(text: string): unknown {
  const fenced = text.match(/```(?:json)?\s*([\s\S]*?)```/);
  const body = (fenced ? fenced[1] : text).trim();
  const start = body.search(/[{[]/);
  const end = Math.max(body.lastIndexOf("}"), body.lastIndexOf("]"));
  if (start === -1 || end <= start) throw new Error("no JSON found in model output");
  return JSON.parse(body.slice(start, end + 1));
}

/**
 * Asks the model for JSON matching `schema`. On invalid output, retries once,
 * telling the model what was wrong.
 */
export async function askJson<T>(schema: z.ZodType<T>, args: { system: string; user: string; maxTokens?: number }): Promise<T> {
  client ??= anthropicClient();
  const system = `${args.system}\n\nRespond with a single JSON value only: no prose, no markdown fences.`;
  let user = args.user;
  let lastError = "";
  for (let attempt = 0; attempt < 2; attempt++) {
    const res = await client.complete({ system, user, maxTokens: args.maxTokens ?? 4000 });
    usage.input += res.inputTokens;
    usage.output += res.outputTokens;
    try {
      const parsed = schema.safeParse(extractJson(res.text));
      if (parsed.success) return parsed.data;
      lastError = parsed.error.issues.slice(0, 5).map((i) => `${i.path.join(".") || "(root)"}: ${i.message}`).join("; ");
    } catch (err) {
      lastError = err instanceof Error ? err.message : String(err);
    }
    user = `${args.user}\n\nYour previous reply was rejected (${lastError}). Reply again with valid JSON only, matching the requested shape exactly.`;
  }
  throw new Error(`LLM returned invalid JSON twice: ${lastError}`);
}
