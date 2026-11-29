import { describe, expect, it } from "vitest";
import { readSse } from "./sse";

function streamOf(...chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  });
}

async function collect(stream: ReadableStream<Uint8Array>) {
  const events = [];
  for await (const event of readSse(stream)) events.push(event);
  return events;
}

describe("readSse", () => {
  it("reads events split across chunks and lines ending with CRLF", async () => {
    const events = await collect(
      streamOf(
        'event: sentence\r\ndata: {"te',
        'xt": "Raz."}\r\n\r\nevent: fin',
        'al\ndata: {"a": 1}\n\n',
      ),
    );

    expect(events).toEqual([
      { event: "sentence", data: '{"text": "Raz."}' },
      { event: "final", data: '{"a": 1}' },
    ]);
  });

  it("reads several events delivered in one chunk", async () => {
    const events = await collect(
      streamOf('event: filler\ndata: {"text": "a"}\n\nevent: sentence\ndata: {"text": "b"}\n\n'),
    );

    expect(events.map((e) => e.event)).toEqual(["filler", "sentence"]);
  });

  it("skips keep-alive comments and events without data", async () => {
    const events = await collect(
      streamOf(': ping\n\nevent: sentence\ndata: {"text": "x"}\n\n: ping\n\n'),
    );

    expect(events).toEqual([{ event: "sentence", data: '{"text": "x"}' }]);
  });

  it("decodes Polish characters split inside a multi-byte sequence", async () => {
    const bytes = new TextEncoder().encode('event: sentence\ndata: {"text": "Źródło"}\n\n');
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(bytes.slice(0, 32));
        controller.enqueue(bytes.slice(32));
        controller.close();
      },
    });

    expect(await collect(stream)).toEqual([{ event: "sentence", data: '{"text": "Źródło"}' }]);
  });

  it("handles CRLF split between chunks and data without a space after the colon", async () => {
    const events = await collect(streamOf("event:sentence\r", '\ndata:{"t":1}\r', "\n\r", "\n"));

    expect(events).toEqual([{ event: "sentence", data: '{"t":1}' }]);
  });

  it("drops an incomplete block left at the end of the stream", async () => {
    const events = await collect(
      streamOf('event: sentence\ndata: {"text": "a"}\n\nevent: final\ndata: {}'),
    );

    expect(events.map((e) => e.event)).toEqual(["sentence"]);
  });
});
