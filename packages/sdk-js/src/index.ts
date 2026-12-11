export interface ChatMessage {
  role: "system" | "developer" | "user" | "assistant" | "tool";
  content: string | Array<Record<string, unknown>> | null;
}

export interface ChatCompletionParams {
  model: string;
  messages: ChatMessage[];
  temperature?: number;
  max_tokens?: number;
  stream?: boolean;
}

export interface ChatCompletionResponse {
  id: string;
  model: string;
  choices: Array<{ index: number; message: ChatMessage; finish_reason: string | null }>;
  usage?: { prompt_tokens: number; completion_tokens: number; total_tokens: number };
  requestId?: string | null;
  cacheStatus?: string | null;
}

export interface ChatCompletionChunk {
  id: string;
  model: string;
  choices: Array<{
    index: number;
    delta: { role?: string; content?: string };
    finish_reason: string | null;
  }>;
}

export class PylosAISDKError extends Error {
  status: number;
  requestId: string | null;

  constructor(message: string, status: number, requestId: string | null = null) {
    super(message);
    this.name = "PylosAISDKError";
    this.status = status;
    this.requestId = requestId;
  }
}

export class PylosAIClient {
  private readonly apiKey: string;
  private readonly baseUrl: string;
  private readonly fetchImpl: typeof fetch;

  readonly chat: {
    completions: {
      create: (
        params: ChatCompletionParams,
      ) => Promise<ChatCompletionResponse | AsyncGenerator<ChatCompletionChunk>>;
    };
  };

  constructor(options: { apiKey: string; baseUrl?: string; fetchImpl?: typeof fetch }) {
    this.apiKey = options.apiKey;
    this.baseUrl = (options.baseUrl ?? "http://localhost:8000").replace(/\/+$/, "");
    this.fetchImpl = options.fetchImpl ?? fetch;
    this.chat = {
      completions: {
        create: (params) => this.createChatCompletion(params),
      },
    };
  }

  private async createChatCompletion(
    params: ChatCompletionParams,
  ): Promise<ChatCompletionResponse | AsyncGenerator<ChatCompletionChunk>> {
    const res = await this.fetchImpl(`${this.baseUrl}/v1/chat/completions`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${this.apiKey}`,
      },
      body: JSON.stringify(params),
    });

    if (!res.ok) {
      throw new PylosAISDKError(await res.text(), res.status, res.headers.get("X-Request-ID"));
    }

    if (!params.stream) {
      const data = (await res.json()) as ChatCompletionResponse;
      return {
        ...data,
        requestId: res.headers.get("X-Request-ID"),
        cacheStatus: res.headers.get("X-Cache"),
      };
    }

    return this.streamSse(res);
  }

  private async *streamSse(res: Response): AsyncGenerator<ChatCompletionChunk> {
    if (!res.body) return;
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";
      for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed.startsWith("data:")) continue;
        const raw = trimmed.slice(5).trim();
        if (raw === "[DONE]") return;
        yield JSON.parse(raw) as ChatCompletionChunk;
      }
    }
  }
}
