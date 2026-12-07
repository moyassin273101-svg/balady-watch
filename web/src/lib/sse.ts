/** One Server-Sent Event (WHATWG HTML "event stream interpretation"). */
export interface SseEvent {
  /** The last `id:` seen so far (sticky across events), null before any. */
  id: string | null;
  /** `event:` field, "message" when absent. */
  event: string;
  data: string;
}

/**
 * Incremental text/event-stream parser: feed decoded chunks, get complete events back.
 * Comments (`: ping`) are ignored; `retry:` is ignored (the client has its own back-off).
 */
export class SseParser {
  private buffer = "";
  private lastId: string | null = null;
  private eventType = "";
  private dataLines: string[] = [];
  /** The previous chunk ended with "\r": a leading "\n" now completes that "\r\n". */
  private afterCR = false;

  feed(chunk: string): SseEvent[] {
    const text = this.afterCR && chunk.startsWith("\n") ? chunk.slice(1) : chunk;
    this.afterCR = chunk.endsWith("\r");
    this.buffer += text;
    const lines = this.buffer.split(/\r\n|\r|\n/);
    // The last piece has no line ending yet.
    this.buffer = lines.pop() ?? "";
    const events: SseEvent[] = [];
    for (const line of lines) {
      const event = this.line(line);
      if (event) events.push(event);
    }
    return events;
  }

  private line(line: string): SseEvent | null {
    if (line === "") return this.dispatch();
    if (line.startsWith(":")) return null;
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    let value = colon === -1 ? "" : line.slice(colon + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    if (field === "data") this.dataLines.push(value);
    else if (field === "event") this.eventType = value;
    else if (field === "id" && !value.includes("\0")) this.lastId = value;
    return null;
  }

  private dispatch(): SseEvent | null {
    const hasData = this.dataLines.length > 0;
    const event: SseEvent = { id: this.lastId, event: this.eventType || "message", data: this.dataLines.join("\n") };
    this.eventType = "";
    this.dataLines = [];
    return hasData ? event : null;
  }
}
