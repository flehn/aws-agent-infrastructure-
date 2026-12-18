import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AuthMode, AuthView } from "./components/AuthView";
import { ProfilePage } from "./components/ProfilePage";
import {
  clearSession,
  expireSession,
  getAuthConfig,
  getStoredAccessToken,
  handleOAuthCallback,
  isCognitoConfigured,
  isDirectCognitoConfigured,
  scheduleTokenExpiration,
  subscribeSessionExpired,
} from "./lib/auth";
import { cognitoGlobalSignOut } from "./lib/cognitoIdp";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
}

type AppView = "workspace" | "profile" | AuthMode;

function resolveViewFromLocation(): AppView {
  const path = window.location.pathname.replace(/\/+$/, "").toLowerCase();
  const hash = window.location.hash.replace(/^#\/?/, "").toLowerCase();
  const queryPage = new URLSearchParams(window.location.search).get("page")?.toLowerCase() ?? "";
  if (path === "/login" || hash === "login" || queryPage === "login") return "login";
  if (
    path === "/register" ||
    path === "/signup" ||
    hash === "register" ||
    hash === "signup" ||
    queryPage === "register"
  ) {
    return "register";
  }
  if (
    path === "/forgot-password" ||
    path === "/forgot_password" ||
    hash === "forgot-password" ||
    hash === "forgot_password" ||
    queryPage === "forgot_password"
  ) {
    return "forgot_password";
  }
  if (path === "/profile" || hash === "profile" || queryPage === "profile") {
    return "profile";
  }
  return "workspace";
}

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api";

const STARTER_PROMPTS = [
  "Summarize the capabilities and architecture of this Bedrock AgentCore runtime.",
  "Walk me through how Cognito PKCE tokens are verified at the Edge BFF.",
  "Run a quick diagnostic check and describe what session state is persisted.",
];

export function App() {
  const [view, setViewState] = useState<AppView>(() => resolveViewFromLocation());
  const setView = useCallback((next: AppView) => {
    setViewState(next);
    const hashSegment = next === "forgot_password" ? "forgot-password" : next;
    const targetHash = next === "workspace" ? "" : `#/${hashSegment}`;
    if (window.location.hash !== targetHash) {
      window.history.replaceState(
        null,
        "",
        `${window.location.pathname}${window.location.search}${targetHash}`
      );
    }
  }, []);

  useEffect(() => {
    const onRouteChange = () => setViewState(resolveViewFromLocation());
    window.addEventListener("hashchange", onRouteChange);
    window.addEventListener("popstate", onRouteChange);
    return () => {
      window.removeEventListener("hashchange", onRouteChange);
      window.removeEventListener("popstate", onRouteChange);
    };
  }, []);

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [prompt, setPrompt] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [sessionId, setSessionId] = useState<string>(() => crypto.randomUUID());
  const [accessToken, setAccessToken] = useState<string | null>(() => getStoredAccessToken());
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);

  const promptInputRef = useRef<HTMLInputElement | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const cognitoReady = isCognitoConfigured() || isDirectCognitoConfigured();

  useEffect(() => {
    if (!mobileDrawerOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMobileDrawerOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [mobileDrawerOpen]);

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

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, loading]);

  const filteredMessages = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return messages;
    return messages.filter(
      (m) => m.content.toLowerCase().includes(q) || m.role.toLowerCase().includes(q)
    );
  }, [messages, searchQuery]);

  const filteredStarters = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return STARTER_PROMPTS;
    return STARTER_PROMPTS.filter((item) => item.toLowerCase().includes(q));
  }, [searchQuery]);

  const turnCount = useMemo(
    () => messages.filter((m) => m.role === "user").length,
    [messages]
  );

  function handleNewSession() {
    setMessages([]);
    setSearchQuery("");
    setSessionId(crypto.randomUUID());
    setError(null);
    setTimeout(() => promptInputRef.current?.focus(), 40);
  }

  function handleAuthenticated(token: string) {
    setAccessToken(token);
    setError(null);
    setView("workspace");
  }

  function resetLocalSessionState() {
    clearSession();
    setAccessToken(null);
    setMessages([]);
    setSessionId(crypto.randomUUID());
    setError(null);
  }

  function handleSignOut() {
    const tokenToRevoke = accessToken;
    resetLocalSessionState();
    void cognitoGlobalSignOut(getAuthConfig(), tokenToRevoke);
    setView("login");
  }

  function handleAccountDeleted() {
    resetLocalSessionState();
    setView("login");
  }

  async function submitPrompt(rawPrompt: string) {
    const trimmed = rawPrompt.trim();
    if (!trimmed || loading) return;

    setError(null);
    setPrompt("");
    setMessages((prev) => [
      ...prev,
      { id: crypto.randomUUID(), role: "user", content: trimmed },
    ]);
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
      setMessages((prev) => [
        ...prev,
        { id: crypto.randomUUID(), role: "assistant", content: data.response },
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error invoking agent");
    } finally {
      setLoading(false);
    }
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    await submitPrompt(prompt);
  }

  if (view === "login" || view === "register" || view === "forgot_password") {
    return (
      <AuthView
        mode={view}
        brandName="AgentCore"
        brandSubtitle="AWS Bedrock · Cognito Auth"
        onModeChange={(nextMode) => setView(nextMode)}
        onAuthenticated={handleAuthenticated}
        onBack={() => setView("workspace")}
      />
    );
  }

  return (
    <div className="shell">
      <header className="topbar">
        <div className="topbar-left">
          {view === "workspace" && (
            <button
              type="button"
              className="mobile-menu-btn"
              aria-label="Open workspace menu"
              aria-expanded={mobileDrawerOpen}
              onClick={() => setMobileDrawerOpen(true)}
            >
              <svg viewBox="0 0 20 20" width="18" height="18" fill="none" aria-hidden="true">
                <path
                  d="M3 5.5H17M3 10H17M3 14.5H17"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                />
              </svg>
            </button>
          )}
          <div
            className="brand-block"
            role="button"
            tabIndex={0}
            style={{ cursor: "pointer" }}
            onClick={() => setView("workspace")}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                setView("workspace");
              }
            }}
          >
            <div className="brand-mark" aria-hidden="true">
              <svg viewBox="0 0 24 24" width="16" height="16" fill="none">
                <rect x="4" y="4" width="16" height="16" rx="1" stroke="currentColor" strokeWidth="1.5" />
                <path
                  d="M9 15L15 9M15 9H10.5M15 9V13.5"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </div>
            <div>
              <h1>AgentCore</h1>
              <p className="subtitle">AWS Bedrock · Cognito PKCE · Edge BFF</p>
            </div>
          </div>
        </div>

        <div className="topbar-actions">
          {accessToken ? (
            <>
              <button
                id="btn-open-profile"
                type="button"
                className={
                  view === "profile"
                    ? "button primary hide-mobile-xs"
                    : "button secondary hide-mobile-xs"
                }
                onClick={() => setView("profile")}
              >
                Profile
              </button>
              <button
                type="button"
                className="button secondary hide-mobile-xs"
                onClick={handleSignOut}
              >
                Sign out
              </button>
            </>
          ) : (
            <>
              <button
                id="btn-open-register"
                type="button"
                className="button secondary hide-mobile-xs"
                onClick={() => setView("register")}
              >
                Register
              </button>
              <button
                id="btn-open-login"
                type="button"
                className="button primary"
                onClick={() => setView("login")}
              >
                Sign in
              </button>
            </>
          )}

          {view === "workspace" && (
            <button type="button" className="button secondary" onClick={handleNewSession}>
              <span className="label-desktop">New Session</span>
              <span className="label-mobile">New</span>
            </button>
          )}
        </div>
      </header>

      {error && view === "workspace" && (
        <div className="error-banner" role="alert">
          <span>{error}</span>
          <button
            type="button"
            className="error-dismiss"
            onClick={() => setError(null)}
            aria-label="Dismiss error"
          >
            ×
          </button>
        </div>
      )}

      {view === "profile" ? (
        <ProfilePage
          accessToken={accessToken}
          onBack={() => setView("workspace")}
          onSignOut={handleSignOut}
          onRequireSignIn={() => setView("login")}
          onAccountDeleted={handleAccountDeleted}
        />
      ) : (
      <main className="workspace">
        {mobileDrawerOpen && (
          <div
            className="mobile-drawer-backdrop"
            aria-hidden="true"
            onClick={() => setMobileDrawerOpen(false)}
          />
        )}
        <aside
          className={mobileDrawerOpen ? "sidebar is-open" : "sidebar"}
          aria-label="Session overview and search"
        >
          <div className="mobile-drawer-head">
            <span className="mobile-drawer-title">Workspace</span>
            <button
              type="button"
              className="mobile-drawer-close"
              aria-label="Close workspace menu"
              onClick={() => setMobileDrawerOpen(false)}
            >
              ×
            </button>
          </div>
          {accessToken ? (
            <div className="mobile-drawer-auth">
              <button
                id="btn-mobile-open-profile"
                type="button"
                className="button secondary"
                onClick={() => {
                  setMobileDrawerOpen(false);
                  setView("profile");
                }}
              >
                Profile
              </button>
              <button
                type="button"
                className="button secondary"
                onClick={() => {
                  setMobileDrawerOpen(false);
                  handleSignOut();
                }}
              >
                Sign out
              </button>
            </div>
          ) : (
            <div className="mobile-drawer-auth">
              <button
                type="button"
                className="button primary"
                onClick={() => {
                  setMobileDrawerOpen(false);
                  setView("login");
                }}
              >
                Sign in
              </button>
              <button
                type="button"
                className="button secondary"
                onClick={() => {
                  setMobileDrawerOpen(false);
                  setView("register");
                }}
              >
                Register
              </button>
            </div>
          )}
          <div className="sidebar-section">
            <h2 className="sidebar-kicker">Search</h2>
            <div className="search-line-wrap">
              <svg
                className="search-line-icon"
                viewBox="0 0 18 18"
                width="14"
                height="14"
                fill="none"
                aria-hidden="true"
              >
                <circle cx="8" cy="8" r="5.5" stroke="currentColor" strokeWidth="1.25" />
                <path
                  d="M12.2 12.2L15.5 15.5"
                  stroke="currentColor"
                  strokeWidth="1.25"
                  strokeLinecap="round"
                />
              </svg>
              <input
                id="input-session-search"
                type="text"
                className="search-line-input"
                placeholder={messages.length > 0 ? "Search conversation..." : "Search prompts..."}
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                aria-label="Search conversation or prompts"
              />
              {searchQuery && (
                <button
                  type="button"
                  className="search-clear-btn"
                  onClick={() => setSearchQuery("")}
                  aria-label="Clear search"
                >
                  ×
                </button>
              )}
            </div>
          </div>

          <div className="obsidian-session-card">
            <div className="obsidian-card-top">
              <span className="obsidian-pill">Session</span>
              <span className="obsidian-turns">
                {turnCount} {turnCount === 1 ? "turn" : "turns"}
              </span>
            </div>
            <dl className="obsidian-kv">
              <div>
                <dt>Session ID</dt>
                <dd>{sessionId}</dd>
              </div>
              <div>
                <dt>Auth State</dt>
                <dd className="obsidian-auth-row">
                  <span className={accessToken ? "auth-dot" : "auth-dot idle"} aria-hidden="true" />
                  <span>
                    {cognitoReady
                      ? accessToken
                        ? "Cognito PKCE Active"
                        : "Signed out"
                      : "Local / Unconfigured"}
                  </span>
                </dd>
              </div>
            </dl>
          </div>

          <div className="sidebar-section">
            <h2 className="sidebar-kicker">Stack Architecture</h2>
            <ul className="stack-list">
              <li className="stack-item">
                <span className="stack-num">01</span>
                <div className="stack-copy">
                  <strong>CloudFront &amp; Edge BFF</strong>
                  <span>RS256 JWKS verification behind optional WAFv2 and ALB.</span>
                </div>
              </li>
              <li className="stack-item">
                <span className="stack-num">02</span>
                <div className="stack-copy">
                  <strong>Bedrock AgentCore</strong>
                  <span>Framework-agnostic ARM64 FastAPI runtime over IAM SigV4.</span>
                </div>
              </li>
              <li className="stack-item">
                <span className="stack-num">03</span>
                <div className="stack-copy">
                  <strong>DynamoDB Sessions</strong>
                  <span>Durable conversation memory with optional AgentCore Gateway.</span>
                </div>
              </li>
            </ul>
          </div>

          <div className="sidebar-footer">
            <span>Runtime Endpoint</span>
            <code>{API_BASE}/invocations</code>
          </div>
        </aside>

        <section className="chat-pane" aria-label="Agent workspace">
          <div className="scope-bar">
            <div className="scope-left">
              <span className="scope-dot" aria-hidden="true" />
              <span>
                Target: <code>{API_BASE}/invocations</code>
              </span>
            </div>
            <span>
              <strong>{messages.length}</strong> {messages.length === 1 ? "message" : "messages"}
            </span>
          </div>

          <div className="messages">
            {messages.length === 0 ? (
              <div className="editorial-welcome">
                <div className="editorial-hero">
                  <img
                    src="/images/hero-architecture.jpg"
                    alt="Minimalist sunlit travertine and terracotta architectural gallery"
                    className="editorial-hero-img"
                  />
                  <div className="editorial-hero-scrim" aria-hidden="true" />

                  <div className="editorial-hero-top">
                    <div className="editorial-hero-copy">
                      <span className="editorial-kicker">AWS Bedrock AgentCore Template</span>
                      <h2 className="editorial-hero-title">
                        Build intelligent agents.
                        <br />
                        <em>Deployed on timeless cloud architecture.</em>
                      </h2>
                      <p className="editorial-hero-lead">
                        Production-ready Cognito PKCE authentication, CloudFront and ALB edge
                        routing, ARM64 AgentCore Runtime, and DynamoDB persistence.
                      </p>
                    </div>

                    <button
                      type="button"
                      className="editorial-circle-cta"
                      onClick={() => promptInputRef.current?.focus()}
                      title="Focus prompt input"
                      aria-label="Focus prompt input"
                    >
                      <svg viewBox="0 0 24 24" width="20" height="20" fill="none">
                        <path
                          d="M7 17L17 7M17 7H9M17 7V15"
                          stroke="currentColor"
                          strokeWidth="1.25"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                        />
                      </svg>
                    </button>
                  </div>

                  <div className="editorial-glass-bar">
                    <button
                      type="button"
                      className="editorial-glass-tile"
                      onClick={() => promptInputRef.current?.focus()}
                    >
                      <span className="editorial-glass-left">
                        <span className="editorial-glass-icon" aria-hidden="true">
                          <svg viewBox="0 0 18 18" width="13" height="13" fill="none">
                            <path
                              d="M5.5 4L14 9L5.5 14V4Z"
                              stroke="currentColor"
                              strokeWidth="1.25"
                              strokeLinejoin="round"
                            />
                          </svg>
                        </span>
                        <span>
                          <span className="editorial-glass-title">Start a Conversation</span>
                          <span className="editorial-glass-sub">
                            Invoke {API_BASE}/invocations directly
                          </span>
                        </span>
                      </span>
                      <span className="editorial-glass-arrow" aria-hidden="true">
                        →
                      </span>
                    </button>

                    <button
                      type="button"
                      className="editorial-glass-tile"
                      onClick={handleNewSession}
                    >
                      <span className="editorial-glass-left">
                        <span className="editorial-glass-icon" aria-hidden="true">
                          <svg viewBox="0 0 18 18" width="13" height="13" fill="none">
                            <path
                              d="M9 4V14M4 9H14"
                              stroke="currentColor"
                              strokeWidth="1.25"
                              strokeLinecap="round"
                            />
                          </svg>
                        </span>
                        <span>
                          <span className="editorial-glass-title">Fresh Session</span>
                          <span className="editorial-glass-sub">
                            Rotate session UUID &amp; reset context
                          </span>
                        </span>
                      </span>
                      <span className="editorial-glass-arrow" aria-hidden="true">
                        →
                      </span>
                    </button>
                  </div>
                </div>

                <div className="editorial-inquiries">
                  <div className="editorial-section-label">
                    <span>Suggested Prompts</span>
                    <span>
                      {filteredStarters.length} of {STARTER_PROMPTS.length} shown
                    </span>
                  </div>
                  <div className="editorial-prompt-grid">
                    {filteredStarters.map((starter, idx) => (
                      <button
                        key={starter}
                        type="button"
                        className="editorial-prompt-tile"
                        disabled={loading}
                        onClick={() => {
                          setPrompt(starter);
                          promptInputRef.current?.focus();
                        }}
                      >
                        <span className="editorial-prompt-num">0{idx + 1}</span>
                        <span className="editorial-prompt-text">{starter}</span>
                        <span className="editorial-prompt-foot">
                          <span>Use prompt</span>
                          <span aria-hidden="true">↗</span>
                        </span>
                      </button>
                    ))}
                  </div>
                </div>

                <div className="editorial-pillars">
                  <div className="editorial-pillar">
                    <span className="editorial-pillar-index">01</span>
                    <strong>Framework Agnostic</strong>
                    <span>
                      Swap Strands Agents, LangGraph, or CrewAI behind the AgentCore HTTP contract.
                    </span>
                  </div>
                  <div className="editorial-pillar">
                    <span className="editorial-pillar-index">02</span>
                    <strong>Zero-Trust Edge Auth</strong>
                    <span>
                      Cognito OAuth 2.0 PKCE with RS256 JWKS verification and automatic token expiry
                      handling.
                    </span>
                  </div>
                  <div className="editorial-pillar">
                    <span className="editorial-pillar-index">03</span>
                    <strong>Modular AWS CDK</strong>
                    <span>
                      Toggle CloudFront, ALB, WAFv2, Memory, Gateway, and VPC Endpoints from one
                      config.
                    </span>
                  </div>
                </div>
              </div>
            ) : filteredMessages.length === 0 ? (
              <div className="filter-empty">
                No messages match "{searchQuery.trim()}".
              </div>
            ) : (
              <div className="message-stream">
                {filteredMessages.map((msg) => (
                  <div key={msg.id} className={`bubble ${msg.role}`}>
                    <span className="role">{msg.role}</span>
                    <p>{msg.content}</p>
                  </div>
                ))}
                {loading && (
                  <div className="bubble assistant">
                    <span className="role">assistant</span>
                    <p>Thinking...</p>
                  </div>
                )}
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          <div className="composer-wrap">
            <form className="composer" onSubmit={handleSubmit}>
              <input
                id="input-prompt"
                ref={promptInputRef}
                type="text"
                className="composer-input"
                placeholder="Ask your agent anything..."
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                disabled={loading}
              />
              <button
                id="btn-send"
                type="submit"
                className="button primary send-btn"
                disabled={loading || !prompt.trim()}
              >
                Send
              </button>
            </form>
          </div>
        </section>
      </main>
      )}
    </div>
  );
}
