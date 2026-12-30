import { ChatMessage } from "../types";

const KEY_PREFIX = "codescout:chat:";
const MAX_MESSAGES = 40;

function key(repo: string): string {
  return `${KEY_PREFIX}${repo}`;
}

/** Load the saved conversation for a repository. Returns [] on any problem. */
export function loadChat(repo: string): ChatMessage[] {
  if (typeof window === "undefined" || !repo) return [];
  try {
    const raw = window.localStorage.getItem(key(repo));
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (m): m is ChatMessage =>
        !!m &&
        typeof m === "object" &&
        typeof (m as ChatMessage).id === "string" &&
        ((m as ChatMessage).role === "user" || (m as ChatMessage).role === "assistant") &&
        typeof (m as ChatMessage).content === "string"
    );
  } catch {
    return [];
  }
}

/** Save the most recent messages. Storage can be full or blocked, so failures are ignored. */
export function saveChat(repo: string, messages: ChatMessage[]): void {
  if (typeof window === "undefined" || !repo) return;
  try {
    if (messages.length === 0) {
      window.localStorage.removeItem(key(repo));
      return;
    }
    window.localStorage.setItem(key(repo), JSON.stringify(messages.slice(-MAX_MESSAGES)));
  } catch {
    // Quota exceeded or storage disabled: the conversation just won't persist.
  }
}

/** Render a conversation as Markdown, with sources listed under each answer. */
export function chatToMarkdown(repo: string, messages: ChatMessage[]): string {
  const lines: string[] = [`# CodeScout conversation: ${repo}`, ""];
  for (const m of messages) {
    if (m.role === "user") {
      lines.push(`## Question (${m.timestamp})`, "", m.content, "");
    } else {
      lines.push(`## Answer (${m.timestamp})`, "", m.content, "");
      if (m.sources && m.sources.length > 0) {
        lines.push("**Sources**", "");
        for (const s of m.sources) {
          lines.push(`- \`${s.file_path}\` (chunk ${s.chunk_index}, ${Math.round(s.similarity * 100)}% match)`);
        }
        lines.push("");
      }
    }
  }
  return lines.join("\n");
}
