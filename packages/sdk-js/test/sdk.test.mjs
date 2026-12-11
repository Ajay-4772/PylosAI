import assert from "node:assert/strict";
import test from "node:test";
import { PylosAIClient } from "../dist/index.js";

test("PylosAIClient non-streaming completion surfaces trace & cache headers", async () => {
  const mockFetch = async () =>
    new Response(
      JSON.stringify({
        id: "cmpl-js-1",
        model: "gpt-4o",
        choices: [{ index: 0, message: { role: "assistant", content: "Hello JS" }, finish_reason: "stop" }],
      }),
      {
        status: 200,
        headers: {
          "Content-Type": "application/json",
          "X-Request-ID": "req_js_1",
          "X-Cache": "MISS",
        },
      },
    );

  const client = new PylosAIClient({ apiKey: "pyl_live_test", fetchImpl: mockFetch });
  const res = await client.chat.completions.create({
    model: "gpt-4o",
    messages: [{ role: "user", content: "Hi" }],
  });

  assert.equal(res.choices[0].message.content, "Hello JS");
  assert.equal(res.requestId, "req_js_1");
  assert.equal(res.cacheStatus, "MISS");
});

test("PylosAIClient streams SSE chunks", async () => {
  const sse =
    'data: {"id":"1","model":"gpt-4o","choices":[{"index":0,"delta":{"content":"Streamed"},"finish_reason":null}]}\n\n' +
    "data: [DONE]\n\n";

  const mockFetch = async () =>
    new Response(sse, { status: 200, headers: { "Content-Type": "text/event-stream" } });

  const client = new PylosAIClient({ apiKey: "pyl_live_test", fetchImpl: mockFetch });
  const stream = await client.chat.completions.create({
    model: "gpt-4o",
    messages: [{ role: "user", content: "Hi" }],
    stream: true,
  });

  const chunks = [];
  for await (const chunk of stream) {
    chunks.push(chunk);
  }
  assert.equal(chunks.length, 1);
  assert.equal(chunks[0].choices[0].delta.content, "Streamed");
});
