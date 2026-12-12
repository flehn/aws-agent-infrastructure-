import { FormEvent, useEffect, useState } from "react";
import {
  expireSession,
  getStoredAccessToken,
  handleOAuthCallback,
  isCognitoConfigured,
  scheduleTokenExpiration,
  startCognitoLogin,
  startCognitoLogout,
  startCognitoSignup,
  subscribeSessionExpired,
} from "./lib/auth";

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api";

export function App() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [prompt, setPrompt] = useState("");
  const [sessionId, setSessionId] = useState<string>(() => crypto.randomUUID());
  const [accessToken, setAccessToken] = useState<string | null>(() => getStoredAccessToken());
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const cognitoReady = isCognitoConfigured();

  useEffect(() => {
    return subscribeSessionExpired((reason) => {
      setAccessToken(null);
      setLoading(false);
      setError(reason);
    });
  }, []);

  useEffect(() => {
    if (!accessToken) return;
    return scheduleTokenExpiration(accessToken, () => {
      expireSession("Your session has expired. Please sign in again.");
    });
  }, [accessToken]);

  useEffect(() => {
    handleOAuthCallback()
      .then((token) => {
        const activeToken = token ?? getStoredAccessToken();
        setAccessToken(activeToken);
        if (activeToken) setError(null);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Authentication callback failed");
      });
  }, []);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const trimmed = prompt.trim();
    if (!trimmed || loading) return;

    setError(null);
    setPrompt("");
    setMessages((prev) => [...prev, { role: "user", content: trimmed }]);
    setLoading(true);

    try {
      const headers: Record<string, string> = {
        "Content-Type": "application/json",
      };
      if (accessToken) {
        headers.Authorization = `Bearer ${accessToken}`;
      }

      const res = await fetch(`${API_BASE}/invocations`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          prompt: trimmed,
          session_id: sessionId,
        }),
      });

      if (res.status === 401) {
        const expiredMessage = "Your session has expired. Please sign in again.";
        expireSession(expiredMessage);
        throw new Error(expiredMessage);
      }

      if (!res.ok) {
        throw new Error(`Request failed (${res.status}): ${await res.text()}`);
      }

      const data = (await res.json()) as { response: string; session_id: string };
      setSessionId(data.session_id);
      setMessages((prev) => [...prev, { role: "assistant", content: data.response }]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error invoking agent");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="layout">
      <header className="header">
        <div>
          <h1>AWS Bedrock AgentCore</h1>
          <p className="subtitle">Cognito PKCE Auth · CloudFront/ALB Edge · AgentCore Runtime · DynamoDB</p>
        </div>
        <div className="actions">
          {cognitoReady ? (
            accessToken ? (
              <button type="button" className="button secondary" onClick={startCognitoLogout}>
                Sign out
              </button>
            ) : (
              <>
                <button
                  type="button"
                  className="button secondary"
                  onClick={() => void startCognitoSignup()}
                >
                  Sign up
                </button>
                <button
                  type="button"
                  className="button primary"
                  onClick={() => void startCognitoLogin()}
                >
                  Sign in with Cognito
                </button>
              </>
            )
          ) : (
            <span className="badge">Configure VITE_COGNITO_*</span>
          )}
          <button
            type="button"
            className="button secondary"
            onClick={() => {
              setMessages([]);
              setSessionId(crypto.randomUUID());
              setError(null);
            }}
          >
            New Session
          </button>
        </div>
      </header>

      <main className="chat">
        {messages.length === 0 ? (
          <div className="empty">
            Send a prompt to invoke <code>{API_BASE}/invocations</code>.
          </div>
        ) : (
          messages.map((msg, idx) => (
            <div key={idx} className={`bubble ${msg.role}`}>
              <span className="role">{msg.role}</span>
              <p>{msg.content}</p>
            </div>
          ))
        )}
        {loading && <div className="bubble assistant">Thinking...</div>}
        {error && <div className="error">{error}</div>}
      </main>

      <form className="composer" onSubmit={handleSubmit}>
        <input
          type="text"
          placeholder="Ask your agent anything..."
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          disabled={loading}
        />
        <button type="submit" className="button primary" disabled={loading || !prompt.trim()}>
          Send
        </button>
      </form>
    </div>
  );
}
