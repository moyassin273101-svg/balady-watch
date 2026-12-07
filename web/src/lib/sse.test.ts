import { describe, expect, it } from "vitest";

import { SseParser } from "./sse";

describe("SseParser", () => {
  it("parses id, event and JSON data", () => {
    const parser = new SseParser();
    expect(parser.feed('id: 7\nevent: agent_step\ndata: {"id":1}\n\n')).toEqual([
      { id: "7", event: "agent_step", data: '{"id":1}' },
    ]);
  });

  it("joins multi-line data and defaults the event type", () => {
    expect(new SseParser().feed("data: a\ndata: b\n\n")).toEqual([{ id: null, event: "message", data: "a\nb" }]);
  });

  it("handles events split across chunks and CRLF line endings", () => {
    const parser = new SseParser();
    expect(parser.feed("id: 1\r\nevent: ca")).toEqual([]);
    expect(parser.feed("se\r\ndata: {}\r")).toEqual([]);
    expect(parser.feed("\n\r\n")).toEqual([{ id: "1", event: "case", data: "{}" }]);
  });

  it("does not split one event when CRLF is cut between chunks", () => {
    const parser = new SseParser();
    expect(parser.feed("data: x\r")).toEqual([]);
    expect(parser.feed("\ndata: y\n\n")).toEqual([{ id: null, event: "message", data: "x\ny" }]);
  });

  it("ignores ping comments and events without data", () => {
    expect(new SseParser().feed(": ping\n\nevent: x\n\n")).toEqual([]);
  });

  it("keeps the last id for later events", () => {
    const parser = new SseParser();
    const events = parser.feed("id: 5\ndata: a\n\ndata: b\n\n");
    expect(events.map((e) => e.id)).toEqual(["5", "5"]);
  });

  it("accepts a field without a space after the colon", () => {
    expect(new SseParser().feed("event:task\ndata:{}\n\n")).toEqual([{ id: null, event: "task", data: "{}" }]);
  });
});
